"""Heuristic Python → FT translator (`python -m ft translate file.py [-o out.ft]`).

Best-effort, statement-oriented translation. Supported surface:
  def/return, if/elif/else, while, for (incl. range / .items()), print,
  assignments (plain / multi / index / augmented), literals, calls, lambdas,
  basic method calls (append/strip/split/join/...), simple comprehensions.

Unsupported constructs become `// py-drop: ...` comment lines (dropped, not
fatal). The output is meant to `ft parse` cleanly; semantics are close but not
guaranteed (Python `/` becomes `Fv/Fv` true division, `//` becomes FT `/`).

Not core-VM work: pure CLI/docs surface, no VM/JS numeric or map changes.
"""
from __future__ import annotations

import ast
from typing import Dict, List, Optional, Tuple

# Names that collide with FT keywords — renamed on export (suffix `_`).
_FT_KEYWORDS = {"F", "I", "R", "T", "V", "break", "continue", "false",
                "null", "return", "true"}

# Python name → FT builtin. Python-compatible aliases (print/len/int/...) are
# kept as-is; only divergent names are remapped.
_NAME_MAP: Dict[str, str] = {
    "sorted": "sort",
    "reversed": "rev",
    "reduce": "reduce",  # passthrough (unsupported at runtime, parses)
}

# method-call desugars: (method, nargs_including_self) → FT template.
# Short builtin names (Upr/Trim/...) so user variables like `upper = ...`
# do not shadow the desugared call (Python method calls don't go through globals).
_METHOD_MAP = {
    ("append", 2): "P({o},{a0})",
    ("strip", 1): "Trim({o})",
    ("split", 1): "Sp({o},\" \")",
    ("split", 2): "Sp({o},{a0})",
    ("join", 2): "J({a0},{o})",
    ("lower", 1): "Lwr({o})",
    ("upper", 1): "Upr({o})",
    ("replace", 3): "Rep({o},{a0},{a1})",
    ("startswith", 2): "Starts({o},{a0})",
    ("endswith", 2): "Ends({o},{a0})",
    ("find", 2): "Fd({o},{a0})",
    ("get", 2): "G({o},{a0},null)",
    ("get", 3): "G({o},{a0},{a1})",
    ("keys", 1): "K({o})",
    ("values", 1): "Vls({o})",
    ("items", 1): "{o}",
}


class TranslateError(Exception):
    """Raised when the Python source cannot be translated at all."""


class _T:
    """Per-module translator state."""

    def __init__(self) -> None:
        self.dropped: List[str] = []
        self.temp = 0

    def fresh(self, stem: str = "t") -> str:
        self.temp += 1
        return f"{stem}{self.temp}"

    def drop(self, what: str) -> str:
        self.dropped.append(what)
        return f"// py-drop: {what}"


def _esc_string(s: str) -> str:
    out = []
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\0":
            out.append("\\0")
        elif ord(ch) < 0x20:
            out.append(" ")  # FT strings have no \u escape; keep parseable
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _ident(name: str) -> str:
    if name in _FT_KEYWORDS:
        return name + "_"
    return name


def _binop(op: ast.operator) -> str:
    return {
        ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/",
        ast.FloorDiv: "//", ast.Mod: "%", ast.Pow: "**",
    }.get(type(op), "?")


def _cmpop(op: ast.cmpop) -> str:
    return {
        ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=",
        ast.Gt: ">", ast.GtE: ">=",
    }.get(type(op), "?")


def _py_type_comment(node: ast.expr) -> str:
    return type(node).__name__


class Translator(ast.NodeVisitor):
    def __init__(self) -> None:
        self.st = _T()

    # ---------- expressions ----------

    def expr(self, node: ast.expr) -> str:
        return self.visit(node)

    def visit_Constant(self, n: ast.Constant) -> str:
        v = n.value
        if v is None:
            return "null"
        if v is True:
            return "true"
        if v is False:
            return "false"
        if isinstance(v, int):
            return str(v)
        if isinstance(v, float):
            r = repr(v)
            if "e" in r or "E" in r or "inf" in r or "nan" in r:
                if r in ("inf", "-inf", "nan"):
                    return self.st.drop(f"float {r}") and "0"
                r = format(v, ".17f").rstrip("0")
                if r.endswith("."):
                    r += "0"
            return r
        if isinstance(v, str):
            return _esc_string(v)
        if isinstance(v, bytes):
            return _esc_string(v.decode("utf-8", "replace"))
        return self.st.drop(f"constant {v!r}") and "null"

    def visit_Name(self, n: ast.Name) -> str:
        return _ident(_NAME_MAP.get(n.id, n.id))

    def visit_List(self, n: ast.List) -> str:
        return "[" + ",".join(self.expr(e) for e in n.elts) + "]"

    def visit_Tuple(self, n: ast.Tuple) -> str:
        return "[" + ",".join(self.expr(e) for e in n.elts) + "]"

    def visit_Set(self, n: ast.Set) -> str:
        return "[" + ",".join(self.expr(e) for e in n.elts) + "]"

    def visit_Dict(self, n: ast.Dict) -> str:
        parts = []
        for k, v in zip(n.keys, n.values):
            if k is None:
                continue  # **spread unsupported
            parts.append(f"{self.expr(k)}:{self.expr(v)}")
        return "{" + ",".join(parts) + "}"

    def visit_BinOp(self, n: ast.BinOp) -> str:
        l, r = self.expr(n.left), self.expr(n.right)
        op = _binop(n.op)
        if op == "**":
            return f"Pow({l},{r})"
        if op == "/":
            # Python `/` is true division; FT `/` on two ints floors.
            return f"(Fv({l})/Fv({r}))"
        if op == "//":
            return f"({l}/{r})"
        return f"({l}{op}{r})"

    def visit_UnaryOp(self, n: ast.UnaryOp) -> str:
        e = self.expr(n.operand)
        if isinstance(n.op, ast.Not):
            return f"(!{e})"
        if isinstance(n.op, ast.USub):
            return f"(-{e})"
        if isinstance(n.op, ast.UAdd):
            return f"(+{e})"
        return self.st.drop(f"unary {_py_type_comment(n.op)}") and "null"

    def visit_BoolOp(self, n: ast.BoolOp) -> str:
        op = "&&" if isinstance(n.op, ast.And) else "||"
        parts = [self.expr(v) for v in n.values]
        return "(" + op.join(parts) + ")"

    def visit_Compare(self, n: ast.Compare) -> str:
        left = self.expr(n.left)
        out = []
        cur = left
        for op, comp in zip(n.ops, n.comparators):
            rhs = self.expr(comp)
            if isinstance(op, ast.In):
                out.append(f"Cn({rhs},{cur})")
            elif isinstance(op, ast.NotIn):
                out.append(f"(!Cn({rhs},{cur}))")
            elif isinstance(op, (ast.Is, ast.IsNot)):
                eq = "==" if isinstance(op, ast.Is) else "!="
                out.append(f"({cur}{eq}{rhs})")
            else:
                out.append(f"({cur}{_cmpop(op)}{rhs})")
            cur = rhs
        return "(" + "&&".join(out) + ")" if len(out) > 1 else out[0]

    def visit_IfExp(self, n: ast.IfExp) -> str:
        return f"({self.expr(n.test)}?{self.expr(n.body)}:{self.expr(n.orelse)})"

    def visit_Subscript(self, n: ast.Subscript) -> str:
        o = self.expr(n.value)
        s = n.slice
        if isinstance(s, ast.Slice):
            lo = self.expr(s.lower) if s.lower else "0"
            if s.upper is None:
                return f"Sl({o},{lo})"
            return f"Sl({o},{lo},{self.expr(s.upper)})"
        return f"{o}[{self.expr(s)}]"

    def visit_Attribute(self, n: ast.Attribute) -> str:
        # `math.sqrt` etc. become field access (parses; may be a runtime error).
        return f"{self.expr(n.value)}.{n.attr}"

    def visit_Call(self, n: ast.Call) -> str:
        args = [self.expr(a) for a in n.args]
        if n.keywords:
            self.st.drop("call keywords")
        f = n.func
        # method call desugar
        if isinstance(f, ast.Attribute):
            obj = self.expr(f.value)
            key = (f.attr, 1 + len(args))
            tpl = _METHOD_MAP.get(key)
            if tpl:
                return tpl.format(o=obj, a0=args[0] if args else "",
                                  a1=args[1] if len(args) > 1 else "")
            return f"{obj}.{f.attr}({','.join(args)})"
        if isinstance(f, ast.Name):
            name = _NAME_MAP.get(f.id, f.id)
            if f.id == "print":
                # print(a, b) → O(fmt("{} {}",a,b))
                if len(args) <= 1:
                    return f"O({args[0]})" if args else "O()"
                seps = "{} " * (len(args) - 1) + "{}"
                return f'O(Fmt("{seps}",{",".join(args)}))'
            if f.id in ("map", "filter"):
                # Python map(fn, xs) / filter(fn, xs) → FT map(xs, fn) / filter(xs, fn)
                if len(args) == 2:
                    return f"{f.id}({args[1]},{args[0]})"
                self.st.drop(f"{f.id} with {len(args)} args")
                return "[]"
            if f.id == "range":
                # Rg(n) -> [0..n); Rg(a,b) -> [a..b) (Python range(a,b))
                if len(args) == 1:
                    return f"Rg({args[0]})"
                if len(args) == 2:
                    return f"Rg({args[0]},{args[1]})"
                self.st.drop("range step")
                return f"Rg({args[0]},{args[1]})"
            return f"{_ident(name)}({','.join(args)})"
        return f"({self.expr(f)})({','.join(args)})"

    def visit_Lambda(self, n: ast.Lambda) -> str:
        if any(a.arg in _FT_KEYWORDS for a in n.args.args):
            self.st.drop("lambda keyword param")
        params = ",".join(_ident(a.arg) for a in n.args.args)
        body = self.expr(n.body)
        if isinstance(n.body, ast.Lambda):
            body = f"({body})"  # avoid the `(n)=>()=>e` parse trap
        return f"({params})=>{body}"

    def visit_JoinedStr(self, n: ast.JoinedStr) -> str:
        # f-string → fmt("...", args)
        parts, args = [], []
        for v in n.values:
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                parts.append(v.value.replace("{", "{{").replace("}", "}}"))
            elif isinstance(v, ast.FormattedValue):
                parts.append("{}")
                args.append(self.expr(v.value))
            else:
                parts.append("{}")
                args.append(self.expr(v))
        tpl = "".join(parts)
        return f'Fmt({_esc_string(tpl)}{"," if args else ""}{",".join(args)})'

    def visit_ListComp(self, n: ast.ListComp) -> str:
        # [e for x in xs if c] → map(filter(xs,(x)=>c),(x)=>e)
        if len(n.generators) != 1 or n.generators[0].is_async:
            self.st.drop("listcomp (multiple for)")
            return "[]"
        g = n.generators[0]
        if not isinstance(g.target, ast.Name):
            self.st.drop("listcomp (tuple target)")
            return "[]"
        x = _ident(g.target.id)
        coll = self.expr(g.iter)
        for cond in reversed(g.ifs):
            coll = f"filter({coll},({x})=>{self.expr(cond)})"
        return f"map({coll},({x})=>{self.expr(n.elt)})"

    def visit_DictComp(self, n: ast.DictComp) -> str:
        self.st.drop("dictcomp")
        return "{}"

    def visit_SetComp(self, n: ast.SetComp) -> str:
        self.st.drop("setcomp")
        return "[]"

    def visit_GeneratorExp(self, n: ast.GeneratorExp) -> str:
        self.st.drop("genexp")
        return "[]"

    def visit_NamedExpr(self, n: ast.NamedExpr) -> str:
        self.st.drop("walrus")
        return self.expr(n.value)

    def generic_visit(self, node: ast.AST) -> str:
        self.st.drop(f"expr {type(node).__name__}")
        return "null"

    # ---------- statements ----------

    def stmt_lines(self, n: ast.stmt) -> List[str]:
        m = getattr(self, "st_" + type(n).__name__, None)
        if m is None:
            return [self.st.drop(f"stmt {type(n).__name__}")]
        return m(n)

    def _block(self, body: List[ast.stmt]) -> List[str]:
        out: List[str] = []
        for s in body:
            out.extend(self.stmt_lines(s))
        return out

    def st_Return(self, n: ast.Return) -> List[str]:
        if n.value is None:
            return ["return"]
        return [f"return {self.expr(n.value)}"]

    def st_Assign(self, n: ast.Assign) -> List[str]:
        val = self.expr(n.value)
        targets = n.targets
        if len(targets) == 1:
            t = targets[0]
            if isinstance(t, ast.Tuple):
                names = ",".join(self.expr(e) for e in t.elts)
                return [f"{names}={val}"]
            return [f"{self._target(t)}={val}"]
        return [f"{self._target(t)}={val}" for t in targets]

    def _target(self, t: ast.expr) -> str:
        if isinstance(t, ast.Name):
            return _ident(t.id)
        if isinstance(t, ast.Subscript):
            return self.visit_Subscript(t)
        if isinstance(t, ast.Attribute):
            return self.visit_Attribute(t)
        if isinstance(t, ast.Tuple):
            return "[" + ",".join(self._target(e) for e in t.elts) + "]"
        self.st.drop(f"assign target {type(t).__name__}")
        return "_"

    def st_AnnAssign(self, n: ast.AnnAssign) -> List[str]:
        if n.value is None:
            return [self.st.drop(f"annotated {n.target.id if isinstance(n.target, ast.Name) else '?'}")]
        return [f"{self._target(n.target)}={self.expr(n.value)}"]

    def st_AugAssign(self, n: ast.AugAssign) -> List[str]:
        op = _binop(n.op)
        if op in ("**", "//", "?"):
            return [self.st.drop(f"aug {op}")]
        return [f"{self._target(n.target)}{op}={self.expr(n.value)}"]

    def st_Expr(self, n: ast.Expr) -> List[str]:
        v = n.value
        if isinstance(v, ast.Constant) and isinstance(v.value, str):
            # module/def docstring
            first = v.value.strip().splitlines()[0] if v.value.strip() else ""
            return [f"// {first}"] if first else []
        return [self.expr(v)]

    def st_Pass(self, n: ast.Pass) -> List[str]:
        return []

    def st_Break(self, n: ast.Break) -> List[str]:
        return ["break"]

    def st_Continue(self, n: ast.Continue) -> List[str]:
        return ["continue"]

    def st_Assert(self, n: ast.Assert) -> List[str]:
        lines = [f"assert({self.expr(n.test)})"]
        if n.msg is not None:
            lines.append(self.st.drop("assert msg"))
        return lines

    def st_If(self, n: ast.If) -> List[str]:
        cond = self.expr(n.test)
        then = self._block(n.body)
        out = [f"T {cond}{{"] + then
        if not n.orelse:
            out.append("}")
            return out
        # elif chain → nested T in the else branch
        if len(n.orelse) == 1 and isinstance(n.orelse[0], ast.If):
            nested = self.st_If(n.orelse[0])
            out.append("}:{")
            out.extend(nested)
            out.append("}")
            return out
        out.append("}:{")
        out.extend(self._block(n.orelse))
        out.append("}")
        return out

    def st_While(self, n: ast.While) -> List[str]:
        out = [f"~{self.expr(n.test)}{{"] + self._block(n.body) + ["}"]
        if n.orelse:
            out.append(self.st.drop("while/else"))
        return out

    def st_For(self, n: ast.For) -> List[str]:
        if getattr(n, "type_comment", None):
            self.st.drop("for type_comment")
        it = n.iter
        tgt = n.target
        # for k, v in d.items(): →  V kv d{k=kv[0] v=kv[1] ...}
        if (isinstance(tgt, ast.Tuple) and len(tgt.elts) == 2
                and isinstance(it, ast.Call) and isinstance(it.func, ast.Attribute)
                and it.func.attr == "items" and not it.args):
            kv = self.st.fresh("kv")
            k, v = self.expr(tgt.elts[0]), self.expr(tgt.elts[1])
            head = f"V {kv} {self.expr(it.func.value)}{{"
            pre = [f"{k}={kv}[0]", f"{v}={kv}[1]"]
            out = [head] + pre + self._block(n.body) + ["}"]
            return out
        var = self.expr(tgt) if not isinstance(tgt, ast.Tuple) else \
            ",".join(self.expr(e) for e in tgt.elts)
        out = [f"V {var} {self.expr(it)}{{"] + self._block(n.body) + ["}"]
        if n.orelse:
            out.append(self.st.drop("for/else"))
        return out

    def st_FunctionDef(self, n: ast.FunctionDef) -> List[str]:
        params = ", ".join(_ident(a.arg) for a in n.args.args)
        if n.args.vararg or n.args.kwarg or n.args.kwonlyargs or n.args.defaults \
                or n.args.posonlyargs:
            self.st.drop(f"{n.name}: fancy params")
        body = n.body
        head = f"F {n.name}({params})"
        # single `return e` → F f(x)=e
        if len(body) == 1 and isinstance(body[0], ast.Return) and body[0].value is not None:
            return [f"{head}={self.expr(body[0].value)}"]
        if (len(body) == 1 and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            # docstring-only function
            return [f"{head}{{", f"// {body[0].value.value.strip().splitlines()[0]}", "null", "}"]
        out = [f"{head}{{"] + self._block(body) + ["}"]
        return out

    st_AsyncFunctionDef = st_FunctionDef

    def st_ClassDef(self, n: ast.ClassDef) -> List[str]:
        return [self.st.drop(f"class {n.name}")]

    def st_Import(self, n: ast.Import) -> List[str]:
        names = ",".join(a.name for a in n.names)
        return [self.st.drop(f"import {names}")]

    def st_ImportFrom(self, n: ast.ImportFrom) -> List[str]:
        return [self.st.drop(f"from {n.module or ''} import ...")]

    def st_Raise(self, n: ast.Raise) -> List[str]:
        return ["exit(1)"] if n.exc is None else [self.st.drop("raise")]

    def st_Try(self, n: ast.Try) -> List[str]:
        return [self.st.drop("try/except (wrap with Guard(expr,fallback))")]

    def st_With(self, n: ast.With) -> List[str]:
        return [self.st.drop("with")]

    def st_Global(self, n: ast.Global) -> List[str]:
        return [self.st.drop("global")]

    def st_Nonlocal(self, n: ast.Nonlocal) -> List[str]:
        return [self.st.drop("nonlocal")]


def translate_source(py_src: str) -> str:
    """Translate Python source text to FT source text (best effort)."""
    try:
        tree = ast.parse(py_src)
    except SyntaxError as e:
        raise TranslateError(f"python syntax error: {e}") from None

    t = Translator()
    decls: List[str] = []
    top_stmts: List[str] = []

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            decls.extend(t.stmt_lines(node))
        elif isinstance(node, ast.ClassDef):
            decls.append(t.st.drop(f"class {node.name}"))
        else:
            top_stmts.extend(t.stmt_lines(node))

    # Skip a trailing `if __name__ == "__main__": main()` guard — FT runs main.
    top_stmts = _strip_main_guard(top_stmts)

    has_main = any(s.startswith("F main(") for s in decls)
    out: List[str] = ["// ft-translate: heuristic Python → FT"]
    if t.st.dropped:
        out.append(f"// py-drop count: {len(t.st.dropped)}")
    out.extend(decls)
    if top_stmts:
        if has_main:
            # Cannot mix top-level stmts with F main — fold into main's body.
            out = _fold_into_main(out, top_stmts, t)
        else:
            out.extend(top_stmts)
    out.append("")
    return "\n".join(out)


def _strip_main_guard(lines: List[str]) -> List[str]:
    """Drop a translated `T __name__==...{main()}` guard: FT runs main implicitly."""
    out: List[str] = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("T ") and "__name__" in ln and ln.endswith("{"):
            depth = 0
            j = i
            while j < len(lines):
                depth += lines[j].count("{") - lines[j].count("}")
                j += 1
                if depth == 0:
                    break
            inner = [x.strip() for x in lines[i + 1:j - 1]] if j - i > 2 else []
            if all(x.startswith("//") or x in ("main()", "O()") for x in inner):
                i = j  # drop the whole guard
                continue
            out.extend(lines[i:j])
            i = j
            continue
        out.append(ln)
        i += 1
    return out


def _fold_into_main(decl_lines: List[str], top_stmts: List[str],
                    t: Translator) -> List[str]:
    """Insert top-level statements at the start of `F main(` body."""
    out: List[str] = []
    i = 0
    inserted = False
    while i < len(decl_lines):
        ln = decl_lines[i]
        out.append(ln)
        if not inserted and ln.startswith("F main("):
            if ln.endswith("{"):
                out.extend(top_stmts)
                inserted = True
            elif "=" in ln:
                # F main()=expr → expand to block
                out.pop()
                expr = ln.split("=", 1)[1]
                out.append(ln.split("=", 1)[0] + "{")
                out.extend(top_stmts)
                out.append(expr)
                out.append("}")
                inserted = True
        i += 1
    if not inserted:
        out.extend(top_stmts)
    return out


def translate_file(path: str, out_path: Optional[str] = None) -> Tuple[str, str]:
    """Translate a .py file; write to out_path when given. Returns (ft_src, out_path)."""
    with open(path, encoding="utf-8") as f:
        py_src = f.read()
    ft_src = translate_source(py_src)
    if out_path:
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(ft_src)
    return ft_src, out_path or ""
