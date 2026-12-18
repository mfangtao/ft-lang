"""FT pretty-printer: canonical source form from the AST.

Style rules:
- one top-level item (F / R / I) per section, one blank line between items
- top-level script statements (implicit `F main`) stay bare — no forced `F main` wrap
- `F name(params) = expr` stays on one line when it fits in 60 columns;
  otherwise (or when the body holds statements) it becomes a `{ ... }` block
- spaces around `=` and around `?` / `:` of a ternary; one space after the
  `:` that separates a map / record key or a parameter type
- list / map / record literals stay on one line when short, else one entry
  per line
- 2-space indent

Not preserved: `//` comments (they never reach the AST) and stable anchors
(`name#a3f2`, dropped by the lexer). Both vanish on the first format pass.

Guarantees: fmt(fmt(src)) == fmt(src), and parse(fmt(src)) succeeds whenever
parse(src) succeeds. Semantics are unchanged apart from the two drops above.
"""
from __future__ import annotations

from typing import List

from . import ast as A
from .parser import parse

MAX_ONELINE = 60
INDENT = "  "

_EXPR_NODES = (
    A.Num, A.Str, A.Bool, A.Null, A.Name, A.BinOp, A.UnOp, A.Call, A.Index,
    A.Field, A.ListLit, A.MapLit, A.RecLit, A.Lambda, A.IfExpr,
)


def _pad(level: int) -> str:
    return INDENT * level


def _fmt_str(s: str) -> str:
    out = ['"']
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\0":
            out.append("\\0")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _fmt_num(n: A.Num) -> str:
    if n.is_int:
        return str(int(n.value))
    v = float(n.value)
    if v == int(v) and abs(v) < 1e16:
        return "%.1f" % v
    return repr(v)


def _fmt_params(params) -> str:
    return ", ".join(p[0] + (": " + p[1] if p[1] else "") for p in params)


def _prec(e: A.Node) -> int:
    if isinstance(e, (A.IfExpr, A.Lambda)):
        return 1
    if isinstance(e, A.BinOp):
        if e.op in ("||", "&&"):
            return 2 if e.op == "||" else 3
        if e.op in ("==", "!=", "<", ">", "<=", ">=", "in"):
            return 4
        if e.op in ("+", "-"):
            return 5
        return 6
    if isinstance(e, A.UnOp):
        return 7
    return 8


def _expr(e: A.Node, level: int, min_prec: int = 1, flat: bool = False) -> str:
    s = _expr_raw(e, level, flat)
    if _prec(e) < min_prec:
        return "(" + s + ")"
    return s


def _literal(e: A.Node, level: int, flat: bool, one: str, build_multi) -> str:
    if flat or len(one) <= MAX_ONELINE:
        return one
    return build_multi()


def _expr_raw(e: A.Node, level: int, flat: bool) -> str:
    if isinstance(e, A.Num):
        return _fmt_num(e)
    if isinstance(e, A.Str):
        return _fmt_str(e.value)
    if isinstance(e, A.Bool):
        return "true" if e.value else "false"
    if isinstance(e, A.Null):
        return "null"
    if isinstance(e, A.Name):
        return e.id
    if isinstance(e, A.BinOp):
        l = _expr(e.left, level, _prec(e), flat)
        r = _expr(e.right, level, _prec(e) + 1, flat)
        return f"{l} {e.op} {r}"
    if isinstance(e, A.UnOp):
        return e.op + _expr(e.expr, level, 7, flat)
    if isinstance(e, A.Call):
        args = ", ".join(_expr(a, level, 1, flat) for a in e.args)
        return _expr(e.fn, level, 8, flat) + "(" + args + ")"
    if isinstance(e, A.Index):
        return _expr(e.obj, level, 8, flat) + "[" + _expr(e.index, level, 1, flat) + "]"
    if isinstance(e, A.Field):
        return _expr(e.obj, level, 8, flat) + "." + e.name
    if isinstance(e, A.Lambda):
        return f"({_fmt_params(e.params)}) => " + _expr(e.body, level, 1, flat)
    if isinstance(e, A.IfExpr):
        c = _expr(e.cond, level, 2, flat)
        t = _expr(e.then, level, 1, flat)
        o = _expr(e.other, level, 1, flat)
        return f"{c} ? {t} : {o}"
    if isinstance(e, A.ListLit):
        def one() -> str:
            return "[" + ", ".join(_expr(x, level, 1, True) for x in e.items) + "]"

        def multi() -> str:
            ind = _pad(level + 1)
            rows = [ind + _expr(x, level + 1, 1, False) + "," for x in e.items]
            if rows:
                rows[-1] = rows[-1][:-1]
            return "[\n" + "\n".join(rows) + "\n" + _pad(level) + "]" if rows else "[]"

        return _literal(e, level, flat, one(), multi)
    if isinstance(e, A.MapLit):
        def one() -> str:
            return "{" + ", ".join(
                _expr(k, level, 1, True) + ": " + _expr(v, level, 1, True)
                for k, v in e.pairs
            ) + "}"

        def multi() -> str:
            ind = _pad(level + 1)
            rows = [
                ind + _expr(k, level + 1, 1, False) + ": " + _expr(v, level + 1, 1, False) + ","
                for k, v in e.pairs
            ]
            if rows:
                rows[-1] = rows[-1][:-1]
            return "{\n" + "\n".join(rows) + "\n" + _pad(level) + "}" if rows else "{}"

        return _literal(e, level, flat, one(), multi)
    if isinstance(e, A.RecLit):
        def one() -> str:
            parts = []
            for k, v in e.pairs:
                if isinstance(v, A.Name) and v.id == k:
                    parts.append(k)
                else:
                    parts.append(k + ": " + _expr(v, level, 1, True))
            return e.name + "{" + ", ".join(parts) + "}"

        def multi() -> str:
            ind = _pad(level + 1)
            rows = []
            for k, v in e.pairs:
                if isinstance(v, A.Name) and v.id == k:
                    rows.append(ind + k + ",")
                else:
                    rows.append(ind + k + ": " + _expr(v, level + 1, 1, False) + ",")
            if rows:
                rows[-1] = rows[-1][:-1]
            return e.name + "{\n" + "\n".join(rows) + "\n" + _pad(level) + "}"

        return _literal(e, level, flat, one(), multi)
    raise TypeError(f"cannot format node {e!r}")


def _stmt_lines(s: A.Node, level: int) -> List[str]:
    pad = _pad(level)
    if isinstance(s, A.Assign):
        lhs = s.name + "".join(f"[{_expr(ix, level)}]" for ix in s.indices)
        val = _expr(s.value, level)
        return (pad + lhs + " = " + val).split("\n")
    if isinstance(s, A.Return):
        if s.value is not None:
            return (pad + "return " + _expr(s.value, level)).split("\n")
        return [pad + "return"]
    if isinstance(s, A.Break):
        return [pad + "break"]
    if isinstance(s, A.Continue):
        return [pad + "continue"]
    if isinstance(s, A.MultiAssign):
        lhs = ", ".join(s.names)
        val = _expr(s.value, level)
        return (pad + lhs + " = " + val).split("\n")
    if isinstance(s, A.While):
        lines = [pad + "~ " + _expr(s.cond, level) + " {"]
        for b in s.body:
            lines.extend(_stmt_lines(b, level + 1))
        lines.append(pad + "}")
        return lines
    if isinstance(s, A.ForEach):
        lines = [pad + f"V {s.var} " + _expr(s.iterable, level) + " {"]
        for b in s.body:
            lines.extend(_stmt_lines(b, level + 1))
        lines.append(pad + "}")
        return lines
    if isinstance(s, A.IfStmt):
        lines = [pad + "T " + _expr(s.cond, level) + " {"]
        for b in s.then:
            lines.extend(_stmt_lines(b, level + 1))
        if s.other is None:
            lines.append(pad + "}")
            return lines
        lines.append(pad + "} : {")
        for b in s.other:
            lines.extend(_stmt_lines(b, level + 1))
        lines.append(pad + "}")
        return lines
    if isinstance(s, _EXPR_NODES):
        return (pad + _expr(s, level)).split("\n")
    raise TypeError(f"cannot format stmt {s!r}")


def _fn_lines(d: A.FnDef) -> List[str]:
    head = f"F {d.name}({_fmt_params(d.params)})"
    if d.ret:
        head += " " + d.ret
    body = d.body
    if len(body) == 1 and isinstance(body[0], _EXPR_NODES):
        one = head + " = " + _expr(body[0], 0, 1, True)
        if len(one) <= MAX_ONELINE:
            return [one]
    lines = [head + " {"]
    for s in body:
        lines.extend(_stmt_lines(s, 1))
    lines.append("}")
    return lines


def _rec_line(d: A.RecDef) -> str:
    fields = ", ".join(f[0] + (": " + f[1] if f[1] else "") for f in d.fields)
    return f"R {d.name}{{{fields}}}"


def fmt_source(src: str) -> str:
    """Format FT source. Raises on parse errors."""
    prog = parse(src)
    parts: List[str] = []
    script_lines: List[str] = []
    for d in prog.decls:
        if isinstance(d, A.FnDef):
            if d.script:
                # top-level script: keep bare statements (no forced F main wrap)
                for s in d.body:
                    script_lines.extend(_stmt_lines(s, 0))
            else:
                parts.append("\n".join(_fn_lines(d)))
        elif isinstance(d, A.RecDef):
            parts.append(_rec_line(d))
        elif isinstance(d, A.Import):
            parts.append("I " + _fmt_str(d.path))
        else:
            raise TypeError(f"cannot format decl {d!r}")
    if script_lines:
        parts.append("\n".join(script_lines))
    return "\n\n".join(parts) + ("\n" if parts else "")


def fmt_file(path: str, write: bool = False) -> str:
    """Format a file; with write=True rewrite it in place when it changes."""
    from pathlib import Path
    p = Path(path)
    src = p.read_text(encoding="utf-8")
    out = fmt_source(src)
    if write and out != src:
        p.write_text(out, encoding="utf-8")
    return out
