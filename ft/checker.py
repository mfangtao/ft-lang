"""Static checker for FT: unknown names, arity, shadowing, unused params,
plus gradual type checks (E201/E203/E204/W201) over literal and env types."""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from . import ast as A
from .builtins import BUILTINS, BUILTIN_ARITY, BUILTIN_RET
from .parser import parse


@dataclass
class Diag:
    severity: str
    line: int
    col: int
    code: str
    message: str
    # Source file this diagnostic belongs to (absolute/normpath). Set by
    # multi-file check/LSP after LineMap remap or by visibility per-module.
    file: Optional[str] = None


KNOWN_TYPES = {"n", "s", "b", "l", "m", "u", "f", "any", ""}

# ---- literal type inference (checker v2) ----------------------------------
# Static *literal* types inferred from expressions. Distinct from the single
# letter annotation names in KNOWN_TYPES. `None` means "unknown / not a
# literal we can type" — never flagged.
NUMERIC = {"int", "float"}
_BAD_ARITH = {"str", "list", "map", "bool", "null", "record", "Result", "func"}
# non-indexable object types (runtime: `index get: not indexable`)
_NOT_INDEXABLE = {"bool", "null", "record", "Result", "func"}
# types whose field access always fails at runtime (`field on <t>`); map is
# excluded (missing field → null) and record/Result are legal (`.v`/`.e`)
_NOT_FIELD = {"str", "list", "bool", "null", "func"}
# key types that always fail when indexing a list/str (VM: TypeError →
# "not indexable" / "not assignable"). bool works (True==1); "num" may be
# int at runtime → not flagged (strict-but-narrow).
_BAD_INDEX_KEY = {"str", "null", "float", "list", "map", "record",
                  "Result", "func"}
# pseudo-type for annotated params `(a:n)` — any numeric
_ANN_TO_TYPE = {"n": "num", "s": "str", "b": "bool", "l": "list",
                "m": "map", "f": "func", "u": "null"}


def _is_num(t: Optional[str]) -> bool:
    return t in NUMERIC or t == "num"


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
    if op in ("==", "!=", "<", ">", "<=", ">=", "in"):
        return "bool"
    if op in ("&&", "||"):
        # deciding-operand (Python and/or): the result IS one of the operands —
        # both sides known and equal → that type; anything else unknown
        # (bool&&bool still types as bool)
        if lt is not None and lt == rt:
            return lt
        return None
    if op == "+":
        if lt == "str" or rt == "str":
            return "str"
        if lt == "list" and rt == "list":
            return "list"
        if _is_num(lt) and _is_num(rt):
            return "float" if "float" in (lt, rt) else "int"
        return None
    if op in ("-", "*"):
        if _is_num(lt) and _is_num(rt):
            return "float" if "float" in (lt, rt) else "int"
        return None
    if op == "/":
        # VM/JS: int/int floors to int (a // b); a float operand → true division
        if lt == "int" and rt == "int":
            return "int"
        if _is_num(lt) and _is_num(rt):
            if lt == "float" or rt == "float":
                return "float"
            return "num"  # num involved: runtime int or float → num (both numeric)
        return None
    if op == "%":
        if _is_num(lt) and _is_num(rt):
            return "int"
        return None
    return None


def _binop_incompatible(op: str, lt: Optional[str], rt: Optional[str]) -> bool:
    """True when two *known* types are clearly incompatible under `op`.

    Only fires when BOTH sides have a known type (literal or env-tracked) —
    unknown variables / calls are never flagged, so this is a strict-but-narrow
    check. The VM still coerces some pairs at runtime (e.g. `1 + "a"` → `"1a"`,
    `true + "a"` → `"truea"`); the checker rejects the number+string family
    statically as a likely bug (see DIAG_CODES.md E201). Pairs that raise at
    runtime (`true+1`, `null*2`, `[1]+1`, `map+map`) are always flagged.
    """
    if lt is None or rt is None:
        return False
    if op == "+":
        a_num, b_num = _is_num(lt), _is_num(rt)
        a_str, b_str = lt == "str", rt == "str"
        if a_str or b_str:
            # str involved: only the num+str family is flagged (existing
            # strictness); list/bool/null/map + str all coerce at runtime.
            return (a_num and b_str) or (a_str and b_num)
        # no str on either side: only num+num and list+list are legal
        if a_num and b_num:
            return False
        if lt == "list" and rt == "list":
            return False
        return True
    if op in ("-", "*", "/", "%"):
        # str / list / map / bool / null / record / func are non-numeric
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
        return _is_num(lit)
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


def _walk_nodes(n: A.Node, fn) -> None:
    """Visit every AST node in a subtree (depth-first)."""
    if not isinstance(n, A.Node):
        return
    fn(n)
    for f in dataclasses.fields(n):
        v = getattr(n, f.name)
        if isinstance(v, A.Node):
            _walk_nodes(v, fn)
        elif isinstance(v, (list, tuple)):
            for it in v:
                if isinstance(it, A.Node):
                    _walk_nodes(it, fn)
                elif isinstance(it, (list, tuple)):
                    for e in it:
                        if isinstance(e, A.Node):
                            _walk_nodes(e, fn)


class Checker:
    def __init__(self) -> None:
        self.diags: List[Diag] = []
        self.fn_sigs: Dict[str, Tuple[int, str]] = {}
        self.fn_params: Dict[str, List[Tuple[str, str]]] = {}
        self.records: Dict[str, Set[str]] = {}
        # record type name → field name → mapped static type (annotation wins;
        # untyped fields may be inferred from uniform RecLit literals)
        self.rec_fields: Dict[str, Dict[str, Optional[str]]] = {}
        # record type name → field name → raw annotation letter (W201 only)
        self.rec_ann: Dict[str, Dict[str, str]] = {}
        self.scopes: List[Set[str]] = []
        self.shadowed: Set[str] = set()  # builtin names rebound in this fn
        # function-level name → known type (assignment is function-scoped in
        # the runtime; None / missing = unknown → never flagged)
        self.env: Dict[str, Optional[str]] = {}
        # function-level name → record type name when env says "record"
        # (parallel to env; popped whenever the binding is not a known record)
        self.env_rec: Dict[str, str] = {}
        # function-level name → list element type (set from uniform ListLit)
        self.env_elem: Dict[str, Optional[str]] = {}
        # top-level function name → inferred return type (annotation wins;
        # None / missing = unknown → call results never flagged)
        self.fn_ret: Dict[str, Optional[str]] = {}
        # top-level function name → record type name of its record return
        self.fn_rec: Dict[str, str] = {}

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

    def type_of(self, n: A.Node) -> Optional[str]:
        """Env-aware static type of an expression, or None if unknown."""
        if isinstance(n, A.Name):
            return self.env.get(n.id)
        if isinstance(n, A.BinOp):
            return _binop_result_type(n.op, self.type_of(n.left), self.type_of(n.right))
        if isinstance(n, A.UnOp):
            t = self.type_of(n.expr)
            if n.op == "-":
                return t if _is_num(t) else None
            return "bool" if n.op == "!" else None
        if isinstance(n, A.IfExpr):
            a, b = self.type_of(n.then), self.type_of(n.other)
            return a if (a is not None and a == b) else None
        if isinstance(n, A.Call):
            if isinstance(n.fn, A.Name) and n.fn.id in ("Ok", "Err"):
                return "Result"
            # top-level user function → inferred return type; a local of the
            # same name shadows it (result stays unknown, as before)
            if isinstance(n.fn, A.Name) and n.fn.id not in self.env:
                fname = n.fn.id
                if fname in self.fn_sigs:
                    ret = self.fn_ret.get(fname)
                    if ret is not None:
                        return ret
                elif fname not in self.shadowed:
                    return self._builtin_ret(n, fname)
            return None
        if isinstance(n, A.Field):
            # record field access: typed only when the base's record type is
            # tracked (annotated param / RecLit bind / record-returning fn)
            if self.type_of(n.obj) == "record":
                rec = self._rec_of(n.obj)
                if rec is not None:
                    return self.rec_fields.get(rec, {}).get(n.name)
            return None
        return infer_type(n)

    def _rec_of(self, n: A.Node) -> Optional[str]:
        """Record type name of an expression when statically tracked, else None."""
        if isinstance(n, A.Name):
            return self.env_rec.get(n.id)
        if isinstance(n, A.RecLit):
            return n.name if n.name in self.records else None
        if isinstance(n, A.Field):
            # nested record field: `holder.inner` typed by inner's annotation
            if self.type_of(n.obj) != "record":
                return None
            base_rec = self._rec_of(n.obj)
            if base_rec is None:
                return None
            ann = self.rec_ann.get(base_rec, {}).get(n.name)
            if ann:
                b = ann.split("<")[0].strip()
                if b in self.records:
                    return b
            return None
        if isinstance(n, A.Call) and isinstance(n.fn, A.Name):
            if n.fn.id in self.env or n.fn.id in self.shadowed:
                return None  # local shadows the function name
            return self.fn_rec.get(n.fn.id)
        return None

    def _env_fresh(self) -> None:
        self.env = {}
        self.env_rec = {}
        self.env_elem = {}

    def _env_save(self) -> Tuple[dict, dict, dict]:
        return (self.env, self.env_rec, self.env_elem)

    def _env_restore(self, snap) -> None:
        self.env, self.env_rec, self.env_elem = snap

    def _bind_param(self, pname: str, ann: str) -> None:
        t = self._ann_type(ann)
        if t is not None:
            self.env[pname] = t
        if ann:
            base = ann.split("<")[0].strip()
            if base in self.records:
                self.env_rec[pname] = base

    def _builtin_ret(self, n: A.Call, fname: str) -> Optional[str]:
        """Static result type of a builtin call (None = unknown / never flagged)."""
        fixed = BUILTIN_RET.get(fname)
        if fixed is not None:
            return fixed
        argt = [self.type_of(a) for a in n.args]
        if fname in ("C", "concat"):
            if any(t == "str" for t in argt):
                return "str"
            if argt and all(t == "list" for t in argt):
                return "list"
            return None
        if fname in ("P", "push"):
            return "list" if argt and argt[0] == "list" else None
        if fname in ("S", "set"):
            return argt[0] if argt and argt[0] in ("map", "list") else None
        if fname in ("Sl", "slice"):
            return argt[0] if argt and argt[0] in ("str", "list") else None
        if fname in ("D", "del"):
            return "map" if argt and argt[0] == "map" else None
        if fname == "Or":
            ta = argt[0] if len(argt) > 0 else None
            tb = argt[1] if len(argt) > 1 else None
            if ta is not None and ta != "null":
                return ta  # known non-null a always wins
            if ta == "null":
                return tb
            return None
        if fname in ("Ab", "abs"):
            if argt and (argt[0] in NUMERIC or argt[0] == "num"):
                return argt[0]
            return None
        if fname in ("Mn", "min", "Mx", "max"):
            if not argt:
                return None
            if len(argt) == 1 and argt[0] == "str":
                return "str"
            if all(t == "int" for t in argt):
                return "int"
            if all(t == "float" for t in argt):
                return "float"
            return None
        if fname in ("Clamp", "clamp"):
            if (argt and len(set(argt)) == 1
                    and all(t in NUMERIC or t == "num" for t in argt)):
                return argt[0]
            return None
        return None

    def _ann_type(self, ann: str) -> Optional[str]:
        if not ann:
            return None
        base = ann.split("<")[0].strip()
        if base in self.records:
            return "record"
        if base in ("Ok", "Err"):
            return "Result"
        return _ANN_TO_TYPE.get(base)

    def _ann_field_type(self, ann: str) -> Optional[str]:
        """Mapped static type of a record-field annotation (None = unknown)."""
        if not ann:
            return None
        base = ann.split("<")[0].strip()
        if base in self.records:
            return "record"
        if base in ("Ok", "Err"):
            return "Result"
        return _ANN_TO_TYPE.get(base)

    def _known_ann(self, t: str) -> bool:
        """Annotation letter is accepted: built-in letter or a declared record name."""
        if t in KNOWN_TYPES:
            return True
        return t.split("<")[0].strip() in self.records

    def _infer_rec_fields(self, prog: A.Program) -> None:
        """Fill untyped record fields whose RecLit literals are uniform.

        Records are immutable (no field assignment), so a field's type is the
        type of the value at every construction site. Infer only when every
        RecLit value for that field has a known literal type and they all
        agree — any unknown construction site blocks inference (conservative).
        """
        known: Dict[Tuple[str, str], Set[str]] = {}
        blocked: Set[Tuple[str, str]] = set()

        def visit(n: A.Node) -> None:
            if not isinstance(n, A.RecLit) or n.name not in self.records:
                return
            fields = self.records[n.name]
            for k, v in n.pairs:
                if k not in fields:
                    continue
                if self.rec_ann.get(n.name, {}).get(k):
                    continue  # annotation wins
                t = infer_type(v)
                if t is None:
                    blocked.add((n.name, k))
                else:
                    known.setdefault((n.name, k), set()).add(t)

        for d in prog.decls:
            _walk_nodes(d, visit)
        for (rn, fk), ts in known.items():
            if (rn, fk) in blocked or len(ts) != 1:
                continue
            self.rec_fields[rn][fk] = next(iter(ts))

    def _rec_ret(self, d: A.FnDef) -> Optional[str]:
        """Record type name of a function whose inferred return type is "record"."""
        if d.ret:
            base = d.ret.split("<")[0].strip()
            return base if base in self.records else None
        nodes: List[A.Node] = []
        tail = self._tail_expr(d.body)
        if tail is not None:
            nodes.append(tail)
        rets: List[A.Node] = []
        self._collect_returns(d.body, rets)
        nodes.extend(rets)
        if not nodes or not all(isinstance(n, A.RecLit) for n in nodes):
            return None
        names = {n.name for n in nodes}  # type: ignore[union-attr]
        if len(names) == 1:
            rn = names.pop()
            return rn if rn in self.records else None
        return None

    def check_program(self, prog: A.Program) -> List[Diag]:
        recdefs = [d for d in prog.decls if isinstance(d, A.RecDef)]
        for d in recdefs:
            self.records[d.name] = {f[0] for f in d.fields}
        for d in recdefs:
            self.rec_fields[d.name] = {}
            self.rec_ann[d.name] = {}
            for fname, t in d.fields:
                if t:
                    self.rec_ann[d.name][fname] = t
                    self.rec_fields[d.name][fname] = self._ann_field_type(t)
                    if not self._known_ann(t):
                        self.warn(d, f"unknown type {t!r}", "W103")
                else:
                    self.rec_fields[d.name][fname] = None
        self._infer_rec_fields(prog)
        for d in prog.decls:
            if isinstance(d, A.FnDef):
                self.fn_sigs[d.name] = (len(d.params), d.ret)
                self.fn_params[d.name] = list(d.params)
                if d.name in BUILTINS:
                    self.warn(d, f"function {d.name!r} shadows builtin {d.name!r}", "W102")
                for _, t in d.params:
                    if t and not self._known_ann(t):
                        self.warn(d, f"unknown type {t!r}", "W103")
                if d.ret and not self._known_ann(d.ret):
                    self.warn(d, f"unknown type {d.ret!r}")
        # infer return types (annotation wins; else tail/Return inference
        # with a small fixpoint so unannotated call chains resolve)
        self.fn_ret = {d.name: None for d in prog.decls if isinstance(d, A.FnDef)}
        self.fn_rec = {}
        for _ in range(min(len(self.fn_ret), 8) or 1):
            changed = False
            for d in prog.decls:
                if isinstance(d, A.FnDef) and self.fn_ret.get(d.name) is None:
                    rt = self._compute_ret(d)
                    if rt is not None:
                        self.fn_ret[d.name] = rt
                        if rt == "record":
                            rn = self._rec_ret(d)
                            if rn is not None:
                                self.fn_rec[d.name] = rn
                        changed = True
            if not changed:
                break
        if "main" not in self.fn_sigs:
            self.diags.append(Diag("warn", 0, 0, "W104", "no main()"))
        for d in prog.decls:
            if isinstance(d, A.FnDef):
                self.check_fn(d)
        return self.diags

    def check_fn(self, d: A.FnDef) -> None:
        self.shadowed = set()
        self.scopes = [set(p[0] for p in d.params)]
        saved_env = self._env_save()
        self._env_fresh()
        for pname, ann in d.params:
            self._bind_param(pname, ann)
        for pname, _ in d.params:
            if pname in BUILTINS:
                self.shadowed.add(pname)
        for s in d.body:
            self.stmt(s)
        # return-type vs tail-expression type (W201)
        tail = self._tail_expr(d.body)
        if d.ret and tail is not None:
            lt = self.type_of(tail)
            if not _lit_matches_annotation(d.ret, lt, self.records):
                self.warn(tail, f"{d.name}() declares {d.ret!r} but returns a "
                                f"{lt} literal", "W201")
        used: Set[str] = set()
        for s in d.body:
            _used_names(s, used)
        for pname, _ in d.params:
            if pname not in used:
                self.warn(d, f"unused parameter {pname!r} in {d.name}()", "W101")
        self._env_restore(saved_env)

    @staticmethod
    def _tail_expr(body: List[A.Node]) -> Optional[A.Node]:
        """The expression whose value the function returns (last expr stmt)."""
        if not body:
            return None
        last = body[-1]
        stmt_types = (A.Assign, A.MultiAssign, A.While, A.ForEach,
                      A.IfStmt, A.Return, A.Break, A.Continue, A.FnDef)
        return None if isinstance(last, stmt_types) else last

    @staticmethod
    def _collect_returns(body: List[A.Node], out: List[A.Node]) -> None:
        """Value nodes of every `Return` in a body (skips nested FnDef)."""
        for s in body:
            if isinstance(s, A.Return):
                if s.value is not None:
                    out.append(s.value)
            elif isinstance(s, A.IfStmt):
                Checker._collect_returns(s.then, out)
                if s.other:
                    Checker._collect_returns(s.other, out)
            elif isinstance(s, (A.While, A.ForEach)):
                Checker._collect_returns(s.body, out)
            elif isinstance(s, A.Block):
                Checker._collect_returns(s.stmts, out)

    def _compute_ret(self, d: A.FnDef) -> Optional[str]:
        """Return type of a function: annotation if resolvable, else the
        common known type of its tail expression and explicit returns."""
        if d.ret:
            t = self._ann_type(d.ret)
            if t is not None:
                return t
        saved = self._env_save()
        self._env_fresh()
        for pname, ann in d.params:
            self._bind_param(pname, ann)
        nodes: List[A.Node] = []
        tail = self._tail_expr(d.body)
        if tail is not None:
            nodes.append(tail)
        rets: List[A.Node] = []
        self._collect_returns(d.body, rets)
        nodes.extend(rets)
        types = [self.type_of(x) for x in nodes]
        self._env_restore(saved)
        if not types or any(t is None for t in types):
            return None
        return types[0] if all(t == types[0] for t in types) else None

    def stmt(self, n: A.Node) -> None:
        if isinstance(n, A.Assign):
            self.expr(n.value)
            for ix in n.indices:
                self.expr(ix)
            self.define(n.name, n)
            if not n.indices:
                # plain bind/rebind — always overwrite (rebind to unknown clears)
                self.env[n.name] = self.type_of(n.value)
                r = self._rec_of(n.value)
                if r is not None and self.type_of(n.value) == "record":
                    self.env_rec[n.name] = r
                else:
                    self.env_rec.pop(n.name, None)
                et = self._elem_type(n.value)
                if et is not None:
                    self.env_elem[n.name] = et
                else:
                    self.env_elem.pop(n.name, None)
            else:
                # index-assign (x[i]=e) does not change x's type; E205 when the
                # key type always fails on a known list/str base
                ot = self.env.get(n.name)
                if ot in ("list", "str"):
                    xt = self.type_of(n.indices[0])
                    if xt in _BAD_INDEX_KEY:
                        self.err(n.indices[0],
                                 f"{ot} index requires int key, got {xt}",
                                 "E205")
        elif isinstance(n, A.MultiAssign):
            self.expr(n.value)
            et = self._multi_elem_type(n.value)
            for name in n.names:
                self.define(name, n)
                self.env[name] = et  # None when element type unknown
                self.env_rec.pop(name, None)
                self.env_elem.pop(name, None)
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
            self.env[n.var] = self._elem_type(n.iterable)
            # loop var element is never a tracked record / list-of-list here
            self.env_rec.pop(n.var, None)
            self.env_elem.pop(n.var, None)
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
            saved_env = self._env_save()
            self._env_fresh()
            for pname, ann in n.params:
                self._bind_param(pname, ann)
            for s in n.body:
                self.stmt(s)
            self._env_restore(saved_env)
            self.scopes.pop()
        else:
            self.expr(n)

    def _elem_type(self, iterable: A.Node) -> Optional[str]:
        """Element type of a for-each iterable when statically obvious."""
        if isinstance(iterable, A.Str):
            return "str"
        if isinstance(iterable, A.Name):
            # element type recorded from a uniform ListLit / Str bind
            return self.env_elem.get(iterable.id)
        if isinstance(iterable, A.ListLit) and iterable.items:
            t = None
            for it in iterable.items:
                ti = infer_type(it)
                if ti is None:
                    return None
                if t is None:
                    t = ti
                elif ti != t:
                    return None
            return t
        return None

    @staticmethod
    def _multi_elem_type(v: A.Node) -> Optional[str]:
        """Element type of `a, b = v` (index 0..n of the value), else None.

        Runtime is `t=v; a=t[0]; b=t[1]` — str/list index to elements; only a
        uniform known element type is claimed (literal list or string).
        """
        if isinstance(v, A.Str):
            return "str"
        if isinstance(v, A.ListLit) and v.items:
            t = None
            for it in v.items:
                ti = infer_type(it)
                if ti is None:
                    return None
                if t is None:
                    t = ti
                elif ti != t:
                    return None
            return t
        return None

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
        """Warn (W201) when a call passes a value whose known type
        contradicts an annotated parameter type of a user-defined function."""
        params = self.fn_params.get(fname)
        if not params:
            return
        for i, arg in enumerate(n.args):
            if i >= len(params):
                break
            ann = params[i][1]
            if not ann:
                continue
            lt = self.type_of(arg)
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
            lt, rt = self.type_of(n.left), self.type_of(n.right)
            if _binop_incompatible(n.op, lt, rt):
                self.err(n, f"cannot apply {n.op!r} to {lt} and {rt} literals", "E201")
        elif isinstance(n, A.UnOp):
            self.expr(n.expr)
        elif isinstance(n, A.Call):
            self.expr(n.fn)
            for a in n.args:
                self.expr(a)
            # E203: callee has a known non-function type (literal or env)
            ct = self.type_of(n.fn)
            if ct is not None and ct != "func":
                self.err(n.fn, f"not callable: {ct}", "E203")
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
            # E204: object has a known non-indexable type
            ot = self.type_of(n.obj)
            if ot in _NOT_INDEXABLE or ot in NUMERIC or ot == "num":
                self.err(n, f"not indexable: {ot}", "E204")
            elif ot in ("list", "str"):
                # E205: key type that always fails on list/str
                xt = self.type_of(n.index)
                if xt in _BAD_INDEX_KEY:
                    self.err(n, f"{ot} index requires int key, got {xt}",
                             "E205")
        elif isinstance(n, A.Field):
            self.expr(n.obj)
            ot = self.type_of(n.obj)
            rec = self._rec_of(n.obj) if ot == "record" else None
            if rec is not None and rec in self.records:
                if n.name not in self.records[rec]:
                    self.err(n, f"record {rec} has no field {n.name!r}", "E003")
            elif isinstance(n.obj, A.Name) and n.obj.id in self.records:
                if n.name not in self.records[n.obj.id]:
                    self.err(n, f"record {n.obj.id} has no field {n.name!r}", "E003")
            # E206: field access on a known non-record type (runtime always
            # `field on <t>`; map excluded — missing field returns null)
            if ot is not None and (ot in _NOT_FIELD or _is_num(ot)):
                self.err(n, f"not a record: field access on {ot}", "E206")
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
                    ann = self.rec_ann.get(n.name, {}).get(k)
                    if ann:
                        vt = self.type_of(v)
                        if not _lit_matches_annotation(ann, vt, self.records):
                            self.warn(v, f"record {n.name} field {k!r} is "
                                         f"{ann!r} but got a {vt} literal", "W201")
        elif isinstance(n, A.Lambda):
            self.scopes.append(set(p[0] for p in n.params))
            for pname, _ in n.params:
                if pname in BUILTINS:
                    self.shadowed.add(pname)
            saved_env = self._env_save()
            self.env = dict(self.env)  # lambda body assigns don't leak out
            self.env_rec = dict(self.env_rec)
            self.env_elem = dict(self.env_elem)
            for pname, ann in n.params:
                self._bind_param(pname, ann)
            self.expr(n.body)
            self._env_restore(saved_env)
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
