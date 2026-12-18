"""Mint tree-walking interpreter."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from . import ast as A


class RuntimeError_(Exception):
    pass


class BreakReturn(Exception):
    def __init__(self, value: Any):
        self.value = value


@dataclass
class FnValue:
    name: str
    params: list
    ret: str
    effects: list
    body: list
    env: "Env"


@dataclass
class LambdaValue:
    params: list
    ret: str
    effects: list
    body: list
    env: "Env"


@dataclass
class RecordValue:
    name: str
    fields: dict


class Env:
    def __init__(self, parent: Optional["Env"] = None):
        self.vars: dict[str, Any] = {}
        self.parent = parent

    def get(self, name: str) -> Any:
        if name in self.vars:
            return self.vars[name]
        if self.parent is not None:
            return self.parent.get(name)
        raise RuntimeError_(f"undefined name {name!r}")

    def set(self, name: str, value: Any) -> None:
        if name in self.vars:
            self.vars[name] = value
            return
        if self.parent is not None:
            self.parent.set(name, value)
            return
        raise RuntimeError_(f"undefined name {name!r}")

    def define(self, name: str, value: Any) -> None:
        self.vars[name] = value


def _truthy(v: Any) -> bool:
    return bool(v)


def _num(v: Any) -> Any:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise RuntimeError_(f"expected number, got {type(v).__name__}")
    return v


class Interpreter:
    def __init__(self):
        self.globals = Env()
        self.records: dict[str, list[tuple[str, str]]] = {}
        self.module_name: str = ""
        self.exports: list[str] = []
        self._install_builtins()

    def _install_builtins(self) -> None:
        g = self.globals
        g.define("print", self._builtin_print)
        g.define("len", lambda x: len(x))
        g.define("push", self._builtin_push)
        g.define("get", lambda d, k, default=None: d.get(k, default) if isinstance(d, dict) else default)
        g.define("set", self._builtin_set)
        g.define("str", lambda x: self._to_str(x))
        g.define("int", self._builtin_int)
        g.define("float", lambda x: float(x))
        g.define("bool", lambda x: bool(x))
        g.define("range", lambda n: list(range(int(n))))
        g.define("slice", lambda xs, a, b=None: xs[a:b] if b is not None else xs[a:])
        g.define("concat", self._builtin_concat)
        g.define("keys", lambda d: list(d.keys()))
        g.define("vals", lambda d: list(d.values()))
        g.define("has", lambda d, k: k in d)
        g.define("del", self._builtin_del)
        g.define("type", self._builtin_type)
        g.define("split", lambda s, sep: s.split(sep) if sep else list(s))
        g.define("join", lambda xs, sep="": sep.join(self._to_str(x) for x in xs))
        g.define("sum", lambda xs: sum(xs))
        g.define("min", lambda *a: min(a[0]) if len(a) == 1 and isinstance(a[0], list) else min(a))
        g.define("max", lambda *a: max(a[0]) if len(a) == 1 and isinstance(a[0], list) else max(a))
        g.define("abs", lambda x: abs(x))
        g.define("ord", lambda s: ord(s))
        g.define("chr", lambda n: chr(n))
        g.define("rev", lambda xs: list(reversed(xs)))
        g.define("contains", lambda xs, x: x in xs)
        g.define("find", lambda xs, x: xs.index(x) if x in xs else -1)

    @staticmethod
    def _to_str(x: Any) -> str:
        if x is None:
            return "u"
        if isinstance(x, bool):
            return "true" if x else "false"
        if isinstance(x, list):
            return "[" + ",".join(Interpreter._to_str(i) for i in x) + "]"
        if isinstance(x, dict):
            return "{" + ",".join(f"{Interpreter._to_str(k)}:{Interpreter._to_str(v)}" for k, v in x.items()) + "}"
        if isinstance(x, RecordValue):
            inner = ",".join(f"{k}:{Interpreter._to_str(v)}" for k, v in x.fields.items())
            return f"{x.name}{{{inner}}}"
        return str(x)

    @staticmethod
    def _builtin_print(x: Any = None) -> Any:
        print(Interpreter._to_str(x))
        return None

    @staticmethod
    def _builtin_push(xs: list, x: Any) -> Any:
        xs.append(x)
        return xs

    @staticmethod
    def _builtin_set(d: dict, k: Any, v: Any) -> Any:
        d[k] = v
        return d

    @staticmethod
    def _builtin_del(d: dict, k: Any) -> Any:
        d.pop(k, None)
        return d

    @staticmethod
    def _builtin_int(x: Any) -> int:
        if isinstance(x, bool):
            return int(x)
        if isinstance(x, (int, float)):
            return int(x)
        if isinstance(x, str):
            return int(x)
        raise RuntimeError_(f"cannot convert {type(x).__name__} to int")

    @staticmethod
    def _builtin_concat(a: Any, b: Any) -> Any:
        if isinstance(a, str) or isinstance(b, str):
            return Interpreter._to_str(a) + Interpreter._to_str(b)
        return list(a) + list(b)

    @staticmethod
    def _builtin_type(x: Any) -> str:
        if isinstance(x, bool):
            return "b"
        if isinstance(x, int):
            return "i"
        if isinstance(x, float):
            return "f"
        if isinstance(x, str):
            return "s"
        if isinstance(x, list):
            return "v"
        if isinstance(x, dict):
            return "d"
        if isinstance(x, RecordValue):
            return x.name
        if isinstance(x, (FnValue, LambdaValue)):
            return "fn"
        return "u"

    def run(self, prog: A.Program) -> Any:
        self.module_name = prog.module or ""
        self.exports = list(prog.exports)
        # declare records first
        for d in prog.decls:
            if isinstance(d, A.RecDef):
                self.records[d.name] = d.fields
        # declare functions
        for d in prog.decls:
            if isinstance(d, A.FnDef):
                self.globals.define(d.name, FnValue(
                    name=d.name, params=d.params, ret=d.ret, effects=d.effects,
                    body=d.body, env=self.globals,
                ))
        # top-level: call `main` if present, else run none
        main = self.globals.vars.get("main")
        if isinstance(main, (FnValue, LambdaValue)):
            return self.call_function(main, [])
        return None

    def call_function(self, fn: Any, args: list) -> Any:
        if callable(fn) and not isinstance(fn, (FnValue, LambdaValue)):
            return fn(*args)
        if isinstance(fn, RecordValue):
            raise RuntimeError_("record is not callable")
        params = fn.params
        if len(args) != len(params):
            name = getattr(fn, "name", "fn")
            raise RuntimeError_(f"{name} expects {len(params)} args, got {len(args)}")
        env = Env(fn.env)
        for (pname, _), val in zip(params, args):
            env.define(pname, val)
        try:
            return self.exec_block(fn.body, env)
        except BreakReturn as br:
            return br.value

    def exec_block(self, body: list, env: Env) -> Any:
        last = None
        for stmt in body:
            last = self.exec_stmt(stmt, env)
        return last

    def exec_stmt(self, node, env: Env) -> Any:
        if isinstance(node, A.Let):
            val = self.eval(node.value, env)
            env.define(node.name, val)
            return val
        if isinstance(node, A.Assign):
            val = self.eval(node.value, env)
            if node.index is not None:
                obj = env.get(node.name)
                idx = self.eval(node.index, env)
                try:
                    obj[idx] = val
                except (KeyError, IndexError, TypeError) as e:
                    raise RuntimeError_(f"assign index error: {e}") from e
                return val
            # define in nearest scope that has it, else current scope
            try:
                env.set(node.name, val)
            except RuntimeError_:
                env.define(node.name, val)
            return val
        if isinstance(node, A.While):
            while _truthy(self.eval(node.cond, env)):
                self.exec_block(node.body, env)
            return None
        if isinstance(node, A.For):
            it = self.eval(node.iterable, env)
            if not isinstance(it, (list, dict, str)):
                raise RuntimeError_("for-in expects list/dict/str")
            seq = list(it) if not isinstance(it, dict) else list(it.items())
            for item in seq:
                env.define(node.name, item)
                self.exec_block(node.body, env)
            return None
        if isinstance(node, A.If):
            return self.eval(node, env)
        if isinstance(node, A.Block):
            return self.exec_block(node.stmts, env)
        if isinstance(node, A.FnDef):
            fn = FnValue(name=node.name, params=node.params, ret=node.ret,
                         effects=node.effects, body=node.body, env=env)
            env.define(node.name, fn)
            return fn
        return self.eval(node, env)

    def eval(self, node, env: Env) -> Any:
        if isinstance(node, A.Lit):
            return node.value
        if isinstance(node, A.Name):
            return env.get(node.id)
        if isinstance(node, A.BinOp):
            return self.eval_binop(node, env)
        if isinstance(node, A.UnOp):
            v = self.eval(node.expr, env)
            if node.op == "-":
                return -_num(v)
            if node.op == "!":
                return not _truthy(v)
            raise RuntimeError_(f"bad unary {node.op}")
        if isinstance(node, A.Call):
            fn = self.eval(node.fn, env)
            args = [self.eval(a, env) for a in node.args]
            return self.call_function(fn, args)
        if isinstance(node, A.Index):
            obj = self.eval(node.obj, env)
            idx = self.eval(node.index, env)
            try:
                return obj[idx]
            except (KeyError, IndexError, TypeError) as e:
                raise RuntimeError_(f"index error: {e}") from e
        if isinstance(node, A.Field):
            obj = self.eval(node.obj, env)
            if isinstance(obj, RecordValue):
                if node.name not in obj.fields:
                    raise RuntimeError_(f"no field {node.name!r}")
                return obj.fields[node.name]
            if isinstance(obj, dict):
                return obj.get(node.name)
            raise RuntimeError_("field access on non-record")
        if isinstance(node, A.ListLit):
            return [self.eval(x, env) for x in node.items]
        if isinstance(node, A.MapLit):
            out = {}
            for k, v in node.pairs:
                out[self.eval(k, env)] = self.eval(v, env)
            return out
        if isinstance(node, A.If):
            if _truthy(self.eval(node.cond, env)):
                return self.exec_block(node.then.stmts if isinstance(node.then, A.Block) else [node.then], env)
            if node.orelse is not None:
                if isinstance(node.orelse, A.Block):
                    return self.exec_block(node.orelse.stmts, env)
                return self.eval(node.orelse, env)
            return None
        if isinstance(node, A.Case):
            scrut = self.eval(node.scrutinee, env)
            for pat, body in node.arms:
                matched, binds = self.match(pat, scrut)
                if matched:
                    local = Env(env)
                    for k, v in binds.items():
                        local.define(k, v)
                    return self.eval(body, local)
            raise RuntimeError_("no case matched")
        if isinstance(node, A.Lambda):
            return LambdaValue(params=node.params, ret=node.ret, effects=node.effects,
                               body=node.body, env=env)
        if isinstance(node, A.FnDef):
            return FnValue(name=node.name, params=node.params, ret=node.ret,
                           effects=node.effects, body=node.body, env=env)
        if isinstance(node, A.Block):
            return self.exec_block(node.stmts, env)
        if isinstance(node, A.While):
            return self.exec_stmt(node, env)
        if isinstance(node, A.For):
            return self.exec_stmt(node, env)
        if isinstance(node, A.Let):
            return self.exec_stmt(node, env)
        if isinstance(node, A.Assign):
            return self.exec_stmt(node, env)
        # Record construction: Name{...} is Field? We need constructor call form:
        # User writes Point{x:1,y:2} — that's MapLit with Name before it? Syntax is
        # postfix Name then { map }. Currently `{` after expr isn't handled.
        # Handled in eval_record constructor via Call to record name.
        if isinstance(node, A.RecordLit):
            fields = {k: self.eval(v, env) for k, v in node.fields}
            return self.construct_record(node.name, fields)
        raise RuntimeError_(f"cannot evaluate {type(node).__name__}")

    def eval_binop(self, node: A.BinOp, env: Env) -> Any:
        op = node.op
        # short-circuit
        if op == "&&":
            return _truthy(self.eval(node.left, env)) and _truthy(self.eval(node.right, env))
        if op == "||":
            return _truthy(self.eval(node.left, env)) or _truthy(self.eval(node.right, env))
        l = self.eval(node.left, env)
        r = self.eval(node.right, env)
        if op == "+":
            if isinstance(l, str) or isinstance(r, str):
                return self._to_str(l) + self._to_str(r)
            if isinstance(l, list) and isinstance(r, list):
                return l + r
            return _num(l) + _num(r)
        if op == "-":
            return _num(l) - _num(r)
        if op == "*":
            return _num(l) * _num(r)
        if op == "/":
            if _num(r) == 0:
                raise RuntimeError_("division by zero")
            # integer division if both int
            if isinstance(l, int) and isinstance(r, int) and not isinstance(l, bool) and not isinstance(r, bool):
                return l // r
            return _num(l) / _num(r)
        if op == "%":
            return _num(l) % _num(r)
        if op == "==":
            return l == r
        if op == "!=":
            return l != r
        if op == "<":
            return l < r
        if op == ">":
            return l > r
        if op == "<=":
            return l <= r
        if op == ">=":
            return l >= r
        raise RuntimeError_(f"bad operator {op}")

    def match(self, pat, value: Any):
        if isinstance(pat, A.Wildcard):
            return True, {}
        if isinstance(pat, A.BindPat):
            return True, {pat.id: value}
        if isinstance(pat, A.Lit):
            return pat.value == value, {}
        if isinstance(pat, A.Name):
            # treat as constructor or literal name true/false already handled
            # bare Name in pattern matches record name
            if isinstance(value, RecordValue) and value.name == pat.id:
                return True, {}
            # also allow matching built-in names
            return pat.id == value, {}
        return False, {}

    def construct_record(self, name: str, fields: dict) -> RecordValue:
        if name not in self.records:
            raise RuntimeError_(f"unknown record {name!r}")
        return RecordValue(name=name, fields=fields)


def run_source(src: str) -> Any:
    from .parser import parse
    interp = Interpreter()
    prog = parse(src)
    # record constructor sugar: Point{x:1} parsed as Name + MapLit via custom stmt/expr
    return interp.run(prog)
