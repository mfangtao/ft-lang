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
SP_LOAD_NAME_RETURN = 71       # (name_idx,) push name and return
SP_CALL1_RETURN = 72           # (fn_name, arg_name, const_idx, bop, a_ln,
                               # a_cn) call 1-arg and return; arg/const=-1
                               # sentinels as call1_at; a_ln/a_cn = arg name's
                               # own source position (undefined-name errors)
SP_CALL1_BINOP_RETURN = 73     # (fn, a1, c1, b1, b2, a_ln, a_cn) return
                               # TOS OP2 f(a1 OP1 c1)
SP_CALL1_CALL1_BINOP_RETURN = 74  # (f1,a1,c1,b1, f2,a2,c2,b2, b3) return
                                 # f1(a1 OP1 c1) OP3 f2(a2 OP2 c2); c=-1 means
                                 # the arg is the plain name (no const binop)

# Pre-pinned constant groups: unpacked once per exec_proto call instead of
# ~40 separate global lookups (measured ~2x faster than per-name binding).
_OPS = (op.LOAD_CONST, op.LOAD_NAME, op.STORE_NAME, op.LOAD_INDEX,
        op.STORE_INDEX, op.LOAD_FIELD, op.BINOP, op.UNOP, op.CALL,
        op.MAKE_LIST, op.MAKE_MAP, op.MAKE_REC, op.MAKE_LAMBDA, op.BUILD_FN,
        op.JUMP, op.JUMP_IF_FALSE, op.JUMP_IF_TRUE, op.RETURN, op.POP,
        op.DUP, op.ITER_NEW, op.ITER_NEXT, op.ITER_POP)
_SPS = (SP_NAME_CONST_BINOP, SP_BINOP_RETURN, SP_NAME_CONST_BINOP_JIF,
        SP_CALL1_NAME_CONST_BINOP, SP_NAME_NAME_BINOP_STORE,
        SP_NAME_CONST_BINOP_STORE, SP_LOAD_NAME_JUMP, SP_LOAD_NAME_RETURN,
        SP_CALL1_RETURN, SP_CALL1_BINOP_RETURN, SP_CALL1_CALL1_BINOP_RETURN)
_BOPS = (BOP_ADD, BOP_SUB, BOP_MUL, BOP_DIV, BOP_MOD, BOP_EQ, BOP_NE,
         BOP_LT, BOP_GT, BOP_LE, BOP_GE)


def _build_fast(proto: "Proto", debug: bool = False):
    """Decode proto.code into parallel int-op arrays with BINOP/UNOP integer
    sub-opcodes plus peephole superops. proto.code is left intact for
    codegen_native. Returns a _Fast bundle.

    debug=True skips every peephole fusion and whole-body shape so each
    source instruction stays a distinct op with its own line — the debugger
    (`ft debug`) steps and breaks at original line granularity."""
    code = list(proto.code)
    names = proto.names
    lines = proto.lines
    cols = proto.cols
    ncode = len(code)
    bmap = _BINOP_INT
    umap = _UNOP_INT
    # per-name resolution cache (Function/BuiltinFn only; _MISSING = empty)
    name_cache: List[Any] = [_MISSING] * len(names)

    # local slots: params first, then STORE_NAME targets (params map to their
    # LAST index so re-binding a duplicated param matches dict last-wins).
    locals_order = list(proto.params)
    slot_of: Dict[str, int] = {}
    for i2, p in enumerate(proto.params):
        slot_of[p] = i2
    for o, arg in code:
        if o == op.STORE_NAME:
            nm = names[arg]
            if nm not in slot_of:
                slot_of[nm] = len(locals_order)
                locals_order.append(nm)
    name_slot: List[int] = [slot_of.get(nm, -1) for nm in names]
    nslots = len(locals_order)
    param_slots = tuple(slot_of[p] for p in proto.params)

    # Peephole: unconditional JUMP to a RETURN is just RETURN (value already
    # on stack). Unlocks LOAD_NAME+RETURN / BINOP+RETURN fusions below.
    for j in range(ncode):
        o, arg = code[j]
        if (o == op.JUMP and type(arg) is int and 0 <= arg < ncode
                and code[arg][0] == op.RETURN):
            code[j] = (op.RETURN, None)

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

    def call1_at(p: int):
        """Match one single-arg call at old pc p. Returns
        (next_pc, fn_idx, arg_idx, const_idx, bop) or None. Shapes:
        f(x OP c) → const_idx>=0, f(x) → const_idx=-1, f(c) → arg_idx=-1."""
        if (p + 4 < ncode and code[p][0] == op.LOAD_NAME
                and code[p + 1][0] == op.LOAD_NAME
                and code[p + 2][0] == op.LOAD_CONST
                and code[p + 3][0] == op.BINOP
                and code[p + 4][0] == op.CALL and code[p + 4][1] == 1):
            return (p + 5, code[p][1], code[p + 1][1], code[p + 2][1],
                    bmap[code[p + 3][1]])
        if (p + 2 < ncode and code[p][0] == op.LOAD_NAME
                and code[p + 1][0] == op.LOAD_NAME
                and code[p + 2][0] == op.CALL and code[p + 2][1] == 1):
            return (p + 3, code[p][1], code[p + 1][1], -1, 0)
        if (p + 2 < ncode and code[p][0] == op.LOAD_NAME
                and code[p + 1][0] == op.LOAD_CONST
                and code[p + 2][0] == op.CALL and code[p + 2][1] == 1):
            return (p + 3, code[p][1], -1, code[p + 1][1], 0)
        return None

    i = 0
    while i < ncode:
        o = code[i][0]
        arg = code[i][1]
        ln = lines[i] if i < len(lines) else 0
        cn = cols[i] if i < len(cols) else 0
        if debug:
            # plain decode only — no fusion (1:1 pc ↔ line for stepping)
            if o == op.BINOP:
                emit(o, bmap[arg], ln, cn, i, i)
            elif o == op.UNOP:
                emit(o, umap[arg], ln, cn, i, i)
            else:
                emit(o, arg, ln, cn, i, i)
            i += 1
            continue
        # SP_CALL1_CALL1_BINOP_RETURN: f1(a1) OP3 f2(a2) then return —
        # fuses the whole `fib(n-1)+fib(n-2)` else-branch (12 ops) into one.
        h1 = call1_at(i)
        if h1 is not None:
            h2 = call1_at(h1[0])
            if (h2 is not None and h2[0] + 1 < ncode
                    and code[h2[0]][0] == op.BINOP
                    and code[h2[0] + 1][0] == op.RETURN
                    and not blocked(i, h2[0] + 1)):
                emit(SP_CALL1_CALL1_BINOP_RETURN,
                     (h1[1], h1[2], h1[3], h1[4],
                      h2[1], h2[2], h2[3], h2[4],
                      bmap[code[h2[0]][1]]),
                     ln, cn, i, h2[0] + 1)
                i = h2[0] + 2
                continue
        # SP_CALL1_BINOP_RETURN: return TOS OP2 f(a1 OP1 c1) — the call1 side
        # covers all three call1_at arg forms (sentinels). Trailing (a_ln, a_cn)
        # is the arg name's own source position for precise undefined-name
        # errors (the fused op's single line/col is the group start).
        h1 = call1_at(i)
        if (h1 is not None and h1[0] + 1 < ncode
                and code[h1[0]][0] == op.BINOP
                and code[h1[0] + 1][0] == op.RETURN
                and not blocked(i, h1[0] + 1)):
            emit(SP_CALL1_BINOP_RETURN,
                 (h1[1], h1[2], h1[3], h1[4], bmap[code[h1[0]][1]],
                  lines[i + 1], cols[i + 1]),
                 ln, cn, i, h1[0] + 1)
            i = h1[0] + 2
            continue
        # SP_CALL1_RETURN: return f(a1 OP1 c1) — all three call1_at arg forms.
        if (h1 is not None and h1[0] < ncode
                and code[h1[0]][0] == op.RETURN
                and not blocked(i, h1[0])):
            emit(SP_CALL1_RETURN,
                 (h1[1], h1[2], h1[3], h1[4], lines[i + 1], cols[i + 1]),
                 ln, cn, i, h1[0])
            i = h1[0] + 1
            continue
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
                 (code[i][1], code[i + 1][1], code[i + 2][1],
                  bmap[code[i + 3][1]], lines[i + 1], cols[i + 1]),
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
        # SP_LOAD_NAME_RETURN / SP_LOAD_NAME_JUMP
        if (i + 1 < ncode and code[i][0] == op.LOAD_NAME
                and not blocked(i, i + 1)):
            if code[i + 1][0] == op.RETURN:
                emit(SP_LOAD_NAME_RETURN, code[i][1], ln, cn, i, i + 1)
                i += 2
                continue
            if code[i + 1][0] == op.JUMP:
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
    # per-op: does this op need line/col sync (i.e. can it raise)?
    # _COV syncs every op so line coverage also sees pure load/store lines.
    syncs = ([True] * len(ops) if _COV else
             [o not in (op.LOAD_CONST, op.LOAD_NAME, op.POP, op.DUP) for o in ops])
    # prologue-slimming flags: which interpreter resources this body touches.
    # Handlers referencing a resource only run when the matching op exists, so
    # exec_proto may leave the corresponding locals unbound (and skip the
    # method-binding cost) when the flag is False.
    u_binop = u_unop = u_index = u_field = u_call = u_iter = False
    makes_closure = False
    needs_stack = False
    for o in ops:
        if o == op.UNOP:
            u_unop = True
        elif o in (op.LOAD_INDEX, op.STORE_INDEX):
            u_index = True
        elif o == op.LOAD_FIELD:
            u_field = True
        elif o == op.ITER_NEW or o == op.ITER_NEXT or o == op.ITER_POP:
            u_iter = True
        if o == op.MAKE_LAMBDA or o == op.BUILD_FN:
            makes_closure = True
        if o == op.CALL or o in (SP_CALL1_NAME_CONST_BINOP, SP_CALL1_BINOP_RETURN,
                                 SP_CALL1_RETURN, SP_CALL1_CALL1_BINOP_RETURN):
            u_call = True
        if o == op.BINOP or o in (SP_NAME_CONST_BINOP, SP_BINOP_RETURN,
                                  SP_NAME_CONST_BINOP_JIF, SP_CALL1_NAME_CONST_BINOP,
                                  SP_NAME_NAME_BINOP_STORE, SP_NAME_CONST_BINOP_STORE,
                                  SP_CALL1_BINOP_RETURN, SP_CALL1_RETURN,
                                  SP_CALL1_CALL1_BINOP_RETURN):
            u_binop = True
        if o not in _NO_STACK_OPS:
            needs_stack = True
    # Whole-body shape recognition (post-fusion): the fib / divide-and-conquer
    # ternary `c ? r : f1(..) OP f2(..)` compiles to exactly
    # [SP_NAME_CONST_BINOP_JIF, SP_LOAD_NAME_RETURN, SP_CALL1_CALL1_BINOP_RETURN]
    # with the JIF falling through to the call. exec_proto dispatches shape 1
    # to _exec_tern (no opcode loop). Shapes 2-5 (see _exec_tern_s) extend the
    # same straight-line treatment:
    #   2: [CALL1_CALL1_BINOP_RETURN]        no-cond double-call tail
    #   3: [JIF, LNR, CALL1_RETURN]          single-call ternary
    #   4: [LOAD_NAME, CALL1_BINOP_RETURN]   no-cond `a OP f(..)` tail
    #   5: [JIF, LNR, LOAD_NAME, CALL1_BINOP_RETURN] ternary + `a OP f(..)`
    shape = 0
    if not debug and (len(ops) == 3 and ops[0] == SP_NAME_CONST_BINOP_JIF
            and ops[1] == SP_LOAD_NAME_RETURN
            and ops[2] == SP_CALL1_CALL1_BINOP_RETURN
            and args[0][3] == 2):
        shape = 1
    elif not debug and (len(ops) == 1 and ops[0] == SP_CALL1_CALL1_BINOP_RETURN):
        shape = 2
    elif not debug and (len(ops) == 3 and ops[0] == SP_NAME_CONST_BINOP_JIF
            and ops[1] == SP_LOAD_NAME_RETURN
            and ops[2] == SP_CALL1_RETURN
            and args[0][3] == 2):
        shape = 3
    elif not debug and (len(ops) == 2 and ops[0] == op.LOAD_NAME
            and ops[1] == SP_CALL1_BINOP_RETURN):
        shape = 4
    elif not debug and (len(ops) == 4 and ops[0] == SP_NAME_CONST_BINOP_JIF
            and ops[1] == SP_LOAD_NAME_RETURN
            and ops[2] == op.LOAD_NAME
            and ops[3] == SP_CALL1_BINOP_RETURN
            and args[0][3] == 2):
        shape = 5
    return _Fast(ops, args, alines, acols, syncs, name_cache, name_slot,
                 slot_of, nslots, param_slots, proto.consts, proto.names,
                 len(ops), len(proto.params),
                 makes_closure, u_binop, u_unop, u_index, u_field, u_call,
                 u_iter, needs_stack, shape)


# Fast ops that never touch the operand stack — a proto whose ops are all in
# this set can run without allocating the stack list.
_NO_STACK_OPS = frozenset({
    SP_NAME_CONST_BINOP_JIF, SP_CALL1_CALL1_BINOP_RETURN,
    SP_NAME_NAME_BINOP_STORE, SP_NAME_CONST_BINOP_STORE,
    SP_LOAD_NAME_RETURN, SP_CALL1_RETURN, op.JUMP, op.ITER_POP,
})


class _Fast:
    """Per-proto decoded interpreter program (built once, reused per call)."""
    __slots__ = ("ops", "args", "lines", "cols", "syncs", "name_cache",
                 "name_slot", "name_slot_neg", "slot_of", "nslots", "param_slots",
                 "consts", "names", "ncode", "nparams", "makes_closure",
                 "u_binop", "u_unop", "u_index", "u_field", "u_call", "u_iter",
                 "needs_stack", "shape")

    def __init__(self, ops, args, lines, cols, syncs, name_cache, name_slot,
                 slot_of, nslots, param_slots, consts, names, ncode,
                 nparams, makes_closure, u_binop, u_unop, u_index, u_field,
                 u_call, u_iter, needs_stack, shape):
        self.ops = ops
        self.args = args
        self.lines = lines
        self.cols = cols
        self.syncs = syncs
        self.name_cache = name_cache
        self.name_slot = name_slot
        self.name_slot_neg = [-1] * len(name_slot)
        self.slot_of = slot_of
        self.nslots = nslots
        self.param_slots = param_slots
        self.consts = consts
        self.names = names
        self.ncode = ncode
        self.nparams = nparams
        self.makes_closure = makes_closure
        self.u_binop = u_binop
        self.u_unop = u_unop
        self.u_index = u_index
        self.u_field = u_field
        self.u_call = u_call
        self.u_iter = u_iter
        self.needs_stack = needs_stack
        self.shape = shape


def _apply_binop(binop, s: int, a: Any, b: Any) -> Any:
    if type(a) is int and type(b) is int:
        if s == BOP_ADD:
            return a + b
        if s == BOP_LT:
            return a < b
        if s == BOP_SUB:
            return a - b
        if s == BOP_MUL:
            return a * b
        if s == BOP_GT:
            return a > b
        if s == BOP_LE:
            return a <= b
        if s == BOP_GE:
            return a >= b
        if s == BOP_EQ:
            return a == b
        if s == BOP_NE:
            return a != b
        if s == BOP_DIV:
            if b == 0:
                raise FTError("div0")
            return a // b
        if s == BOP_MOD:
            if b == 0:
                raise FTError("mod0")
            return a % b
        return binop(_BOP_STR[s], a, b)
    return binop(_BOP_STR[s], a, b)


# True while an `ft debug` session runs (ft/debug.py): _fast_code returns
# unfused debug bundles (no superops / no shape) so every source line stays
# a distinct op for breakpoints and stepping. Session-local, reset in a
# finally; normal runs pay one global-load branch in _fast_code.
_DBG = False

# True while an `ft cover` run collects line coverage (ft/cover.py): the
# bundle is built unfused (like _DBG) *and* every op syncs its line, so
# lines whose ops are all non-raising loads/stores (e.g. a bare `x`
# statement: LOAD_NAME+POP — neither syncs normally) are still observed on
# the line-change hook. Separate `_fast_cov` cache so debug/normal bundles
# keep their own sync masks.
_COV = False


def _fast_code(proto: "Proto"):
    if _COV:
        fc = getattr(proto, "_fast_cov", None)
        if fc is None:
            fc = _build_fast(proto, debug=True)
            try:
                proto._fast_cov = fc
            except AttributeError:
                pass
        return fc
    if _DBG:
        fc = getattr(proto, "_fast_dbg", None)
        if fc is None:
            fc = _build_fast(proto, debug=True)
            try:
                proto._fast_dbg = fc
            except AttributeError:
                pass
        return fc
    fc = getattr(proto, "_fast_code", None)
    if fc is None:
        fc = _build_fast(proto)
        try:
            proto._fast_code = fc
        except AttributeError:
            pass
    return fc


# _Fast bundles with ≥1 live name-cache pin. Pins are written only on a
# SP_CALL1 cache miss (rare after warmup), so this set stays tiny; flushing
# it is O(pins) instead of walking every proto ever compiled (the REPL's
# old per-line `_seen` walk was O(lines²)).
_PINNED: set = set()


def flush_name_pins() -> None:
    """Drop every pinned name lookup (call at VM construction).

    The SP_CALL1 cache lives on the proto's _Fast bundle and survives VM
    boundaries; callers that rebind globals (REPL lines) or start a fresh
    VM over a reused module must clear it so redefinitions are picked up.
    Only protos that actually pinned are tracked, so this is O(pins), not
    O(protos ever compiled). Pop-loop (not copy+clear) so a concurrent
    pin re-registers instead of vanishing unflushed."""
    while _PINNED:
        fc = _PINNED.pop()
        fc.name_cache[:] = [_MISSING] * len(fc.name_cache)


@dataclass
class Function:
    proto_idx: int
    name: str
    params: List[str]
    defaults: Dict[str, Any] = field(default_factory=dict)
    closure: Optional["Frame"] = None
    _proto: Any = None  # Proto this function runs (bound at creation)
    _fc: Any = None     # cached _Fast bundle after first bind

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


class Frame:
    """Call/REPL frame. Slotted + cheap init — created on every FT call."""
    __slots__ = ("locals", "parent", "slots", "slot_of")

    def __init__(self, parent: Optional["Frame"] = None,
                 slots: Optional[List[Any]] = None,
                 slot_of: Optional[Dict[str, int]] = None) -> None:
        self.parent = parent
        self.slots = slots
        self.slot_of = slot_of
        self.locals = {}

    def get(self, name: str) -> Any:
        f: Optional[Frame] = self
        while f is not None:
            so = f.slot_of
            if so is not None:
                i = so.get(name, -1)
                if i >= 0 and f.slots[i] is not _MISSING:
                    return f.slots[i]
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
            so = f.slot_of
            if so is not None:
                i = so.get(name, -1)
                if i >= 0 and f.slots[i] is not _MISSING:
                    f.slots[i] = val
                    return
            if f.locals.get(name, _MISSING) is not _MISSING:
                f.locals[name] = val
                return
            f = f.parent
        self.define(name, val)

    def define(self, name: str, val: Any) -> None:
        so = self.slot_of
        if so is not None:
            i = so.get(name, -1)
            if i >= 0:
                self.slots[i] = val
                return
        self.locals[name] = val


class VM:
    def __init__(self, mod: Module, globals: Optional[Frame] = None):
        self.mod = mod
        self.output: List[str] = []
        self.cur_line = 0
        self.cur_col = 0
        self.depth = 0
        self._dbg = None  # ft.debug.Debugger while an ft debug session runs
        self._depth_tls = threading.local()
        self._depth_tls.d = 0
        self.globals = globals if globals is not None else Frame()
        # bind all named function protos as globals
        for i, p in enumerate(mod.protos):
            p._pi = i
            if p.name and not p.name.startswith("<"):
                self.globals.define(p.name, Function(proto_idx=i, name=p.name, params=p.params, closure=self.globals, _proto=p))
        # Names bound to per-call values anywhere in the module (params and
        # STORE_NAME targets) may resolve differently on every call — the
        # SP_CALL1 name cache must never pin them. Only names outside this set
        # (globals defined via F/define, builtins) are stable enough to cache.
        # Stamped per proto so foreign protos (REPL) keep their birth guard.
        mutable: set = set()
        for p in mod.protos:
            mutable.update(p.params)
            for o, a in p.code:
                if o == op.STORE_NAME:
                    mutable.add(p.names[a])
        for p in mod.protos:
            p._dyn = mutable
        flush_name_pins()  # drop pins from earlier runs/lines (reused modules, REPL)

    def run_main(self) -> Any:
        global _CUR_VM
        names = [p.name for p in self.mod.protos]
        if "main" not in names:
            raise FTError("no main()")
        idx = max(i for i, p in enumerate(self.mod.protos) if p.name == "main")
        fn = Function(proto_idx=idx, name="main", params=self.mod.protos[idx].params, closure=self.globals,
                      _proto=self.mod.protos[idx])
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
            proto = fn._proto
            if proto is None:
                proto = self.mod.protos[fn.proto_idx]
                fn._proto = proto
            if len(args) != len(proto.params):
                raise FTError(f"{fn.name} expects {len(proto.params)} args, got {len(args)}")
            frame = Frame(parent=fn.closure or self.globals)
            fc = self._bind_args(frame, proto, args)
            prev = _CUR_VM
            _CUR_VM = self
            try:
                return self.exec_proto(proto, frame, fc)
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

    def _bind_args(self, frame: Frame, proto: Proto, args: List[Any]) -> Any:
        """Install the proto's slot layout on a fresh call frame and fill the
        params. Returns the proto's _Fast bundle so callers can skip a second
        lookup. Duplicated params map to their last slot (dict last-wins)."""
        fc = _fast_code(proto)
        n = fc.nslots
        if n:
            frame.slot_of = fc.slot_of
            sl = [_MISSING] * n
            frame.slots = sl
            ps = fc.param_slots
            for i, si in enumerate(ps):
                sl[si] = args[i]
        else:
            fl = frame.locals
            for pname, val in zip(proto.params, args):
                fl[pname] = val
        return fc

    def _exec_tern(self, fc: Any, frame: Frame, proto: Proto,
                   free: Optional[List[Any]] = None) -> Any:
        """Whole-body fast path for `cn OP c ? rn : f1(a1 OP1 c1) OP3 f2(a2
        OP2 c2)` (fc.shape == 1 — the fib / divide-and-conquer ternary).
        Runs the three fused ops as straight-line code with no opcode loop.
        Semantics mirror the generic SP_NAME_CONST_BINOP_JIF /
        SP_LOAD_NAME_RETURN / SP_CALL1_CALL1_BINOP_RETURN handlers exactly.
        Shapes 2-5 share the same contract via _exec_tern_s.

        `free` is the child-frame pool threaded through nested shape calls
        so one activation chain shares a single LIFO of closure-free frames
        (created lazily at first entry; a local — never shared across
        threads). Reused frames reset locals/slot state."""
        sh = fc.shape
        if sh != 1:
            return self._exec_tern_s(fc, frame, proto, sh, free)
        args = fc.args
        consts = fc.consts
        names = fc.names
        if frame.slot_of is fc.slot_of and frame.slots is not None:
            slots = frame.slots
            ns = fc.name_slot
        else:
            slots = None
            ns = fc.name_slot_neg
        (BOP_ADD_, BOP_SUB_, BOP_MUL_, BOP_DIV_, BOP_MOD_, BOP_EQ_,
         BOP_NE_, BOP_LT_, BOP_GT_, BOP_LE_, BOP_GE_) = _BOPS

        # ---- op1: SP_NAME_CONST_BINOP_JIF — test `cn OP c` ----
        # Position sync is deferred to the ops that can actually raise
        # (frame_get / apply_binop fallback) — int compares never raise.
        # Mirrors exec_proto's per-op code_syncs rule and keeps the fib
        # base/recursive tests off the line/col bookkeeping.
        n0, c0, s0, _tgt = args[0]
        si = ns[n0]
        if si >= 0:
            v = slots[si]
            if v is _MISSING:
                ln = fc.lines[0]
                if ln != self.cur_line:
                    self.cur_line = ln
                cn = fc.cols[0]
                if cn != self.cur_col:
                    self.cur_col = cn
                v = frame.get(names[n0])
        else:
            nm = names[n0]
            v = frame.locals.get(nm, _MISSING)
            if v is _MISSING:
                ln = fc.lines[0]
                if ln != self.cur_line:
                    self.cur_line = ln
                cn = fc.cols[0]
                if cn != self.cur_col:
                    self.cur_col = cn
                v = frame.get(nm)
        b = consts[c0]
        if type(v) is int and type(b) is int:
            if s0 == BOP_LT_:
                hit = v < b
            elif s0 == BOP_LE_:
                hit = v <= b
            elif s0 == BOP_GT_:
                hit = v > b
            elif s0 == BOP_GE_:
                hit = v >= b
            elif s0 == BOP_EQ_:
                hit = v == b
            elif s0 == BOP_NE_:
                hit = v != b
            else:
                ln = fc.lines[0]
                if ln != self.cur_line:
                    self.cur_line = ln
                cn = fc.cols[0]
                if cn != self.cur_col:
                    self.cur_col = cn
                hit = _apply_binop(self.binop, s0, v, b)
        else:
            ln = fc.lines[0]
            if ln != self.cur_line:
                self.cur_line = ln
            cn = fc.cols[0]
            if cn != self.cur_col:
                self.cur_col = cn
            hit = _apply_binop(self.binop, s0, v, b)
        if hit:
            # ---- op2: SP_LOAD_NAME_RETURN — return rn ----
            # Sync deferred to the only raising path (undefined name).
            nidx = args[1]
            si = ns[nidx]
            if si >= 0:
                rv = slots[si]
                if rv is not _MISSING:
                    return rv
            nm = names[nidx]
            rv = frame.locals.get(nm, _MISSING)
            if rv is _MISSING:
                ln = fc.lines[1]
                if ln != self.cur_line:
                    self.cur_line = ln
                cn = fc.cols[1]
                if cn != self.cur_col:
                    self.cur_col = cn
                return frame.get(nm)
            return rv
        # ---- op3: SP_CALL1_CALL1_BINOP_RETURN — f1(..) OP3 f2(..) ----
        ln = fc.lines[2]
        if ln != self.cur_line:
            self.cur_line = ln
        cn = fc.cols[2]
        if cn != self.cur_col:
            self.cur_col = cn
        f1, a1, c1, s1, f2, a2, c2, s2, s3 = args[2]
        if free is None:
            free = []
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
        try:
            name_cache = fc.name_cache
            mutable = proto._dyn
            binop = self.binop
            call = self.call
            exec_proto = self.exec_proto
            apply_binop = _apply_binop
            si = ns[f1]
            if si >= 0:
                fn = slots[si]
                if fn is _MISSING:
                    fn = frame.get(names[f1])
            else:
                fn = name_cache[f1]
                if fn is _MISSING:
                    nm = names[f1]
                    fn = frame.locals.get(nm, _MISSING)
                    if fn is _MISSING:
                        fn = frame.get(nm)
                    if nm not in mutable and (
                            fn.__class__ is Function or isinstance(fn, BuiltinFn)):
                        name_cache[f1] = fn
                        _PINNED.add(fc)
            if a1 >= 0:
                si = ns[a1]
                if si >= 0:
                    av = slots[si]
                    if av is _MISSING:
                        av = frame.get(names[a1])
                else:
                    nm = names[a1]
                    av = frame.locals.get(nm, _MISSING)
                    if av is _MISSING:
                        av = frame.get(nm)
                if c1 >= 0:
                    b = consts[c1]
                    if type(av) is int and type(b) is int and s1 == BOP_SUB_:
                        av = av - b
                    elif type(av) is int and type(b) is int and s1 == BOP_ADD_:
                        av = av + b
                    elif type(av) is int and type(b) is int and s1 == BOP_MUL_:
                        av = av * b
                    elif type(av) is int and type(b) is int and s1 == BOP_LT_:
                        av = av < b
                    else:
                        av = apply_binop(binop, s1, av, b)
            else:
                av = consts[c1]
            if fn.__class__ is Function:
                ffc = fn._fc
                if ffc is None:
                    fproto = fn._proto
                    if fproto is None:
                        fproto = fn._proto = self.mod.protos[fn.proto_idx]
                    ffc = fn._fc = _fast_code(fproto)
                else:
                    fproto = fn._proto
                if 1 != ffc.nparams:
                    raise FTError(f"{fn.name} expects {ffc.nparams} args, got 1")
                if free and not ffc.makes_closure:
                    nframe = free.pop()
                    if nframe.locals:
                        nframe.locals.clear()
                    nframe.parent = fn.closure or self.globals
                else:
                    nframe = Frame(parent=fn.closure or self.globals)
                if ffc.nslots:
                    sl = nframe.slots
                    if ffc.shape and sl is not None and nframe.slot_of is ffc.slot_of:
                        # Shape bodies carry no STORE_NAME, and op3 enforces
                        # nparams == 1 above, so nslots == 1: overwriting the
                        # single param slot fully re-initializes the frame.
                        sl[ffc.param_slots[0]] = av
                    else:
                        nframe.slot_of = ffc.slot_of
                        sl = [_MISSING] * ffc.nslots
                        nframe.slots = sl
                        sl[ffc.param_slots[0]] = av
                else:
                    nframe.slot_of = None
                    nframe.slots = None
                    nframe.locals[fproto.params[0]] = av
                try:
                    if ffc.shape:
                        left = self._exec_tern(ffc, nframe, fproto, free)
                    else:
                        left = exec_proto(fproto, nframe, ffc)
                except RecursionError:
                    raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col) from None
                finally:
                    if not ffc.makes_closure:
                        free.append(nframe)
            else:
                left = call(fn, [av])
            si = ns[f2]
            if si >= 0:
                fn = slots[si]
                if fn is _MISSING:
                    fn = frame.get(names[f2])
            else:
                fn = name_cache[f2]
                if fn is _MISSING:
                    nm = names[f2]
                    fn = frame.locals.get(nm, _MISSING)
                    if fn is _MISSING:
                        fn = frame.get(nm)
                    if nm not in mutable and (
                            fn.__class__ is Function or isinstance(fn, BuiltinFn)):
                        name_cache[f2] = fn
                        _PINNED.add(fc)
            if a2 >= 0:
                si = ns[a2]
                if si >= 0:
                    av = slots[si]
                    if av is _MISSING:
                        av = frame.get(names[a2])
                else:
                    nm = names[a2]
                    av = frame.locals.get(nm, _MISSING)
                    if av is _MISSING:
                        av = frame.get(nm)
                if c2 >= 0:
                    b = consts[c2]
                    if type(av) is int and type(b) is int and s2 == BOP_SUB_:
                        av = av - b
                    elif type(av) is int and type(b) is int and s2 == BOP_ADD_:
                        av = av + b
                    elif type(av) is int and type(b) is int and s2 == BOP_MUL_:
                        av = av * b
                    elif type(av) is int and type(b) is int and s2 == BOP_LT_:
                        av = av < b
                    else:
                        av = apply_binop(binop, s2, av, b)
            else:
                av = consts[c2]
            if fn.__class__ is Function:
                ffc = fn._fc
                if ffc is None:
                    fproto = fn._proto
                    if fproto is None:
                        fproto = fn._proto = self.mod.protos[fn.proto_idx]
                    ffc = fn._fc = _fast_code(fproto)
                else:
                    fproto = fn._proto
                if 1 != ffc.nparams:
                    raise FTError(f"{fn.name} expects {ffc.nparams} args, got 1")
                if free and not ffc.makes_closure:
                    nframe = free.pop()
                    if nframe.locals:
                        nframe.locals.clear()
                    nframe.parent = fn.closure or self.globals
                else:
                    nframe = Frame(parent=fn.closure or self.globals)
                if ffc.nslots:
                    sl = nframe.slots
                    if ffc.shape and sl is not None and nframe.slot_of is ffc.slot_of:
                        # Same shape-children invariant as the f1 setup above.
                        sl[ffc.param_slots[0]] = av
                    else:
                        nframe.slot_of = ffc.slot_of
                        sl = [_MISSING] * ffc.nslots
                        nframe.slots = sl
                        sl[ffc.param_slots[0]] = av
                else:
                    nframe.slot_of = None
                    nframe.slots = None
                    nframe.locals[fproto.params[0]] = av
                try:
                    if ffc.shape:
                        right = self._exec_tern(ffc, nframe, fproto, free)
                    else:
                        right = exec_proto(fproto, nframe, ffc)
                except RecursionError:
                    raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col) from None
                finally:
                    if not ffc.makes_closure:
                        free.append(nframe)
            else:
                right = call(fn, [av])
            if type(left) is int and type(right) is int:
                if s3 == BOP_ADD_:
                    return left + right
                if s3 == BOP_SUB_:
                    return left - right
                if s3 == BOP_MUL_:
                    return left * right
                if s3 == BOP_DIV_:
                    if right == 0:
                        raise FTError("div0")
                    return left // right
                if s3 == BOP_MOD_:
                    if right == 0:
                        raise FTError("mod0")
                    return left % right
            return apply_binop(binop, s3, left, right)
        finally:
            tls.d = d - 1

    def _exec_tern_s(self, fc: Any, frame: Frame, proto: Proto, sh: int,
                     free: Optional[List[Any]] = None) -> Any:
        """Whole-body fast path for fc.shape 2-5 (see _build_fast recognition).
        Shape 2: no-cond double-call tail `f1(a1 OP1 c1) OP3 f2(a2 OP2 c2)`.
        Shape 3: single-call ternary `cn OP c ? rn : f(a OP1 c1)`.
        Shape 4: no-cond `t OP3 f(a OP1 c1)` tail (t a plain name).
        Shape 5: ternary + `t OP3 f(a OP1 c1)` tail.
        Straight-line code, no opcode loop; semantics mirror the generic
        SP_CALL1_CALL1_BINOP_RETURN / SP_CALL1_RETURN / SP_CALL1_BINOP_RETURN
        handlers exactly (int fast paths / apply_binop fallback / name_cache
        pin / _dyn guard / recursion limit / non-closure frame reuse; free = child-frame pool threaded down).
        Setup mirrors _exec_tern: line/col sync deferred to raising points,
        frame_get/frame_locals touched inline on miss paths only, call-path
        bindings sunk into the call section, shape-2 depth accounted once
        for both serial calls."""
        args = fc.args
        consts = fc.consts
        names = fc.names
        if frame.slot_of is fc.slot_of and frame.slots is not None:
            slots = frame.slots
            ns = fc.name_slot
        else:
            slots = None
            ns = fc.name_slot_neg
        (BOP_ADD_, BOP_SUB_, BOP_MUL_, BOP_DIV_, BOP_MOD_, BOP_EQ_,
         BOP_NE_, BOP_LT_, BOP_GT_, BOP_LE_, BOP_GE_) = _BOPS

        if sh == 2:
            # ---- SP_CALL1_CALL1_BINOP_RETURN at args[0] — f1(..) OP3 f2(..) ----
            # Eager sync: the whole body is calls that can raise (op3 rule).
            ln = fc.lines[0]
            if ln != self.cur_line:
                self.cur_line = ln
            cn = fc.cols[0]
            if cn != self.cur_col:
                self.cur_col = cn
            f1, a1, c1, s1, f2, a2, c2, s2, s3 = args[0]
            if free is None:
                free = []
            # Depth once for both serial calls (mirrors _exec_tern op3): peak
            # chain depth and each MAX_CALL_DEPTH trigger equal the old
            # per-call inc/dec; tests only assert "recursion limit".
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
            try:
                name_cache = fc.name_cache
                mutable = proto._dyn
                binop = self.binop
                call = self.call
                exec_proto = self.exec_proto
                apply_binop = _apply_binop
                # ---- left call: f1(a1 OP1 c1) ----
                si = ns[f1]
                if si >= 0:
                    fn = slots[si]
                    if fn is _MISSING:
                        fn = frame.get(names[f1])
                else:
                    fn = name_cache[f1]
                    if fn is _MISSING:
                        nm = names[f1]
                        fn = frame.locals.get(nm, _MISSING)
                        if fn is _MISSING:
                            fn = frame.get(nm)
                        if nm not in mutable and (
                                fn.__class__ is Function or isinstance(fn, BuiltinFn)):
                            name_cache[f1] = fn
                            _PINNED.add(fc)
                if a1 >= 0:
                    si = ns[a1]
                    if si >= 0:
                        av = slots[si]
                        if av is _MISSING:
                            av = frame.get(names[a1])
                    else:
                        nm = names[a1]
                        av = frame.locals.get(nm, _MISSING)
                        if av is _MISSING:
                            av = frame.get(nm)
                    if c1 >= 0:
                        b = consts[c1]
                        if type(av) is int and type(b) is int and s1 == BOP_SUB_:
                            av = av - b
                        elif type(av) is int and type(b) is int and s1 == BOP_ADD_:
                            av = av + b
                        elif type(av) is int and type(b) is int and s1 == BOP_MUL_:
                            av = av * b
                        elif type(av) is int and type(b) is int and s1 == BOP_LT_:
                            av = av < b
                        else:
                            av = apply_binop(binop, s1, av, b)
                else:
                    av = consts[c1]
                if fn.__class__ is Function:
                    ffc = fn._fc
                    if ffc is None:
                        fproto = fn._proto
                        if fproto is None:
                            fproto = fn._proto = self.mod.protos[fn.proto_idx]
                        ffc = fn._fc = _fast_code(fproto)
                    else:
                        fproto = fn._proto
                    if 1 != ffc.nparams:
                        raise FTError(f"{fn.name} expects {ffc.nparams} args, got 1")
                    if free and not ffc.makes_closure:
                        nframe = free.pop()
                        if nframe.locals:
                            nframe.locals.clear()
                        nframe.parent = fn.closure or self.globals
                    else:
                        nframe = Frame(parent=fn.closure or self.globals)
                    if ffc.nslots:
                        sl = nframe.slots
                        if ffc.shape and sl is not None and nframe.slot_of is ffc.slot_of:
                            # Shape bodies carry no STORE_NAME and nparams == 1
                            # => nslots == 1: overwriting the param slot fully
                            # re-initializes the reused frame (mirrors op3).
                            sl[ffc.param_slots[0]] = av
                        else:
                            nframe.slot_of = ffc.slot_of
                            sl = [_MISSING] * ffc.nslots
                            nframe.slots = sl
                            sl[ffc.param_slots[0]] = av
                    else:
                        nframe.slot_of = None
                        nframe.slots = None
                        nframe.locals[fproto.params[0]] = av
                    try:
                        if ffc.shape:
                            left = self._exec_tern(ffc, nframe, fproto, free)
                        else:
                            left = exec_proto(fproto, nframe, ffc)
                    except RecursionError:
                        raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col) from None
                    finally:
                        if not ffc.makes_closure:
                            free.append(nframe)
                else:
                    left = call(fn, [av])
                # ---- right call: f2(a2 OP2 c2) ----
                si = ns[f2]
                if si >= 0:
                    fn = slots[si]
                    if fn is _MISSING:
                        fn = frame.get(names[f2])
                else:
                    fn = name_cache[f2]
                    if fn is _MISSING:
                        nm = names[f2]
                        fn = frame.locals.get(nm, _MISSING)
                        if fn is _MISSING:
                            fn = frame.get(nm)
                        if nm not in mutable and (
                                fn.__class__ is Function or isinstance(fn, BuiltinFn)):
                            name_cache[f2] = fn
                            _PINNED.add(fc)
                if a2 >= 0:
                    si = ns[a2]
                    if si >= 0:
                        av = slots[si]
                        if av is _MISSING:
                            av = frame.get(names[a2])
                    else:
                        nm = names[a2]
                        av = frame.locals.get(nm, _MISSING)
                        if av is _MISSING:
                            av = frame.get(nm)
                    if c2 >= 0:
                        b = consts[c2]
                        if type(av) is int and type(b) is int and s2 == BOP_SUB_:
                            av = av - b
                        elif type(av) is int and type(b) is int and s2 == BOP_ADD_:
                            av = av + b
                        elif type(av) is int and type(b) is int and s2 == BOP_MUL_:
                            av = av * b
                        elif type(av) is int and type(b) is int and s2 == BOP_LT_:
                            av = av < b
                        else:
                            av = apply_binop(binop, s2, av, b)
                else:
                    av = consts[c2]
                if fn.__class__ is Function:
                    ffc = fn._fc
                    if ffc is None:
                        fproto = fn._proto
                        if fproto is None:
                            fproto = fn._proto = self.mod.protos[fn.proto_idx]
                        ffc = fn._fc = _fast_code(fproto)
                    else:
                        fproto = fn._proto
                    if 1 != ffc.nparams:
                        raise FTError(f"{fn.name} expects {ffc.nparams} args, got 1")
                    if free and not ffc.makes_closure:
                        nframe = free.pop()
                        if nframe.locals:
                            nframe.locals.clear()
                        nframe.parent = fn.closure or self.globals
                    else:
                        nframe = Frame(parent=fn.closure or self.globals)
                    if ffc.nslots:
                        sl = nframe.slots
                        if ffc.shape and sl is not None and nframe.slot_of is ffc.slot_of:
                            # Same shape-child invariant as the f1 setup above.
                            sl[ffc.param_slots[0]] = av
                        else:
                            nframe.slot_of = ffc.slot_of
                            sl = [_MISSING] * ffc.nslots
                            nframe.slots = sl
                            sl[ffc.param_slots[0]] = av
                    else:
                        nframe.slot_of = None
                        nframe.slots = None
                        nframe.locals[fproto.params[0]] = av
                    try:
                        if ffc.shape:
                            right = self._exec_tern(ffc, nframe, fproto, free)
                        else:
                            right = exec_proto(fproto, nframe, ffc)
                    except RecursionError:
                        raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col) from None
                    finally:
                        if not ffc.makes_closure:
                            free.append(nframe)
                else:
                    right = call(fn, [av])
                if type(left) is int and type(right) is int:
                    if s3 == BOP_ADD_:
                        return left + right
                    if s3 == BOP_SUB_:
                        return left - right
                    if s3 == BOP_MUL_:
                        return left * right
                    if s3 == BOP_DIV_:
                        if right == 0:
                            raise FTError("div0")
                        return left // right
                    if s3 == BOP_MOD_:
                        if right == 0:
                            raise FTError("mod0")
                        return left % right
                return apply_binop(binop, s3, left, right)
            finally:
                tls.d = d - 1

        # ---- shapes 3/4/5 ----
        if sh == 3 or sh == 5:
            # ---- op1: SP_NAME_CONST_BINOP_JIF — test `cn OP c` ----
            # Position sync deferred to the only raising points (frame_get /
            # apply_binop fallback) — int compares never raise (op1 rule).
            n0, c0, s0 = args[0][0], args[0][1], args[0][2]
            si = ns[n0]
            if si >= 0:
                v = slots[si]
                if v is _MISSING:
                    ln = fc.lines[0]
                    if ln != self.cur_line:
                        self.cur_line = ln
                    cn = fc.cols[0]
                    if cn != self.cur_col:
                        self.cur_col = cn
                    v = frame.get(names[n0])
            else:
                nm = names[n0]
                v = frame.locals.get(nm, _MISSING)
                if v is _MISSING:
                    ln = fc.lines[0]
                    if ln != self.cur_line:
                        self.cur_line = ln
                    cn = fc.cols[0]
                    if cn != self.cur_col:
                        self.cur_col = cn
                    v = frame.get(nm)
            b = consts[c0]
            if type(v) is int and type(b) is int:
                if s0 == BOP_LT_:
                    hit = v < b
                elif s0 == BOP_LE_:
                    hit = v <= b
                elif s0 == BOP_GT_:
                    hit = v > b
                elif s0 == BOP_GE_:
                    hit = v >= b
                elif s0 == BOP_EQ_:
                    hit = v == b
                elif s0 == BOP_NE_:
                    hit = v != b
                else:
                    ln = fc.lines[0]
                    if ln != self.cur_line:
                        self.cur_line = ln
                    cn = fc.cols[0]
                    if cn != self.cur_col:
                        self.cur_col = cn
                    hit = _apply_binop(self.binop, s0, v, b)
            else:
                ln = fc.lines[0]
                if ln != self.cur_line:
                    self.cur_line = ln
                cn = fc.cols[0]
                if cn != self.cur_col:
                    self.cur_col = cn
                hit = _apply_binop(self.binop, s0, v, b)
            if hit:
                # ---- op2: SP_LOAD_NAME_RETURN — return rn ----
                # Sync deferred to the only raising path (undefined name).
                nidx = args[1]
                si = ns[nidx]
                if si >= 0:
                    rv = slots[si]
                    if rv is not _MISSING:
                        return rv
                nm = names[nidx]
                rv = frame.locals.get(nm, _MISSING)
                if rv is _MISSING:
                    ln = fc.lines[1]
                    if ln != self.cur_line:
                        self.cur_line = ln
                    cn = fc.cols[1]
                    if cn != self.cur_col:
                        self.cur_col = cn
                    return frame.get(nm)
                return rv
        tosv = None
        if sh == 4 or sh == 5:
            # ---- TOS operand: plain LOAD_NAME before the call ----
            # Sync deferred to the undefined-name path (LOAD_NAME never syncs
            # in the generic loop either; the raise path pins lines[ti]).
            ti = 0 if sh == 4 else 2
            nidx = args[ti]
            si = ns[nidx]
            if si >= 0:
                tosv = slots[si]
                if tosv is _MISSING:
                    ln = fc.lines[ti]
                    if ln != self.cur_line:
                        self.cur_line = ln
                    cn = fc.cols[ti]
                    if cn != self.cur_col:
                        self.cur_col = cn
                    tosv = frame.get(names[nidx])
            else:
                nm = names[nidx]
                tosv = frame.locals.get(nm, _MISSING)
                if tosv is _MISSING:
                    ln = fc.lines[ti]
                    if ln != self.cur_line:
                        self.cur_line = ln
                    cn = fc.cols[ti]
                    if cn != self.cur_col:
                        self.cur_col = cn
                    tosv = frame.get(nm)
        if sh == 3:
            ki = 2
            f1, a1, c1, s1, a_ln, a_cn = args[2]
            s3 = 0
        elif sh == 4:
            ki = 1
            f1, a1, c1, s1, s3, a_ln, a_cn = args[1]
        else:
            ki = 3
            f1, a1, c1, s1, s3, a_ln, a_cn = args[3]
        # ---- single call1 → rv (eager sync — the call block can raise) ----
        ln = fc.lines[ki]
        if ln != self.cur_line:
            self.cur_line = ln
        cn = fc.cols[ki]
        if cn != self.cur_col:
            self.cur_col = cn
        if free is None:
            free = []
        name_cache = fc.name_cache
        mutable = proto._dyn
        binop = self.binop
        call = self.call
        exec_proto = self.exec_proto
        apply_binop = _apply_binop
        si = ns[f1]
        if si >= 0:
            fn = slots[si]
            if fn is _MISSING:
                fn = frame.get(names[f1])
        else:
            fn = name_cache[f1]
            if fn is _MISSING:
                nm = names[f1]
                fn = frame.locals.get(nm, _MISSING)
                if fn is _MISSING:
                    fn = frame.get(nm)
                if nm not in mutable and (
                        fn.__class__ is Function or isinstance(fn, BuiltinFn)):
                    name_cache[f1] = fn
                    _PINNED.add(fc)
        if a1 >= 0:
            si = ns[a1]
            if si >= 0:
                av = slots[si]
                if av is _MISSING:
                    try:
                        av = frame.get(names[a1])
                    except FTError as e:
                        raise e.locate(a_ln, a_cn)
            else:
                nm = names[a1]
                av = frame.locals.get(nm, _MISSING)
                if av is _MISSING:
                    try:
                        av = frame.get(nm)
                    except FTError as e:
                        raise e.locate(a_ln, a_cn)
            if c1 >= 0:
                b = consts[c1]
                if type(av) is int and type(b) is int and s1 == BOP_SUB_:
                    av = av - b
                elif type(av) is int and type(b) is int and s1 == BOP_ADD_:
                    av = av + b
                elif type(av) is int and type(b) is int and s1 == BOP_MUL_:
                    av = av * b
                elif type(av) is int and type(b) is int and s1 == BOP_LT_:
                    av = av < b
                else:
                    av = apply_binop(binop, s1, av, b)
        else:
            av = consts[c1]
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
            ffc = fn._fc
            if ffc is None:
                fproto = fn._proto
                if fproto is None:
                    fproto = fn._proto = self.mod.protos[fn.proto_idx]
                ffc = fn._fc = _fast_code(fproto)
            else:
                fproto = fn._proto
            if 1 != ffc.nparams:
                tls.d = d - 1
                raise FTError(f"{fn.name} expects {ffc.nparams} args, got 1")
            if free and not ffc.makes_closure:
                nframe = free.pop()
                if nframe.locals:
                    nframe.locals.clear()
                nframe.parent = fn.closure or self.globals
            else:
                nframe = Frame(parent=fn.closure or self.globals)
            if ffc.nslots:
                sl = nframe.slots
                if ffc.shape and sl is not None and nframe.slot_of is ffc.slot_of:
                    # Shape bodies carry no STORE_NAME and nparams == 1
                    # => nslots == 1: overwriting the param slot fully
                    # re-initializes the reused frame (mirrors op3).
                    sl[ffc.param_slots[0]] = av
                else:
                    nframe.slot_of = ffc.slot_of
                    sl = [_MISSING] * ffc.nslots
                    nframe.slots = sl
                    sl[ffc.param_slots[0]] = av
            else:
                nframe.slot_of = None
                nframe.slots = None
                nframe.locals[fproto.params[0]] = av
            try:
                if ffc.shape:
                    rv = self._exec_tern(ffc, nframe, fproto, free)
                else:
                    rv = exec_proto(fproto, nframe, ffc)
            except RecursionError:
                raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col) from None
            finally:
                tls.d = d - 1
                if not ffc.makes_closure:
                    free.append(nframe)
        else:
            rv = call(fn, [av])
        if sh == 3:
            return rv
        if type(tosv) is int and type(rv) is int:
            if s3 == BOP_ADD_:
                return tosv + rv
            if s3 == BOP_SUB_:
                return tosv - rv
            if s3 == BOP_MUL_:
                return tosv * rv
            if s3 == BOP_DIV_:
                if rv == 0:
                    raise FTError("div0")
                return tosv // rv
            if s3 == BOP_MOD_:
                if rv == 0:
                    raise FTError("mod0")
                return tosv % rv
        return apply_binop(binop, s3, tosv, rv)

    def exec_proto(self, proto: Proto, frame: Frame, fc: Any = None) -> Any:
        if fc is None:
            fc = _fast_code(proto)
        if fc.shape:
            return self._exec_tern(fc, frame, proto)
        code_ops = fc.ops
        code_args = fc.args
        code_lines = fc.lines
        code_cols = fc.cols
        code_syncs = fc.syncs
        consts = fc.consts
        names = fc.names
        ncode = fc.ncode
        frame_locals = frame.locals
        frame_get = frame.get
        iters = None
        iter_idx = None
        cur_line = self.cur_line
        cur_col = self.cur_col
        pc = 0
        # Fast local slots (call frames). The globals/REPL frame runs in dict
        # mode: its slot map never matches, so name_slot is negated and every
        # access falls back to the dict/chain path.
        if frame.slot_of is fc.slot_of and frame.slots is not None:
            slots = frame.slots
            ns = fc.name_slot
        else:
            slots = None
            ns = fc.name_slot_neg
        name_cache = fc.name_cache
        mutable = proto._dyn
        # Per-activation child-frame free list (LIFO). The inlined call paths
        # below recycle frames of closure-free callees; activation-local, so
        # no sharing across threads or recursion levels.
        free: List[Any] = []
        # Bind interpreters' helpers only when a matching op exists (u_* from
        # the fused op set) — skips 4-6 bound-method creations per call.
        if fc.u_binop:
            binop = self.binop
        if fc.u_unop:
            unop = self.unop
        if fc.u_index:
            index_get = self.index_get
            index_set = self.index_set
        if fc.u_field:
            field_get = self.field_get
        if fc.u_call:
            call = self.call
            exec_proto = self.exec_proto
        stack: Any = [] if fc.needs_stack else None
        (LOAD_CONST, LOAD_NAME, STORE_NAME, LOAD_INDEX, STORE_INDEX,
         LOAD_FIELD, BINOP, UNOP, CALL, MAKE_LIST, MAKE_MAP, MAKE_REC,
         MAKE_LAMBDA, BUILD_FN, JUMP, JUMP_IF_FALSE, JUMP_IF_TRUE, RETURN,
         POP, DUP, ITER_NEW, ITER_NEXT, ITER_POP) = _OPS
        (SP_NAME_CONST_BINOP_, SP_BINOP_RETURN_, SP_NAME_CONST_BINOP_JIF_,
         SP_CALL1_NAME_CONST_BINOP_, SP_NAME_NAME_BINOP_STORE_,
         SP_NAME_CONST_BINOP_STORE_, SP_LOAD_NAME_JUMP_,
         SP_LOAD_NAME_RETURN_, SP_CALL1_RETURN_, SP_CALL1_BINOP_RETURN_,
         SP_CALL1_CALL1_BINOP_RETURN_) = _SPS
        (BOP_ADD_, BOP_SUB_, BOP_MUL_, BOP_DIV_, BOP_MOD_, BOP_EQ_,
         BOP_NE_, BOP_LT_, BOP_GT_, BOP_LE_, BOP_GE_) = _BOPS
        apply_binop = _apply_binop

        while pc < ncode:
            o = code_ops[pc]
            arg = code_args[pc]
            # Keep error positions accurate; skip sync on pure stack loads.
            if code_syncs[pc]:
                ln = code_lines[pc]
                # ln==0 means "no source line" (the trailing RETURN carries 0):
                # syncing it would clobber cur_line with 0, mis-locate a later
                # same-line raise and — under ft debug — fake a 0→L event at
                # the next function entry.
                if ln and ln != cur_line:
                    cur_line = ln
                    self.cur_line = ln
                    if self._dbg is not None:
                        # line-granular stop (breakpoints / step); only fires
                        # on an actual line change, so normal runs never pay it
                        self._dbg.on_line(self, frame, ln, proto)
                cn = code_cols[pc]
                if cn != cur_col:
                    cur_col = cn
                    self.cur_col = cn
            pc += 1
            if o >= 64:
                # ---- superops (peephole) — order by expected heat ----
                if o == SP_NAME_CONST_BINOP_JIF_:
                    nidx, cidx, s, tgt = arg
                    si = ns[nidx]
                    if si >= 0:
                        v = slots[si]
                        if v is _MISSING:
                            v = frame_get(names[nidx])
                    else:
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
                            if not apply_binop(binop, s, v, b):
                                pc = tgt
                    else:
                        if not apply_binop(binop, s, v, b):
                            pc = tgt
                elif o == SP_CALL1_CALL1_BINOP_RETURN_:
                    f1, a1, c1, s1, f2, a2, c2, s2, s3 = arg
                    # ---- left call: f1(a1 OP1 c1) ----
                    si = ns[f1]
                    if si >= 0:
                        fn = slots[si]
                        if fn is _MISSING:
                            fn = frame_get(names[f1])
                    else:
                        fn = name_cache[f1]
                        if fn is _MISSING:
                            nm = names[f1]
                            fn = frame_locals.get(nm, _MISSING)
                            if fn is _MISSING:
                                fn = frame_get(nm)
                            if nm not in mutable and (
                                    fn.__class__ is Function or isinstance(fn, BuiltinFn)):
                                name_cache[f1] = fn
                                _PINNED.add(fc)
                    if a1 >= 0:
                        si = ns[a1]
                        if si >= 0:
                            av = slots[si]
                            if av is _MISSING:
                                av = frame_get(names[a1])
                        else:
                            nm = names[a1]
                            av = frame_locals.get(nm, _MISSING)
                            if av is _MISSING:
                                av = frame_get(nm)
                        if c1 >= 0:
                            b = consts[c1]
                            if type(av) is int and type(b) is int and s1 == BOP_SUB_:
                                av = av - b
                            elif type(av) is int and type(b) is int and s1 == BOP_ADD_:
                                av = av + b
                            elif type(av) is int and type(b) is int and s1 == BOP_MUL_:
                                av = av * b
                            elif type(av) is int and type(b) is int and s1 == BOP_LT_:
                                av = av < b
                            else:
                                av = apply_binop(binop, s1, av, b)
                    else:
                        av = consts[c1]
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
                        ffc = fn._fc
                        if ffc is None:
                            fproto = fn._proto
                            if fproto is None:
                                fproto = fn._proto = self.mod.protos[fn.proto_idx]
                            ffc = fn._fc = _fast_code(fproto)
                        else:
                            fproto = fn._proto
                        if 1 != ffc.nparams:
                            raise FTError(f"{fn.name} expects {ffc.nparams} args, got 1")
                        if free and not ffc.makes_closure:
                            nframe = free.pop()
                            nframe.parent = fn.closure or self.globals
                        else:
                            nframe = Frame(parent=fn.closure or self.globals)
                        sl = [_MISSING] * ffc.nslots
                        if ffc.nslots:
                            nframe.slot_of = ffc.slot_of
                            nframe.slots = sl
                            sl[ffc.param_slots[0]] = av
                        else:
                            nframe.locals[fproto.params[0]] = av
                        try:
                            left = exec_proto(fproto, nframe, ffc)
                        except RecursionError:
                            raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col) from None
                        finally:
                            tls.d = d - 1
                            if not ffc.makes_closure:
                                free.append(nframe)
                    else:
                        left = call(fn, [av])
                    # ---- right call: f2(a2 OP2 c2) ----
                    si = ns[f2]
                    if si >= 0:
                        fn = slots[si]
                        if fn is _MISSING:
                            fn = frame_get(names[f2])
                    else:
                        fn = name_cache[f2]
                        if fn is _MISSING:
                            nm = names[f2]
                            fn = frame_locals.get(nm, _MISSING)
                            if fn is _MISSING:
                                fn = frame_get(nm)
                            if nm not in mutable and (
                                    fn.__class__ is Function or isinstance(fn, BuiltinFn)):
                                name_cache[f2] = fn
                                _PINNED.add(fc)
                    if a2 >= 0:
                        si = ns[a2]
                        if si >= 0:
                            av = slots[si]
                            if av is _MISSING:
                                av = frame_get(names[a2])
                        else:
                            nm = names[a2]
                            av = frame_locals.get(nm, _MISSING)
                            if av is _MISSING:
                                av = frame_get(nm)
                        if c2 >= 0:
                            b = consts[c2]
                            if type(av) is int and type(b) is int and s2 == BOP_SUB_:
                                av = av - b
                            elif type(av) is int and type(b) is int and s2 == BOP_ADD_:
                                av = av + b
                            elif type(av) is int and type(b) is int and s2 == BOP_MUL_:
                                av = av * b
                            elif type(av) is int and type(b) is int and s2 == BOP_LT_:
                                av = av < b
                            else:
                                av = apply_binop(binop, s2, av, b)
                    else:
                        av = consts[c2]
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
                        ffc = fn._fc
                        if ffc is None:
                            fproto = fn._proto
                            if fproto is None:
                                fproto = fn._proto = self.mod.protos[fn.proto_idx]
                            ffc = fn._fc = _fast_code(fproto)
                        else:
                            fproto = fn._proto
                        if 1 != ffc.nparams:
                            raise FTError(f"{fn.name} expects {ffc.nparams} args, got 1")
                        if free and not ffc.makes_closure:
                            nframe = free.pop()
                            nframe.parent = fn.closure or self.globals
                        else:
                            nframe = Frame(parent=fn.closure or self.globals)
                        sl = [_MISSING] * ffc.nslots
                        if ffc.nslots:
                            nframe.slot_of = ffc.slot_of
                            nframe.slots = sl
                            sl[ffc.param_slots[0]] = av
                        else:
                            nframe.locals[fproto.params[0]] = av
                        try:
                            right = exec_proto(fproto, nframe, ffc)
                        except RecursionError:
                            raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col) from None
                        finally:
                            tls.d = d - 1
                            if not ffc.makes_closure:
                                free.append(nframe)
                    else:
                        right = call(fn, [av])
                    # ---- combine ----
                    if type(left) is int and type(right) is int:
                        if s3 == BOP_ADD_:
                            return left + right
                        if s3 == BOP_SUB_:
                            return left - right
                        if s3 == BOP_MUL_:
                            return left * right
                        if s3 == BOP_DIV_:
                            if right == 0:
                                raise FTError("div0")
                            return left // right
                        if s3 == BOP_MOD_:
                            if right == 0:
                                raise FTError("mod0")
                            return left % right
                    return apply_binop(binop, s3, left, right)
                elif o == SP_NAME_NAME_BINOP_STORE_:
                    n1, n2, s, dst = arg
                    si = ns[n1]
                    if si >= 0:
                        a = slots[si]
                        if a is _MISSING:
                            a = frame_get(names[n1])
                    else:
                        nm = names[n1]
                        a = frame_locals.get(nm, _MISSING)
                        if a is _MISSING:
                            a = frame_get(nm)
                    si = ns[n2]
                    if si >= 0:
                        b = slots[si]
                        if b is _MISSING:
                            b = frame_get(names[n2])
                    else:
                        nm = names[n2]
                        b = frame_locals.get(nm, _MISSING)
                        if b is _MISSING:
                            b = frame_get(nm)
                    ds = ns[dst]
                    if type(a) is int and type(b) is int and s == BOP_ADD_:
                        v = a + b
                    else:
                        v = apply_binop(binop, s, a, b)
                    if ds >= 0:
                        slots[ds] = v
                    else:
                        frame_locals[names[dst]] = v
                elif o == SP_NAME_CONST_BINOP_STORE_:
                    n1, cidx, s, dst = arg
                    si = ns[n1]
                    if si >= 0:
                        a = slots[si]
                        if a is _MISSING:
                            a = frame_get(names[n1])
                    else:
                        nm = names[n1]
                        a = frame_locals.get(nm, _MISSING)
                        if a is _MISSING:
                            a = frame_get(nm)
                    b = consts[cidx]
                    ds = ns[dst]
                    if type(a) is int and type(b) is int and s == BOP_ADD_:
                        v = a + b
                    elif type(a) is int and type(b) is int and s == BOP_SUB_:
                        v = a - b
                    else:
                        v = apply_binop(binop, s, a, b)
                    if ds >= 0:
                        slots[ds] = v
                    else:
                        frame_locals[names[dst]] = v
                elif o == SP_LOAD_NAME_RETURN_:
                    nidx = arg
                    si = ns[nidx]
                    if si >= 0:
                        v = slots[si]
                        if v is not _MISSING:
                            return v
                    nm = names[nidx]
                    v = frame_locals.get(nm, _MISSING)
                    if v is _MISSING:
                        return frame_get(nm)
                    return v
                elif o == SP_CALL1_NAME_CONST_BINOP_:
                    fn_idx, arg_idx, cidx, s, a_ln, a_cn = arg
                    si = ns[fn_idx]
                    if si >= 0:
                        fn = slots[si]
                        if fn is _MISSING:
                            fn = frame_get(names[fn_idx])
                    else:
                        fn = name_cache[fn_idx]
                        if fn is _MISSING:
                            nm = names[fn_idx]
                            fn = frame_locals.get(nm, _MISSING)
                            if fn is _MISSING:
                                fn = frame_get(nm)
                            # Only pin bindings that cannot change per call:
                            # locals/params of any proto are dynamic.
                            if nm not in mutable and (
                                    fn.__class__ is Function or isinstance(fn, BuiltinFn)):
                                name_cache[fn_idx] = fn
                                _PINNED.add(fc)
                    if arg_idx >= 0:
                        si = ns[arg_idx]
                        if si >= 0:
                            av = slots[si]
                            if av is _MISSING:
                                try:
                                    av = frame_get(names[arg_idx])
                                except FTError as e:
                                    raise e.locate(a_ln, a_cn)
                        else:
                            nm = names[arg_idx]
                            av = frame_locals.get(nm, _MISSING)
                            if av is _MISSING:
                                try:
                                    av = frame_get(nm)
                                except FTError as e:
                                    raise e.locate(a_ln, a_cn)
                        if cidx >= 0:
                            b = consts[cidx]
                            if type(av) is int and type(b) is int and s == BOP_SUB_:
                                av = av - b
                            elif type(av) is int and type(b) is int and s == BOP_ADD_:
                                av = av + b
                            elif type(av) is int and type(b) is int and s == BOP_MUL_:
                                av = av * b
                            elif type(av) is int and type(b) is int and s == BOP_LT_:
                                av = av < b
                            else:
                                av = apply_binop(binop, s, av, b)
                    else:
                        av = consts[cidx]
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
                        ffc = fn._fc
                        if ffc is None:
                            fproto = fn._proto
                            if fproto is None:
                                fproto = fn._proto = self.mod.protos[fn.proto_idx]
                            ffc = fn._fc = _fast_code(fproto)
                        else:
                            fproto = fn._proto
                        if 1 != ffc.nparams:
                            raise FTError(f"{fn.name} expects {ffc.nparams} args, got 1")
                        if free and not ffc.makes_closure:
                            nframe = free.pop()
                            nframe.parent = fn.closure or self.globals
                        else:
                            nframe = Frame(parent=fn.closure or self.globals)
                        sl = [_MISSING] * ffc.nslots
                        if ffc.nslots:
                            nframe.slot_of = ffc.slot_of
                            nframe.slots = sl
                            sl[ffc.param_slots[0]] = av
                        else:
                            nframe.locals[fproto.params[0]] = av
                        try:
                            stack.append(exec_proto(fproto, nframe, ffc))
                        except RecursionError:
                            raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col) from None
                        finally:
                            tls.d = d - 1
                            if not ffc.makes_closure:
                                free.append(nframe)
                    else:
                        stack.append(call(fn, [av]))
                elif o == SP_CALL1_BINOP_RETURN_:
                    fn_idx, arg_idx, cidx, s, s2, a_ln, a_cn = arg
                    si = ns[fn_idx]
                    if si >= 0:
                        fn = slots[si]
                        if fn is _MISSING:
                            fn = frame_get(names[fn_idx])
                    else:
                        fn = name_cache[fn_idx]
                        if fn is _MISSING:
                            nm = names[fn_idx]
                            fn = frame_locals.get(nm, _MISSING)
                            if fn is _MISSING:
                                fn = frame_get(nm)
                            if nm not in mutable and (
                                    fn.__class__ is Function or isinstance(fn, BuiltinFn)):
                                name_cache[fn_idx] = fn
                                _PINNED.add(fc)
                    if arg_idx >= 0:
                        si = ns[arg_idx]
                        if si >= 0:
                            av = slots[si]
                            if av is _MISSING:
                                try:
                                    av = frame_get(names[arg_idx])
                                except FTError as e:
                                    raise e.locate(a_ln, a_cn)
                        else:
                            nm = names[arg_idx]
                            av = frame_locals.get(nm, _MISSING)
                            if av is _MISSING:
                                try:
                                    av = frame_get(nm)
                                except FTError as e:
                                    raise e.locate(a_ln, a_cn)
                        if cidx >= 0:
                            b = consts[cidx]
                            if type(av) is int and type(b) is int and s == BOP_SUB_:
                                av = av - b
                            elif type(av) is int and type(b) is int and s == BOP_ADD_:
                                av = av + b
                            elif type(av) is int and type(b) is int and s == BOP_MUL_:
                                av = av * b
                            elif type(av) is int and type(b) is int and s == BOP_LT_:
                                av = av < b
                            else:
                                av = apply_binop(binop, s, av, b)
                    else:
                        av = consts[cidx]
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
                        ffc = fn._fc
                        if ffc is None:
                            fproto = fn._proto
                            if fproto is None:
                                fproto = fn._proto = self.mod.protos[fn.proto_idx]
                            ffc = fn._fc = _fast_code(fproto)
                        else:
                            fproto = fn._proto
                        if 1 != ffc.nparams:
                            raise FTError(f"{fn.name} expects {ffc.nparams} args, got 1")
                        if free and not ffc.makes_closure:
                            nframe = free.pop()
                            nframe.parent = fn.closure or self.globals
                        else:
                            nframe = Frame(parent=fn.closure or self.globals)
                        sl = [_MISSING] * ffc.nslots
                        if ffc.nslots:
                            nframe.slot_of = ffc.slot_of
                            nframe.slots = sl
                            sl[ffc.param_slots[0]] = av
                        else:
                            nframe.locals[fproto.params[0]] = av
                        try:
                            right = exec_proto(fproto, nframe, ffc)
                        except RecursionError:
                            raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col) from None
                        finally:
                            tls.d = d - 1
                            if not ffc.makes_closure:
                                free.append(nframe)
                    else:
                        right = call(fn, [av])
                    left = stack.pop()
                    if type(left) is int and type(right) is int:
                        if s2 == BOP_ADD_:
                            return left + right
                        if s2 == BOP_SUB_:
                            return left - right
                        if s2 == BOP_MUL_:
                            return left * right
                        if s2 == BOP_DIV_:
                            if right == 0:
                                raise FTError("div0")
                            return left // right
                        if s2 == BOP_MOD_:
                            if right == 0:
                                raise FTError("mod0")
                            return left % right
                    return apply_binop(binop, s2, left, right)
                elif o == SP_CALL1_RETURN_:
                    fn_idx, arg_idx, cidx, s, a_ln, a_cn = arg
                    si = ns[fn_idx]
                    if si >= 0:
                        fn = slots[si]
                        if fn is _MISSING:
                            fn = frame_get(names[fn_idx])
                    else:
                        fn = name_cache[fn_idx]
                        if fn is _MISSING:
                            nm = names[fn_idx]
                            fn = frame_locals.get(nm, _MISSING)
                            if fn is _MISSING:
                                fn = frame_get(nm)
                            if nm not in mutable and (
                                    fn.__class__ is Function or isinstance(fn, BuiltinFn)):
                                name_cache[fn_idx] = fn
                                _PINNED.add(fc)
                    if arg_idx >= 0:
                        si = ns[arg_idx]
                        if si >= 0:
                            av = slots[si]
                            if av is _MISSING:
                                try:
                                    av = frame_get(names[arg_idx])
                                except FTError as e:
                                    raise e.locate(a_ln, a_cn)
                        else:
                            nm = names[arg_idx]
                            av = frame_locals.get(nm, _MISSING)
                            if av is _MISSING:
                                try:
                                    av = frame_get(nm)
                                except FTError as e:
                                    raise e.locate(a_ln, a_cn)
                        if cidx >= 0:
                            b = consts[cidx]
                            if type(av) is int and type(b) is int and s == BOP_SUB_:
                                av = av - b
                            elif type(av) is int and type(b) is int and s == BOP_ADD_:
                                av = av + b
                            elif type(av) is int and type(b) is int and s == BOP_MUL_:
                                av = av * b
                            elif type(av) is int and type(b) is int and s == BOP_LT_:
                                av = av < b
                            else:
                                av = apply_binop(binop, s, av, b)
                    else:
                        av = consts[cidx]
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
                        ffc = fn._fc
                        if ffc is None:
                            fproto = fn._proto
                            if fproto is None:
                                fproto = fn._proto = self.mod.protos[fn.proto_idx]
                            ffc = fn._fc = _fast_code(fproto)
                        else:
                            fproto = fn._proto
                        if 1 != ffc.nparams:
                            raise FTError(f"{fn.name} expects {ffc.nparams} args, got 1")
                        if free and not ffc.makes_closure:
                            nframe = free.pop()
                            nframe.parent = fn.closure or self.globals
                        else:
                            nframe = Frame(parent=fn.closure or self.globals)
                        sl = [_MISSING] * ffc.nslots
                        if ffc.nslots:
                            nframe.slot_of = ffc.slot_of
                            nframe.slots = sl
                            sl[ffc.param_slots[0]] = av
                        else:
                            nframe.locals[fproto.params[0]] = av
                        try:
                            return exec_proto(fproto, nframe, ffc)
                        except RecursionError:
                            raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col) from None
                        finally:
                            tls.d = d - 1
                            if not ffc.makes_closure:
                                free.append(nframe)
                    else:
                        return call(fn, [av])
                elif o == SP_LOAD_NAME_JUMP_:
                    nidx, tgt = arg
                    si = ns[nidx]
                    if si >= 0:
                        v = slots[si]
                        if v is _MISSING:
                            v = frame_get(names[nidx])
                    else:
                        nm = names[nidx]
                        v = frame_locals.get(nm, _MISSING)
                        if v is _MISSING:
                            v = frame_get(nm)
                    stack.append(v)
                    pc = tgt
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
                    return apply_binop(binop, s, a, b)
                elif o == SP_NAME_CONST_BINOP_:
                    nidx, cidx, s = arg
                    si = ns[nidx]
                    if si >= 0:
                        v = slots[si]
                        if v is _MISSING:
                            v = frame_get(names[nidx])
                    else:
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
                            stack.append(apply_binop(binop, s, v, b))
                    else:
                        stack.append(apply_binop(binop, s, v, b))
            elif o == LOAD_NAME:
                si = ns[arg]
                if si >= 0:
                    v = slots[si]
                    if v is not _MISSING:
                        stack.append(v)
                        continue
                nm = names[arg]
                v = frame_locals.get(nm, _MISSING)
                if v is _MISSING:
                    try:
                        v = frame_get(nm)
                    except FTError as e:
                        raise e.locate(cur_line or (code_lines[pc - 1] if pc - 1 < ncode else 0),
                                       cur_col or (code_cols[pc - 1] if pc - 1 < ncode else 0))
                stack.append(v)
            elif o == LOAD_CONST:
                stack.append(consts[arg])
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
                    ffc = fn._fc
                    if ffc is None:
                        fproto = fn._proto
                        if fproto is None:
                            fproto = fn._proto = self.mod.protos[fn.proto_idx]
                        ffc = fn._fc = _fast_code(fproto)
                    else:
                        fproto = fn._proto
                    if len(args) != ffc.nparams:
                        raise FTError(f"{fn.name} expects {ffc.nparams} args, got {len(args)}")
                    if free and not ffc.makes_closure:
                        nframe = free.pop()
                        nframe.parent = fn.closure or self.globals
                    else:
                        nframe = Frame(parent=fn.closure or self.globals)
                    ffc = self._bind_args(nframe, fproto, args)
                    try:
                        stack.append(exec_proto(fproto, nframe, ffc))
                    except RecursionError:
                        raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col) from None
                    finally:
                        tls.d = d - 1
                        if not ffc.makes_closure:
                            free.append(nframe)
                else:
                    stack.append(call(fn, args))
            elif o == BINOP:
                b = stack.pop()
                a = stack.pop()
                stack.append(apply_binop(binop, arg, a, b))
            elif o == RETURN:
                return stack.pop() if stack else None
            elif o == STORE_NAME:
                si = ns[arg]
                v = stack.pop()
                if si >= 0:
                    slots[si] = v
                else:
                    frame_locals[names[arg]] = v
            elif o == JUMP:
                pc = arg
            elif o == JUMP_IF_FALSE:
                if not stack.pop():
                    pc = arg
            elif o == JUMP_IF_TRUE:
                if stack.pop():
                    pc = arg
            elif o == LOAD_INDEX:
                ix = stack.pop()
                obj = stack.pop()
                stack.append(index_get(obj, ix))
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
                si = ns[name_idx]
                if si >= 0:
                    obj = slots[si]
                    if obj is _MISSING:
                        obj = frame_get(names[name_idx])
                else:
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
                lp = (proto._mp or self.mod.protos)[arg]
                stack.append(Function(proto_idx=arg, name="<lambda>", params=lp.params, closure=frame, _proto=lp))
            elif o == BUILD_FN:
                fp = (proto._mp or self.mod.protos)[arg]
                stack.append(Function(proto_idx=arg, name=fp.name, params=fp.params, closure=frame, _proto=fp))
            elif o == ITER_NEW:
                it = stack.pop()
                # maps yield [k,v] lists (parity with JS and C v_iter_list)
                if isinstance(it, dict):
                    seq = [[k, v] for k, v in it.items()]
                else:
                    try:
                        seq = list(it)
                    except TypeError:
                        # zero-traceback principle: raw Python TypeError
                        # must surface as FTError like every other runtime error
                        raise FTError(
                            f"'{type(it).__name__}' object is not iterable"
                        ) from None
                if iters is None:
                    iters = []
                    iter_idx = []
                iters.append(seq)
                iter_idx.append(0)
            elif o == ITER_NEXT:
                ii = len(iter_idx) - 1
                if iter_idx[ii] >= len(iters[ii]):
                    iters.pop()
                    iter_idx.pop()
                    pc = arg  # done
                else:
                    stack.append(iters[ii][iter_idx[ii]])
                    iter_idx[ii] += 1
            elif o == ITER_POP:
                # break out of for-each: drop the innermost iterator
                iters.pop()
                iter_idx.pop()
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
