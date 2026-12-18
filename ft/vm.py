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

# FT call-depth cap (readable error instead of a raw Python RecursionError).
MAX_CALL_DEPTH = 256


@dataclass
class Function:
    proto_idx: int
    name: str
    params: List[str]
    defaults: Dict[str, Any] = field(default_factory=dict)
    closure: Optional["Frame"] = None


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
        f: Optional[Frame] = self
        while f is not None:
            if name in f.locals:
                return f.locals[name]
            f = f.parent
        if name in BUILTINS:
            return BUILTINS[name]
        raise FTError(f"undefined name {name!r}")

    def set(self, name: str, val: Any) -> None:
        f: Optional[Frame] = self
        while f is not None:
            if name in f.locals:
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
        d = getattr(self._depth_tls, "d", 0) + 1
        self._depth_tls.d = d
        self.depth = d  # best-effort mirror (not used under concurrency)
        if d > MAX_CALL_DEPTH:
            self._depth_tls.d = d - 1
            raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col)
        try:
            return self._call_inner(fn, args)
        except RecursionError:
            raise FTError(f"recursion limit: {MAX_CALL_DEPTH}").locate(self.cur_line, self.cur_col) from None
        finally:
            self._depth_tls.d = d - 1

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
        code = proto.code
        pc = 0
        iters: List[Any] = []
        iter_vals: List[Any] = []
        iter_idx: List[int] = []

        def push(v: Any) -> None:
            stack.append(v)

        def pop() -> Any:
            return stack.pop()

        while pc < len(code):
            self.cur_line = proto.lines[pc] if pc < len(proto.lines) else 0
            self.cur_col = proto.cols[pc] if pc < len(proto.cols) else 0
            o, arg = code[pc]
            pc += 1
            if o == op.LOAD_CONST:
                push(proto.consts[arg])
            elif o == op.LOAD_NAME:
                push(frame.get(proto.names[arg]))
            elif o == op.STORE_NAME:
                v = pop()
                frame.define(proto.names[arg], v)
            elif o == op.LOAD_INDEX:
                ix = pop()
                obj = pop()
                push(self.index_get(obj, ix))
            elif o == op.STORE_INDEX:
                # stack: value, idx1..idxn   arg = (name_idx, n); x[i][j]=v walks to deepest
                name_idx, cnt = arg
                idxs = [pop() for _ in range(cnt)][::-1]
                val = pop()
                obj = frame.get(proto.names[name_idx])
                for ix in idxs[:-1]:
                    obj = self.index_get(obj, ix)
                self.index_set(obj, idxs[-1], val)
            elif o == op.LOAD_FIELD:
                obj = pop()
                push(self.field_get(obj, proto.names[arg]))
            elif o == op.BINOP:
                b = pop()
                a = pop()
                push(self.binop(arg, a, b))
            elif o == op.UNOP:
                a = pop()
                push(self.unop(arg, a))
            elif o == op.CALL:
                argc = arg
                args = [pop() for _ in range(argc)][::-1]
                fn = pop()
                push(self.call(fn, args))
            elif o == op.MAKE_LIST:
                n = arg
                items = [pop() for _ in range(n)][::-1]
                push(items)
            elif o == op.MAKE_MAP:
                n = arg
                d = {}
                pairs = []
                for _ in range(n):
                    v = pop()
                    k = pop()
                    pairs.append((k, v))
                for k, v in reversed(pairs):
                    d[k] = v
                push(d)
            elif o == op.MAKE_REC:
                name_idx, n, keys = arg
                vals = [pop() for _ in range(n)][::-1]
                fields = {k: v for k, v in zip(keys, vals)}
                push(Record(type_name=proto.names[name_idx], fields=fields))
            elif o == op.MAKE_LAMBDA:
                lp = self.mod.protos[arg]
                push(Function(proto_idx=arg, name="<lambda>", params=lp.params, closure=frame))
            elif o == op.BUILD_FN:
                fp = self.mod.protos[arg]
                push(Function(proto_idx=arg, name=fp.name, params=fp.params, closure=frame))
            elif o == op.JUMP:
                pc = arg
            elif o == op.JUMP_IF_FALSE:
                if not self.truthy(pop()):
                    pc = arg
            elif o == op.JUMP_IF_TRUE:
                if self.truthy(pop()):
                    pc = arg
            elif o == op.RETURN:
                return pop() if stack else None
            elif o == op.POP:
                pop()
            elif o == op.DUP:
                push(stack[-1])
            elif o == op.ITER_NEW:
                it = pop()
                # maps yield [k,v] lists (parity with JS and C v_iter_list)
                seq = [[k, v] for k, v in it.items()] if isinstance(it, dict) else list(it)
                iters.append(seq)
                iter_vals.append(seq)
                iter_idx.append(0)
            elif o == op.ITER_NEXT:
                ii = len(iter_idx) - 1
                if iter_idx[ii] >= len(iters[ii]):
                    iters.pop()
                    iter_vals.pop()
                    iter_idx.pop()
                    pc = arg  # done
                else:
                    push(iters[ii][iter_idx[ii]])
                    iter_idx[ii] += 1
            elif o == op.ITER_POP:
                # break out of for-each: drop the innermost iterator
                iters.pop()
                iter_vals.pop()
                iter_idx.pop()
            else:
                raise FTError(f"bad opcode {o}")
        return pop() if stack else None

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
