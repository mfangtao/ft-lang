"""Static checker for FT: unknown names, arity, shadowing, unused params."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from . import ast as A
from .builtins import BUILTINS, BUILTIN_ARITY
from .parser import parse


@dataclass
class Diag:
    severity: str
    line: int
    col: int
    code: str
    message: str


KNOWN_TYPES = {"n", "s", "b", "l", "m", "u", "f", "any", ""}

# ---- literal type inference (checker v2) ----------------------------------
# Static *literal* types inferred from expressions. Distinct from the single
# letter annotation names in KNOWN_TYPES. `None` means "unknown / not a
# literal we can type" — never flagged.
NUMERIC = {"int", "float"}
_BAD_ARITH = {"str", "list", "map"}  # clearly non-numeric for - * / %


def infer_type(n: A.Node) -> Optional[str]:
    """Best-effort static literal type of an expression, or None if unknown."""
    if isinstance(n, A.Num):
        return "int" if n.is_int else "float"
    if isinstance(n, A.Str):
        return "str"
    if isinstance(n, A.Bool):
        return "bool"
    if isinstance(n, A.Null):
        return "null"
    if isinstance(n, A.ListLit):
        return "list"
    if isinstance(n, A.MapLit):
        return "map"
    if isinstance(n, A.RecLit):
        return "Result" if n.name in ("Ok", "Err") else "record"
    if isinstance(n, A.Lambda):
        return "func"
    if isinstance(n, A.UnOp):
        t = infer_type(n.expr)
        if n.op == "-":
            return t if t in NUMERIC else None
        return "bool" if n.op == "!" else None
    if isinstance(n, A.BinOp):
        return _binop_result_type(n.op, infer_type(n.left), infer_type(n.right))
    if isinstance(n, A.IfExpr):
        a, b = infer_type(n.then), infer_type(n.other)
        return a if (a is not None and a == b) else None
    if isinstance(n, A.Call):
        if isinstance(n.fn, A.Name) and n.fn.id in ("Ok", "Err"):
            return "Result"
        return None
    return None  # Name / Index / Field / Block / ... → unknown


def _binop_result_type(op: str, lt: Optional[str], rt: Optional[str]) -> Optional[str]:
    if op in ("==", "!=", "<", ">", "<=", ">=", "&&", "||", "in"):
        return "bool"
    if op == "+":
        if lt == "str" or rt == "str":
            return "str"
        if lt == "list" and rt == "list":
            return "list"
        if lt in NUMERIC and rt in NUMERIC:
            return "float" if "float" in (lt, rt) else "int"
        return None
    if op in ("-", "*", "/"):
        if lt in NUMERIC and rt in NUMERIC:
            return "float" if ("float" in (lt, rt) or op == "/") else "int"
        return None
    if op == "%":
        if lt in NUMERIC and rt in NUMERIC:
            return "int"
        return None
    return None


def _binop_incompatible(op: str, lt: Optional[str], rt: Optional[str]) -> bool:
    """True when two *known* literal types are clearly incompatible under `op`.

    Only fires when BOTH sides have a known literal type — variables / calls
    (unknown) are never flagged, so this is a strict-but-narrow check. The VM
    still coerces at runtime (e.g. `1 + "a"` → `"1a"`); the checker rejects it
    statically as a likely bug (see DIAG_CODES.md E201).
    """
    if lt is None or rt is None:
        return False
    if op == "+":
        a_num, b_num = lt in NUMERIC, rt in NUMERIC
        a_str, b_str = lt == "str", rt == "str"
        # number + string (the `1 + "a"` family) — both directions
        return (a_num and b_str) or (a_str and b_num)
    if op in ("-", "*", "/", "%"):
        # str / list / map are clearly non-numeric for arithmetic
        return lt in _BAD_ARITH or rt in _BAD_ARITH
    return False


def _lit_matches_annotation(ann: str, lit: Optional[str], records: Set[str]) -> bool:
    """False only when a known literal type clearly contradicts annotation `ann`."""
    if lit is None:
        return True
    if ann == "" or ann == "any":
        return True
    base = ann.split("<")[0].strip()
    if base == "n":
        return lit in NUMERIC
    if base == "s":
        return lit == "str"
    if base == "b":
        return lit == "bool"
    if base == "l":
        return lit == "list"
    if base == "m":
        return lit == "map"
    if base == "f":
        return lit == "func"
    if base in records or base in ("Ok", "Err"):
        return lit in ("record", "Result")
    return True  # u / unknown annotation → never flag


def _used_names(n: A.Node, out: Set[str]) -> None:
    """Collect every referenced Name id inside a subtree."""
    if isinstance(n, A.Name):
        out.add(n.id)
    elif isinstance(n, A.BinOp):
        _used_names(n.left, out)
        _used_names(n.right, out)
    elif isinstance(n, A.UnOp):
        _used_names(n.expr, out)
    elif isinstance(n, A.Call):
        _used_names(n.fn, out)
        for a in n.args:
            _used_names(a, out)
    elif isinstance(n, A.Index):
        _used_names(n.obj, out)
        _used_names(n.index, out)
    elif isinstance(n, A.Field):
        _used_names(n.obj, out)
    elif isinstance(n, A.ListLit):
        for i in n.items:
            _used_names(i, out)
    elif isinstance(n, A.MapLit):
        for k, v in n.pairs:
            _used_names(k, out)
            _used_names(v, out)
    elif isinstance(n, A.RecLit):
        for _, v in n.pairs:
            _used_names(v, out)
    elif isinstance(n, A.Lambda):
        _used_names(n.body, out)
    elif isinstance(n, A.IfExpr):
        _used_names(n.cond, out)
        _used_names(n.then, out)
        _used_names(n.other, out)
    elif isinstance(n, A.Block):
        for s in n.stmts:
            _used_names(s, out)
    elif isinstance(n, A.Assign):
        _used_names(n.value, out)
        for ix in n.indices:
            _used_names(ix, out)
    elif isinstance(n, A.MultiAssign):
        _used_names(n.value, out)
    elif isinstance(n, A.While):
        _used_names(n.cond, out)
        for s in n.body:
            _used_names(s, out)
    elif isinstance(n, A.ForEach):
        _used_names(n.iterable, out)
        out.add(n.var)
        for s in n.body:
            _used_names(s, out)
    elif isinstance(n, A.IfStmt):
        _used_names(n.cond, out)
        for s in n.then:
            _used_names(s, out)
        if n.other:
            for s in n.other:
                _used_names(s, out)
    elif isinstance(n, A.Return):
        if n.value is not None:
            _used_names(n.value, out)
    elif isinstance(n, A.FnDef):
        for s in n.body:
            _used_names(s, out)


class Checker:
    def __init__(self) -> None:
        self.diags: List[Diag] = []
        self.fn_sigs: Dict[str, Tuple[int, str]] = {}
        self.fn_params: Dict[str, List[Tuple[str, str]]] = {}
        self.records: Dict[str, Set[str]] = {}
        self.scopes: List[Set[str]] = []
        self.shadowed: Set[str] = set()  # builtin names rebound in this fn

    def err(self, n, msg: str, code: str = "E000") -> None:
        self.diags.append(Diag("error", getattr(n, "line", 0), getattr(n, "col", 0), code, msg))

    def warn(self, n, msg: str, code: str = "W100") -> None:
        self.diags.append(Diag("warn", getattr(n, "line", 0), getattr(n, "col", 0), code, msg))

    def define(self, name: str, n=None) -> None:
        self.scopes[-1].add(name)
        if name in BUILTINS:
            self.shadowed.add(name)

    def is_known(self, name: str) -> bool:
        for s in reversed(self.scopes):
            if name in s:
                return True
        return name in BUILTINS or name in self.fn_sigs or name in self.records

    def check_program(self, prog: A.Program) -> List[Diag]:
        for d in prog.decls:
            if isinstance(d, A.RecDef):
                self.records[d.name] = {f[0] for f in d.fields}
                for _, t in d.fields:
                    if t and t not in KNOWN_TYPES:
                        self.warn(d, f"unknown type {t!r}", "W103")
        for d in prog.decls:
            if isinstance(d, A.FnDef):
                self.fn_sigs[d.name] = (len(d.params), d.ret)
                self.fn_params[d.name] = list(d.params)
                if d.name in BUILTINS:
                    self.warn(d, f"function {d.name!r} shadows builtin {d.name!r}", "W102")
                for _, t in d.params:
                    if t and t not in KNOWN_TYPES:
                        self.warn(d, f"unknown type {t!r}", "W103")
                if d.ret and d.ret not in KNOWN_TYPES:
                    self.warn(d, f"unknown type {d.ret!r}")
        if "main" not in self.fn_sigs:
            self.diags.append(Diag("warn", 0, 0, "W104", "no main()"))
        for d in prog.decls:
            if isinstance(d, A.FnDef):
                self.check_fn(d)
        return self.diags

    def check_fn(self, d: A.FnDef) -> None:
        self.shadowed = set()
        self.scopes = [set(p[0] for p in d.params)]
        for pname, _ in d.params:
            if pname in BUILTINS:
                self.shadowed.add(pname)
        for s in d.body:
            self.stmt(s)
        # return-type vs tail-expression literal (W201)
        tail = self._tail_expr(d.body)
        if d.ret and tail is not None:
            lt = infer_type(tail)
            if not _lit_matches_annotation(d.ret, lt, self.records):
                self.warn(tail, f"{d.name}() declares {d.ret!r} but returns a "
                                f"{lt} literal", "W201")
        used: Set[str] = set()
        for s in d.body:
            _used_names(s, used)
        for pname, _ in d.params:
            if pname not in used:
                self.warn(d, f"unused parameter {pname!r} in {d.name}()", "W101")

    @staticmethod
    def _tail_expr(body: List[A.Node]) -> Optional[A.Node]:
        """The expression whose value the function returns (last expr stmt)."""
        if not body:
            return None
        last = body[-1]
        stmt_types = (A.Assign, A.MultiAssign, A.While, A.ForEach,
                      A.IfStmt, A.Return, A.Break, A.Continue, A.FnDef)
        return None if isinstance(last, stmt_types) else last

    def stmt(self, n: A.Node) -> None:
        if isinstance(n, A.Assign):
            self.expr(n.value)
            for ix in n.indices:
                self.expr(ix)
            self.define(n.name, n)
        elif isinstance(n, A.MultiAssign):
            self.expr(n.value)
            for name in n.names:
                self.define(name, n)
        elif isinstance(n, A.While):
            self.expr(n.cond)
            self.scopes.append(set())
            for s in n.body:
                self.stmt(s)
            self.scopes.pop()
        elif isinstance(n, A.ForEach):
            self.expr(n.iterable)
            self.scopes.append(set())
            self.define(n.var, n)
            for s in n.body:
                self.stmt(s)
            self.scopes.pop()
        elif isinstance(n, A.Return):
            if n.value is not None:
                self.expr(n.value)
        elif isinstance(n, A.IfStmt):
            self.expr(n.cond)
            self.scopes.append(set())
            for s in n.then:
                self.stmt(s)
            self.scopes.pop()
            if n.other is not None:
                self.scopes.append(set())
                for s in n.other:
                    self.stmt(s)
                self.scopes.pop()
        elif isinstance(n, A.FnDef):
            self.fn_sigs[n.name] = (len(n.params), n.ret)
            self.fn_params[n.name] = list(n.params)
            self.scopes.append(set(p[0] for p in n.params))
            for s in n.body:
                self.stmt(s)
            self.scopes.pop()
        else:
            self.expr(n)

    def check_arity(self, n: A.Call, fname: str) -> None:
        if fname in self.fn_sigs:
            ar, _ = self.fn_sigs[fname]
            if ar != len(n.args):
                self.err(n.fn, f"{fname} expects {ar} args, got {len(n.args)}", "E002")
        elif fname in BUILTIN_ARITY:
            lo, hi = BUILTIN_ARITY[fname]
            k = len(n.args)
            if k < lo or (hi is not None and k > hi):
                want = f"{lo}" if hi == lo else (f"{lo}..{hi}" if hi is not None else f"{lo}+")
                self.err(n.fn, f"{fname} expects {want} args, got {k}", "E002")

    def check_call_arg_types(self, n: A.Call, fname: str) -> None:
        """Warn (W201) when a call passes a literal that contradicts an
        annotated parameter type of a user-defined function."""
        params = self.fn_params.get(fname)
        if not params:
            return
        for i, arg in enumerate(n.args):
            if i >= len(params):
                break
            ann = params[i][1]
            if not ann:
                continue
            lt = infer_type(arg)
            if not _lit_matches_annotation(ann, lt, self.records):
                self.warn(arg, f"{fname}() parameter {params[i][0]!r} is {ann!r} "
                                f"but got a {lt} literal", "W201")

    def expr(self, n: A.Node) -> None:
        if isinstance(n, A.Name):
            if not self.is_known(n.id):
                self.err(n, f"undefined name {n.id!r}", "E001")
        elif isinstance(n, A.BinOp):
            self.expr(n.left)
            self.expr(n.right)
            lt, rt = infer_type(n.left), infer_type(n.right)
            if _binop_incompatible(n.op, lt, rt):
                self.err(n, f"cannot apply {n.op!r} to {lt} and {rt} literals", "E201")
        elif isinstance(n, A.UnOp):
            self.expr(n.expr)
        elif isinstance(n, A.Call):
            self.expr(n.fn)
            for a in n.args:
                self.expr(a)
            if isinstance(n.fn, A.Name):
                if n.fn.id in self.shadowed:
                    self.warn(n.fn, f"call to {n.fn.id!r} resolves to local, not builtin", "W102")
                self.check_arity(n, n.fn.id)
                self.check_call_arg_types(n, n.fn.id)
                if (n.fn.id not in self.fn_sigs and n.fn.id not in BUILTINS
                        and not self.is_known(n.fn.id)):
                    self.err(n.fn, f"undefined function {n.fn.id!r}", "E001")
        elif isinstance(n, A.Index):
            self.expr(n.obj)
            self.expr(n.index)
        elif isinstance(n, A.Field):
            self.expr(n.obj)
            if isinstance(n.obj, A.Name) and n.obj.id in self.records:
                if n.name not in self.records[n.obj.id]:
                    self.err(n, f"record {n.obj.id} has no field {n.name!r}", "E003")
        elif isinstance(n, A.ListLit):
            for i in n.items:
                self.expr(i)
        elif isinstance(n, A.MapLit):
            for k, v in n.pairs:
                self.expr(k)
                self.expr(v)
        elif isinstance(n, A.RecLit):
            if n.name not in self.records:
                self.err(n, f"unknown record {n.name!r}", "E003")
            else:
                for k, v in n.pairs:
                    if k not in self.records[n.name]:
                        self.err(n, f"record {n.name} has no field {k!r}", "E003")
                    self.expr(v)
        elif isinstance(n, A.Lambda):
            self.scopes.append(set(p[0] for p in n.params))
            for pname, _ in n.params:
                if pname in BUILTINS:
                    self.shadowed.add(pname)
            self.expr(n.body)
            self.scopes.pop()
        elif isinstance(n, A.IfExpr):
            self.expr(n.cond)
            self.expr(n.then)
            self.expr(n.other)
        elif isinstance(n, A.Block):
            for s in n.stmts:
                self.stmt(s)


def check_source(src: str) -> List[Diag]:
    """Check FT source. Lex/parse failures become E005/E004 diagnostics."""
    from .errors import FTLexError, FTParseError
    try:
        prog = parse(src)
    except FTLexError as e:
        return [Diag("error", e.line or 0, e.col or 0, "E005", e.message)]
    except FTParseError as e:
        return [Diag("error", e.line or 0, e.col or 0, "E004", e.message)]
    return Checker().check_program(prog)
