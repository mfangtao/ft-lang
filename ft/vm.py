"""FT stack VM (from scratch)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
import threading

from . import opcodes as op
from .builtins import BUILTINS, ft_eq, join_pending_tasks
from .compiler import Module, Proto
from .errors import FTError

__all__ = ["FTError", "Function", "Record", "RecordType", "Frame", "VM", "BuiltinFn"]

_CUR_VM: Optional["VM"] = None

# sentinel for single-lookup dict gets (a stored value is never this object)
_MISSING = object()

# FT call-depth cap (readable error instead of a raw Python RecursionError).
MAX_CALL_DEPTH = 256

# BINOP / UNOP integer sub-opcodes for fast in-loop dispatch (keep values in
# sync with ft/codegen_native._BINOP_CODE / _UNOP_CODE and ft_native/ftvm.h).
BOP_ADD, BOP_SUB, BOP_MUL, BOP_DIV, BOP_MOD = 0, 1, 2, 3, 4
BOP_EQ, BOP_NE, BOP_LT, BOP_GT, BOP_LE, BOP_GE = 5, 6, 7, 8, 9, 10
BOP_AND, BOP_OR, BOP_IN = 11, 12, 13
UOP_NEG, UOP_NOT = 0, 1

_BINOP_INT = {
    "+": BOP_ADD, "-": BOP_SUB, "*": BOP_MUL, "/": BOP_DIV, "%": BOP_MOD,
    "==": BOP_EQ, "!=": BOP_NE, "<": BOP_LT, ">": BOP_GT, "<=": BOP_LE,
    ">=": BOP_GE, "&&": BOP_AND, "||": BOP_OR, "in": BOP_IN,
}
_UNOP_INT = {"-": UOP_NEG, "!": UOP_NOT}
_BOP_STR = ["+", "-", "*", "/", "%", "==", "!=", "<", ">", "<=", ">=", "&&", "||", "in"]
_UOP_STR = ["-", "!"]

# Superopcodes used only inside a proto's fast array (proto.code unchanged).
SP_NAME_CONST_BINOP = 64       # (name_idx, const_idx, bop) push name OP const
SP_BINOP_RETURN = 65           # (bop,) pop2 binop return
SP_NAME_CONST_BINOP_JIF = 66   # (name_idx, const_idx, bop, target)
SP_CALL1_NAME_CONST_BINOP = 67 # (fn_name, arg_name, const_idx, bop) call 1-arg
SP_NAME_NAME_BINOP_STORE = 68  # (n1, n2, bop, dst_name)
SP_NAME_CONST_BINOP_STORE = 69 # (n1, const_idx, bop, dst_name)
SP_LOAD_NAME_JUMP = 70         # (name_idx, target)


def _build_fast(proto: "Proto"):
    """Decode proto.code into parallel int-op arrays with BINOP/UNOP integer
    sub-opcodes plus peephole superops. proto.code is left intact for
    codegen_native. Returns (ops, args, lines, cols, name_cache)."""
    code = proto.code
    names = proto.names
    lines = proto.lines
    cols = proto.cols
    ncode = len(code)
    bmap = _BINOP_INT
    umap = _UNOP_INT
    # per-name resolution cache (Function/BuiltinFn only; _MISSING = empty)
    name_cache: List[Any] = [_MISSING] * len(names)

    # jump targets (old pcs). interior of a fusion group is forbidden.
    targets = set()
    for o, arg in code:
        if o in (op.JUMP, op.JUMP_IF_FALSE, op.JUMP_IF_TRUE, op.ITER_NEXT):
            targets.add(arg)

    def blocked(s: int, e: int) -> bool:
        # e is last old pc in group; any target strictly inside (s, e] blocks
        for t in targets:
            if s < t <= e:
                return True
        return False

    ops: List[int] = []
    args: List[Any] = []
    alines: List[int] = []
    acols: List[int] = []
    old_to_new = [0] * (ncode + 1)

    def emit(o: int, a: Any, ln: int, cn: int, s: int, e: int) -> None:
        for t in range(s, e + 1):
            old_to_new[t] = len(ops)
        ops.append(o)
        args.append(a)
        alines.append(ln)
        acols.append(cn)

    i = 0
    while i < ncode:
        o, arg = code[i]
        ln = lines[i] if i < len(lines) else 0
        cn = cols[i] if i < len(cols) else 0
        # SP_NAME_CONST_BINOP_JIF
        if (i + 3 < ncode
                and code[i][0] == op.LOAD_NAME and code[i + 1][0] == op.LOAD_CONST
                and code[i + 2][0] == op.BINOP and code[i + 3][0] == op.JUMP_IF_FALSE
                and not blocked(i, i + 3)):
            emit(SP_NAME_CONST_BINOP_JIF,
                 (code[i][1], code[i + 1][1], bmap[code[i + 2][1]], code[i + 3][1]),
                 ln, cn, i, i + 3)
            i += 4
            continue
        # SP_CALL1_NAME_CONST_BINOP: LOAD_NAME f, LOAD_NAME x, LOAD_CONST c, BINOP op, CALL 1
        if (i + 4 < ncode
                and code[i][0] == op.LOAD_NAME and code[i + 1][0] == op.LOAD_NAME
                and code[i + 2][0] == op.LOAD_CONST and code[i + 3][0] == op.BINOP
                and code[i + 4][0] == op.CALL and code[i + 4][1] == 1
                and not blocked(i, i + 4)):
            emit(SP_CALL1_NAME_CONST_BINOP,
                 (code[i][1], code[i + 1][1], code[i + 2][1], bmap[code[i + 3][1]]),
                 ln, cn, i, i + 4)
            i += 5
            continue
        # SP_NAME_CONST_BINOP
        if (i + 2 < ncode
                and code[i][0] == op.LOAD_NAME and code[i + 1][0] == op.LOAD_CONST
                and code[i + 2][0] == op.BINOP
                and not blocked(i, i + 2)):
            emit(SP_NAME_CONST_BINOP,
                 (code[i][1], code[i + 1][1], bmap[code[i + 2][1]]),
                 ln, cn, i, i + 2)
            i += 3
            continue
        # SP_NAME_NAME_BINOP_STORE
        if (i + 3 < ncode
                and code[i][0] == op.LOAD_NAME and code[i + 1][0] == op.LOAD_NAME
                and code[i + 2][0] == op.BINOP and code[i + 3][0] == op.STORE_NAME
                and not blocked(i, i + 3)):
            emit(SP_NAME_NAME_BINOP_STORE,
                 (code[i][1], code[i + 1][1], bmap[code[i + 2][1]], code[i + 3][1]),
                 ln, cn, i, i + 3)
            i += 4
            continue
        # SP_NAME_CONST_BINOP_STORE
        if (i + 3 < ncode
                and code[i][0] == op.LOAD_NAME and code[i + 1][0] == op.LOAD_CONST
                and code[i + 2][0] == op.BINOP and code[i + 3][0] == op.STORE_NAME
                and not blocked(i, i + 3)):
            emit(SP_NAME_CONST_BINOP_STORE,
                 (code[i][1], code[i + 1][1], bmap[code[i + 2][1]], code[i + 3][1]),
                 ln, cn, i, i + 3)
            i += 4
            continue
        # SP_LOAD_NAME_JUMP
        if (i + 1 < ncode
                and code[i][0] == op.LOAD_NAME and code[i + 1][0] == op.JUMP
                and not blocked(i, i + 1)):
            emit(SP_LOAD_NAME_JUMP, (code[i][1], code[i + 1][1]), ln, cn, i, i + 1)
            i += 2
            continue
        # SP_BINOP_RETURN
        if (i + 1 < ncode
                and code[i][0] == op.BINOP and code[i + 1][0] == op.RETURN
                and not blocked(i, i + 1)):
            emit(SP_BINOP_RETURN, bmap[code[i][1]], ln, cn, i, i + 1)
            i += 2
            continue
        if o == op.BINOP:
            emit(o, bmap[arg], ln, cn, i, i)
        elif o == op.UNOP:
            emit(o, umap[arg], ln, cn, i, i)
        else:
            emit(o, arg, ln, cn, i, i)
        i += 1

    old_to_new[ncode] = len(ops)
    # rewrite jump targets from old pcs to new pcs
    def mt(t: int) -> int:
        return old_to_new[t] if t < ncode else len(ops)

    for j in range(len(ops)):
        o = ops[j]
        if o in (op.JUMP, op.JUMP_IF_FALSE, op.JUMP_IF_TRUE, op.ITER_NEXT):
            args[j] = mt(args[j])
        elif o == SP_NAME_CONST_BINOP_JIF:
            n, c, b, t = args[j]
            args[j] = (n, c, b, mt(t))
        elif o == SP_LOAD_NAME_JUMP:
            n, t = args[j]
            args[j] = (n, mt(t))
    return ops, args, alines, acols, name_cache


def _fast_code(proto: "Proto"):
    fc = getattr(proto, "_fast_code", None)
    if fc is None:
        fc = _build_fast(proto)
        try:
            proto._fast_code = fc
        except AttributeError:
            pass
    return fc


@dataclass
class Function:
    proto_idx: int
    name: str
    params: List[str]
    defaults: Dict[str, Any] = field(default_factory=dict)
    closure: Optional["Frame"] = None
    _proto: Any = None  # cached Proto after first bind

    class Meta:
        slots = True



@dataclass
class RecordType:
    name: str
    fields: List[str]


@dataclass
class Record:
    type_name: str
    fields: Dict[str, Any]


@dataclass
class Frame:
    locals: Dict[str, Any] = field(default_factory=dict)
    parent: Optional["Frame"] = None

    def get(self, name: str) -> Any:
        loc = self.locals
        v = loc.get(name, _MISSING)
        if v is not _MISSING:
            return v
        f = self.parent
        while f is not None:
            v = f.locals.get(name, _MISSING)
            if v is not _MISSING:
                return v
            f = f.parent
        v = BUILTINS.get(name, _MISSING)
        if v is not _MISSING:
            return v
        raise FTError(f"undefined name {name!r}")

    def set(self, name: str, val: Any) -> None:
        f: Optional[Frame] = self
        while f is not None:
            if f.locals.get(name, _MISSING) is not _MISSING:
                f.locals[name] = val
                return
            f = f.parent
        self.locals[name] = val

    def define(self, name: str, val: Any) -> None:
        self.locals[name] = val


class VM:
    def __init__(self, mod: Module):
        self.mod = mod
        self.output: List[str] = []
        self.cur_line = 0
        self.cur_col = 0
        self.depth = 0
        self._depth_tls = threading.local()
        self._depth_tls.d = 0
        self.globals = Frame()
        # bind all named function protos as globals
        for i, p in enumerate(mod.protos):
            if p.name and not p.name.startswith("<"):
                self.globals.define(p.name, Function(proto_idx=i, name=p.name, params=p.params, closure=self.globals))

    def run_main(self) -> Any:
        global _CUR_VM
        names = [p.name for p in self.mod.protos]
        if "main" not in names:
            raise FTError("no main()")
        idx = max(i for i, p in enumerate(self.mod.protos) if p.name == "main")
        fn = Function(proto_idx=idx, name="main", params=self.mod.protos[idx].params, closure=self.globals)
        prev = _CUR_VM
        _CUR_VM = self
        try:
            return self.call(fn, [])
        except FTError as e:
            raise e.locate(self.cur_line, self.cur_col)
        finally:
            join_pending_tasks()
            _CUR_VM = prev

    def call(self, fn: Any, args: List[Any]) -> Any:
        global _CUR_VM
        tls = self._depth_tls
        try:
            d = tls.d + 1
        except AttributeError:
            tls.d = 0
            d = 1
        tls.d = d
        self.depth = d  # best-effort mirror (not used under concurrency)
        if d > MAX_CALL_DEPTH:
            tls.d = d - 1
            raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col)
        try:
            return self._call_inner(fn, args)
        except RecursionError:
            raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col) from None
        finally:
            tls.d = d - 1

    def _call_inner(self, fn: Any, args: List[Any]) -> Any:
        global _CUR_VM
        if isinstance(fn, Function):
            proto = self.mod.protos[fn.proto_idx]
            if len(args) != len(proto.params):
                raise FTError(f"{fn.name} expects {len(proto.params)} args, got {len(args)}")
            frame = Frame(parent=fn.closure or self.globals)
            for name, val in zip(proto.params, args):
                frame.define(name, val)
            prev = _CUR_VM
            _CUR_VM = self
            try:
                return self.exec_proto(proto, frame)
            except FTError as e:
                raise e.locate(self.cur_line, self.cur_col)
            finally:
                _CUR_VM = prev
        if callable(fn):
            prev = _CUR_VM
            _CUR_VM = self
            try:
                return fn(*args)
            except FTError:
                raise
            except SystemExit:
                raise
            except RecursionError:
                raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col) from None
            except Exception as e:
                raise FTError(str(e)).locate(self.cur_line, self.cur_col) from e
            finally:
                _CUR_VM = prev
        raise FTError(f"not callable: {fn!r}")

    def exec_proto(self, proto: Proto, frame: Frame) -> Any:
        stack: List[Any] = []
        code_ops, code_args, code_lines, code_cols, name_cache = _fast_code(proto)
        consts = proto.consts
        names = proto.names
        ncode = len(code_ops)
        frame_locals = frame.locals
        frame_get = frame.get
        binop = self.binop
        unop = self.unop
        index_get = self.index_get
        index_set = self.index_set
        field_get = self.field_get
        call = self.call
        iters: List[Any] = []
        iter_vals: List[Any] = []
        iter_idx: List[int] = []
        cur_line = self.cur_line
        cur_col = self.cur_col
        pc = 0
        LOAD_CONST = op.LOAD_CONST
        LOAD_NAME = op.LOAD_NAME
        STORE_NAME = op.STORE_NAME
        LOAD_INDEX = op.LOAD_INDEX
        STORE_INDEX = op.STORE_INDEX
        LOAD_FIELD = op.LOAD_FIELD
        BINOP = op.BINOP
        UNOP = op.UNOP
        CALL = op.CALL
        MAKE_LIST = op.MAKE_LIST
        MAKE_MAP = op.MAKE_MAP
        MAKE_REC = op.MAKE_REC
        MAKE_LAMBDA = op.MAKE_LAMBDA
        BUILD_FN = op.BUILD_FN
        JUMP = op.JUMP
        JUMP_IF_FALSE = op.JUMP_IF_FALSE
        JUMP_IF_TRUE = op.JUMP_IF_TRUE
        RETURN = op.RETURN
        POP = op.POP
        DUP = op.DUP
        ITER_NEW = op.ITER_NEW
        ITER_NEXT = op.ITER_NEXT
        ITER_POP = op.ITER_POP
        SP_NAME_CONST_BINOP_ = SP_NAME_CONST_BINOP
        SP_BINOP_RETURN_ = SP_BINOP_RETURN
        SP_NAME_CONST_BINOP_JIF_ = SP_NAME_CONST_BINOP_JIF
        SP_CALL1_NAME_CONST_BINOP_ = SP_CALL1_NAME_CONST_BINOP
        SP_NAME_NAME_BINOP_STORE_ = SP_NAME_NAME_BINOP_STORE
        SP_NAME_CONST_BINOP_STORE_ = SP_NAME_CONST_BINOP_STORE
        SP_LOAD_NAME_JUMP_ = SP_LOAD_NAME_JUMP
        BOP_ADD_ = BOP_ADD
        BOP_SUB_ = BOP_SUB
        BOP_MUL_ = BOP_MUL
        BOP_DIV_ = BOP_DIV
        BOP_MOD_ = BOP_MOD
        BOP_EQ_ = BOP_EQ
        BOP_NE_ = BOP_NE
        BOP_LT_ = BOP_LT
        BOP_GT_ = BOP_GT
        BOP_LE_ = BOP_LE
        BOP_GE_ = BOP_GE

        def lookup(nm: str) -> Any:
            v = frame_locals.get(nm, _MISSING)
            if v is _MISSING:
                try:
                    v = frame_get(nm)
                except FTError as e:
                    raise e.locate(cur_line, cur_col)
            return v

        def apply_binop(s: int, a: Any, b: Any) -> Any:
            if type(a) is int and type(b) is int:
                if s == BOP_ADD_:
                    return a + b
                if s == BOP_LT_:
                    return a < b
                if s == BOP_SUB_:
                    return a - b
                if s == BOP_MUL_:
                    return a * b
                if s == BOP_GT_:
                    return a > b
                if s == BOP_LE_:
                    return a <= b
                if s == BOP_GE_:
                    return a >= b
                if s == BOP_EQ_:
                    return a == b
                if s == BOP_NE_:
                    return a != b
                if s == BOP_DIV_:
                    if b == 0:
                        raise FTError("div0")
                    return a // b
                if s == BOP_MOD_:
                    if b == 0:
                        raise FTError("mod0")
                    return a % b
                return binop(_BOP_STR[s], a, b)
            return binop(_BOP_STR[s], a, b)

        while pc < ncode:
            o = code_ops[pc]
            arg = code_args[pc]
            # Keep error positions accurate; skip sync on pure stack loads.
            if o != LOAD_CONST and o != LOAD_NAME and o != POP and o != DUP:
                ln = code_lines[pc]
                if ln != cur_line:
                    cur_line = ln
                    self.cur_line = ln
                cn = code_cols[pc]
                if cn != cur_col:
                    cur_col = cn
                    self.cur_col = cn
            pc += 1
            if o == LOAD_NAME:
                nm = names[arg]
                v = frame_locals.get(nm, _MISSING)
                if v is _MISSING:
                    try:
                        v = frame_get(nm)
                    except FTError as e:
                        raise e.locate(cur_line or (code_lines[pc - 1] if pc - 1 < ncode else 0),
                                       cur_col or (code_cols[pc - 1] if pc - 1 < ncode else 0))
                stack.append(v)
            elif o == BINOP:
                b = stack.pop()
                a = stack.pop()
                stack.append(apply_binop(arg, a, b))
            elif o == LOAD_CONST:
                stack.append(consts[arg])
            elif o == STORE_NAME:
                frame_locals[names[arg]] = stack.pop()
            elif o == CALL:
                argc = arg
                if argc:
                    k = len(stack) - argc
                    args = stack[k:]
                    del stack[k:]
                else:
                    args = []
                fn = stack.pop()
                # Fast path: FT function calls (skip call() bookkeeping layers)
                if fn.__class__ is Function:
                    tls = self._depth_tls
                    try:
                        d = tls.d + 1
                    except AttributeError:
                        tls.d = 0
                        d = 1
                    tls.d = d
                    if d > MAX_CALL_DEPTH:
                        tls.d = d - 1
                        raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col)
                    fproto = fn._proto
                    if fproto is None:
                        fproto = self.mod.protos[fn.proto_idx]
                        fn._proto = fproto
                    fparams = fproto.params
                    if len(args) != len(fparams):
                        raise FTError(f"{fn.name} expects {len(fparams)} args, got {len(args)}")
                    nframe = Frame(parent=fn.closure or self.globals)
                    nf_locals = nframe.locals
                    for i2, pname in enumerate(fparams):
                        nf_locals[pname] = args[i2]
                    try:
                        stack.append(self.exec_proto(fproto, nframe))
                    except RecursionError:
                        raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col) from None
                    finally:
                        tls.d = d - 1
                else:
                    stack.append(call(fn, args))
            elif o == JUMP:
                pc = arg
            elif o == JUMP_IF_FALSE:
                if not stack.pop():
                    pc = arg
            elif o == RETURN:
                return stack.pop() if stack else None
            elif o == LOAD_INDEX:
                ix = stack.pop()
                obj = stack.pop()
                stack.append(index_get(obj, ix))
            elif o == JUMP_IF_TRUE:
                if stack.pop():
                    pc = arg
            elif o == STORE_INDEX:
                # stack: value, idx1..idxn   arg = (name_idx, n); x[i][j]=v walks to deepest
                name_idx, cnt = arg
                if cnt:
                    k = len(stack) - cnt
                    idxs = stack[k:]
                    del stack[k:]
                else:
                    idxs = []
                val = stack.pop()
                nm = names[name_idx]
                obj = frame_locals.get(nm, _MISSING)
                if obj is _MISSING:
                    obj = frame_get(nm)
                for ix in idxs[:-1]:
                    obj = index_get(obj, ix)
                index_set(obj, idxs[-1], val)
            elif o == UNOP:
                a = stack.pop()
                stack.append(unop(_UOP_STR[arg], a))
            elif o == POP:
                stack.pop()
            elif o == DUP:
                stack.append(stack[-1])
            elif o == LOAD_FIELD:
                obj = stack.pop()
                stack.append(field_get(obj, names[arg]))
            elif o == MAKE_LIST:
                n = arg
                if n:
                    k = len(stack) - n
                    items = stack[k:]
                    del stack[k:]
                else:
                    items = []
                stack.append(items)
            elif o == MAKE_MAP:
                n = arg
                d = {}
                pairs = []
                for _ in range(n):
                    v = stack.pop()
                    k = stack.pop()
                    pairs.append((k, v))
                for k, v in reversed(pairs):
                    d[k] = v
                stack.append(d)
            elif o == MAKE_REC:
                name_idx, n, keys = arg
                if n:
                    k = len(stack) - n
                    vals = stack[k:]
                    del stack[k:]
                else:
                    vals = []
                fields = {k: v for k, v in zip(keys, vals)}
                stack.append(Record(type_name=names[name_idx], fields=fields))
            elif o == MAKE_LAMBDA:
                lp = self.mod.protos[arg]
                stack.append(Function(proto_idx=arg, name="<lambda>", params=lp.params, closure=frame))
            elif o == BUILD_FN:
                fp = self.mod.protos[arg]
                stack.append(Function(proto_idx=arg, name=fp.name, params=fp.params, closure=frame))
            elif o == ITER_NEW:
                it = stack.pop()
                # maps yield [k,v] lists (parity with JS and C v_iter_list)
                seq = [[k, v] for k, v in it.items()] if isinstance(it, dict) else list(it)
                iters.append(seq)
                iter_vals.append(seq)
                iter_idx.append(0)
            elif o == ITER_NEXT:
                ii = len(iter_idx) - 1
                if iter_idx[ii] >= len(iters[ii]):
                    iters.pop()
                    iter_vals.pop()
                    iter_idx.pop()
                    pc = arg  # done
                else:
                    stack.append(iters[ii][iter_idx[ii]])
                    iter_idx[ii] += 1
            elif o == ITER_POP:
                # break out of for-each: drop the innermost iterator
                iters.pop()
                iter_vals.pop()
                iter_idx.pop()
            # ---- superops (peephole) ----
            elif o == SP_NAME_CONST_BINOP_:
                nidx, cidx, s = arg
                nm = names[nidx]
                v = frame_locals.get(nm, _MISSING)
                if v is _MISSING:
                    v = frame_get(nm)
                b = consts[cidx]
                if type(v) is int and type(b) is int:
                    if s == BOP_ADD_:
                        stack.append(v + b)
                    elif s == BOP_LT_:
                        stack.append(v < b)
                    elif s == BOP_SUB_:
                        stack.append(v - b)
                    elif s == BOP_MUL_:
                        stack.append(v * b)
                    elif s == BOP_GT_:
                        stack.append(v > b)
                    elif s == BOP_LE_:
                        stack.append(v <= b)
                    elif s == BOP_GE_:
                        stack.append(v >= b)
                    elif s == BOP_EQ_:
                        stack.append(v == b)
                    elif s == BOP_NE_:
                        stack.append(v != b)
                    elif s == BOP_DIV_:
                        if b == 0:
                            raise FTError("div0")
                        stack.append(v // b)
                    elif s == BOP_MOD_:
                        if b == 0:
                            raise FTError("mod0")
                        stack.append(v % b)
                    else:
                        stack.append(apply_binop(s, v, b))
                else:
                    stack.append(apply_binop(s, v, b))
            elif o == SP_BINOP_RETURN_:
                b = stack.pop()
                a = stack.pop()
                s = arg
                if type(a) is int and type(b) is int:
                    if s == BOP_ADD_:
                        return a + b
                    if s == BOP_SUB_:
                        return a - b
                    if s == BOP_MUL_:
                        return a * b
                    if s == BOP_DIV_:
                        if b == 0:
                            raise FTError("div0")
                        return a // b
                    if s == BOP_MOD_:
                        if b == 0:
                            raise FTError("mod0")
                        return a % b
                return apply_binop(s, a, b)
            elif o == SP_NAME_CONST_BINOP_JIF_:
                nidx, cidx, s, tgt = arg
                nm = names[nidx]
                v = frame_locals.get(nm, _MISSING)
                if v is _MISSING:
                    v = frame_get(nm)
                b = consts[cidx]
                if type(v) is int and type(b) is int:
                    if s == BOP_LT_:
                        if not (v < b):
                            pc = tgt
                    elif s == BOP_LE_:
                        if not (v <= b):
                            pc = tgt
                    elif s == BOP_GT_:
                        if not (v > b):
                            pc = tgt
                    elif s == BOP_GE_:
                        if not (v >= b):
                            pc = tgt
                    elif s == BOP_EQ_:
                        if not (v == b):
                            pc = tgt
                    elif s == BOP_NE_:
                        if not (v != b):
                            pc = tgt
                    else:
                        if not apply_binop(s, v, b):
                            pc = tgt
                else:
                    if not apply_binop(s, v, b):
                        pc = tgt
            elif o == SP_CALL1_NAME_CONST_BINOP_:
                fn_idx, arg_idx, cidx, s = arg
                fn = name_cache[fn_idx]
                if fn is _MISSING:
                    fn = frame_locals.get(names[fn_idx], _MISSING)
                    if fn is _MISSING:
                        fn = frame_get(names[fn_idx])
                    if fn.__class__ is Function or isinstance(fn, BuiltinFn):
                        name_cache[fn_idx] = fn
                av = frame_locals.get(names[arg_idx], _MISSING)
                if av is _MISSING:
                    av = frame_get(names[arg_idx])
                b = consts[cidx]
                if type(av) is int and type(b) is int and s == BOP_SUB_:
                    argv = [av - b]
                elif type(av) is int and type(b) is int and s == BOP_ADD_:
                    argv = [av + b]
                elif type(av) is int and type(b) is int and s == BOP_MUL_:
                    argv = [av * b]
                elif type(av) is int and type(b) is int and s == BOP_LT_:
                    argv = [av < b]
                else:
                    argv = [apply_binop(s, av, b)]
                if fn.__class__ is Function:
                    tls = self._depth_tls
                    try:
                        d = tls.d + 1
                    except AttributeError:
                        tls.d = 0
                        d = 1
                    tls.d = d
                    if d > MAX_CALL_DEPTH:
                        tls.d = d - 1
                        raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col)
                    fproto = fn._proto
                    if fproto is None:
                        fproto = self.mod.protos[fn.proto_idx]
                        fn._proto = fproto
                    fparams = fproto.params
                    if len(argv) != len(fparams):
                        raise FTError(f"{fn.name} expects {len(fparams)} args, got {len(argv)}")
                    nframe = Frame(parent=fn.closure or self.globals)
                    nframe.locals[fparams[0]] = argv[0]
                    try:
                        stack.append(self.exec_proto(fproto, nframe))
                    except RecursionError:
                        raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col) from None
                    finally:
                        tls.d = d - 1
                else:
                    stack.append(call(fn, argv))
            elif o == SP_NAME_NAME_BINOP_STORE_:
                n1, n2, s, dst = arg
                a = frame_locals.get(names[n1], _MISSING)
                if a is _MISSING:
                    a = frame_get(names[n1])
                b = frame_locals.get(names[n2], _MISSING)
                if b is _MISSING:
                    b = frame_get(names[n2])
                if type(a) is int and type(b) is int and s == BOP_ADD_:
                    frame_locals[names[dst]] = a + b
                else:
                    frame_locals[names[dst]] = apply_binop(s, a, b)
            elif o == SP_NAME_CONST_BINOP_STORE_:
                n1, cidx, s, dst = arg
                a = frame_locals.get(names[n1], _MISSING)
                if a is _MISSING:
                    a = frame_get(names[n1])
                b = consts[cidx]
                if type(a) is int and type(b) is int and s == BOP_ADD_:
                    frame_locals[names[dst]] = a + b
                elif type(a) is int and type(b) is int and s == BOP_SUB_:
                    frame_locals[names[dst]] = a - b
                else:
                    frame_locals[names[dst]] = apply_binop(s, a, b)
            elif o == SP_LOAD_NAME_JUMP_:
                nidx, tgt = arg
                nm = names[nidx]
                v = frame_locals.get(nm, _MISSING)
                if v is _MISSING:
                    v = frame_get(nm)
                stack.append(v)
                pc = tgt
            else:
                raise FTError(f"bad opcode {o}")
        return stack.pop() if stack else None

    # ---- helpers ----
    def truthy(self, v: Any) -> bool:
        return bool(v)

    def index_get(self, obj: Any, ix: Any) -> Any:
        try:
            if isinstance(obj, dict):
                for k2, v2 in obj.items():
                    if ft_eq(ix, k2):
                        return v2
                raise FTError("index get: key not found")
            return obj[ix]
        except FTError:
            raise
        except KeyError:
            raise FTError("index get: key not found") from None
        except IndexError:
            raise FTError("index get: out of range") from None
        except TypeError:
            raise FTError("index get: not indexable") from None
        except Exception as e:
            raise FTError(f"index get: {e}") from e

    def index_set(self, obj: Any, ix: Any, val: Any) -> None:
        try:
            if isinstance(obj, dict):
                for k2 in obj:
                    if ft_eq(ix, k2):
                        obj[k2] = val
                        return
            obj[ix] = val
        except KeyError:
            raise FTError("index set: key not found") from None
        except IndexError:
            raise FTError("index set: out of range") from None
        except TypeError:
            raise FTError("index set: not assignable") from None
        except Exception as e:
            raise FTError(f"index set: {e}") from e

    def field_get(self, obj: Any, name: str) -> Any:
        if isinstance(obj, Record):
            if name not in obj.fields:
                raise FTError(f"no field {name}")
            return obj.fields[name]
        if isinstance(obj, dict):
            return obj.get(name)
        raise FTError(f"field on {type(obj).__name__}")

    def binop(self, o: str, a: Any, b: Any) -> Any:
        if o == "+":
            if isinstance(a, str) or isinstance(b, str):
                return self.to_str(a) + self.to_str(b)
            if isinstance(a, list) and isinstance(b, list):
                return a + b
            return self.num(a) + self.num(b)
        if o == "-":
            return self.num(a) - self.num(b)
        if o == "*":
            return self.num(a) * self.num(b)
        if o == "/":
            if self.num(b) == 0:
                raise FTError("div0")
            if isinstance(a, int) and isinstance(b, int) and not isinstance(a, bool) and not isinstance(b, bool):
                return a // b
            return self.num(a) / self.num(b)
        if o == "%":
            if self.num(b) == 0:
                raise FTError("mod0")
            return self.num(a) % self.num(b)
        if o == "==":
            return ft_eq(a, b)
        if o == "!=":
            return not ft_eq(a, b)
        if o in ("<", ">", "<=", ">="):
            try:
                if o == "<":
                    return a < b
                if o == ">":
                    return a > b
                if o == "<=":
                    return a <= b
                return a >= b
            except TypeError:
                raise FTError(f"cannot compare {type(a).__name__} and {type(b).__name__}") from None
        if o == "&&":
            return self.truthy(a) and self.truthy(b)
        if o == "||":
            return self.truthy(a) or self.truthy(b)
        if o == "in":
            return self.binop_in(a, b)
        raise FTError(f"bad op {o}")

    def binop_in(self, a: Any, b: Any) -> bool:
        if isinstance(b, str):
            return self.to_str(a) in b
        if isinstance(b, (list, tuple)):
            return any(ft_eq(a, y) for y in b)
        if isinstance(b, dict):
            return any(ft_eq(a, k) for k in b)
        raise FTError("in: right operand not a list/string/map")

    def unop(self, o: str, a: Any) -> Any:
        if o == "-":
            return -self.num(a)
        if o == "!":
            return not self.truthy(a)
        raise FTError(f"bad unop {o}")

    def num(self, v: Any) -> Any:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise FTError(f"not a number: {v!r}")
        return v

    @staticmethod
    def to_str(x: Any) -> str:
        if x is None:
            return "null"
        if isinstance(x, bool):
            return "true" if x else "false"
        if isinstance(x, float) and x.is_integer():
            return str(int(x))
        if isinstance(x, Record):
            inner = ",".join(f"{k}:{VM.to_str(v)}" for k, v in x.fields.items())
            return f"{x.type_name}{{{inner}}}"
        if isinstance(x, list):
            return "[" + ",".join(VM.to_str(i) for i in x) + "]"
        if isinstance(x, dict):
            return "{" + ",".join(f"{VM.to_str(k)}:{VM.to_str(v)}" for k, v in x.items()) + "}"
        return str(x)


@dataclass
class BuiltinFn:
    name: str
    fn: Any

    def __call__(self, *args: Any) -> Any:
        return self.fn(*args)


def vm_call(fn: Any, args: List[Any]) -> Any:
    """Call an FT function value from inside a builtin."""
    if isinstance(fn, Function):
        if _CUR_VM is None:
            raise FTError("no active VM to call function")
        return _CUR_VM.call(fn, list(args))
    if callable(fn):
        return fn(*args)
    raise FTError(f"not callable: {fn!r}")
