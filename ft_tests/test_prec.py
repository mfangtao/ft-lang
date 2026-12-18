"""PREC.md audit: fmt parenthesization round-trips tricky expressions."""
from dataclasses import fields, is_dataclass
from ft.ast import Call, Name, Num
from ft.fmt import fmt_source
from ft.parser import parse


def _norm(n):
    if is_dataclass(n) and not isinstance(n, type):
        kw = {}
        for f in fields(n):
            v = getattr(n, f.name)
            kw[f.name] = 0 if f.name in ("line", "col") else _norm(v)
        return type(n)(**kw)
    if isinstance(n, list):
        return [_norm(x) for x in n]
    if isinstance(n, tuple):
        return tuple(_norm(x) for x in n)
    return n


def fmt_expr(src: str) -> str:
    """Canonical fmt of one expression inside `F main()=expr`."""
    out = fmt_source("F main()=" + src)
    assert " = " in out, out
    return out.split(" = ", 1)[1].strip()


def roundtrip(src: str) -> str:
    out = fmt_expr(src)
    a = parse("F main()=" + src)
    b = parse("F main()=" + out)
    assert _norm(a) == _norm(b), f"AST changed:\n{src}\n-> {out}"
    assert fmt_expr(out) == out, f"not idempotent: {out}"
    return out


# ---- the 12 PREC.md audit examples ----

AUDIT = [
    ("a-(b-c)", "a - (b - c)"),
    ("a-b-c", "a - b - c"),
    ("(a+b)*c", "(a + b) * c"),
    ("a+b*c", "a + b * c"),
    ("!(a&&b)", "!(a && b)"),
    ("(a?b:c)?d:e", "(a ? b : c) ? d : e"),
    ("a?b:c?d:e", "a ? b : c ? d : e"),
    ("a||(b?c:d)", "a || (b ? c : d)"),
    ("((x)=>x)(3)", "((x) => x)(3)"),
    ("a==(b==c)", "a == (b == c)"),
    ("(a?b:c)+d", "(a ? b : c) + d"),
    ("-(a+b)", "-(a + b)"),
]


def test_audit_examples():
    for src, want in AUDIT:
        got = roundtrip(src)
        assert got == want, f"{src}: fmt gave {got!r}, want {want!r}"


def test_no_extra_parens():
    # minimal parens: these need none
    for src in ("a-b-c", "a+b*c", "a?b:c?d:e", "!a==b", "a&&b||c",
                "a<b<c", "-a+b", "(x)=>x+1", "a*b/c"):
        out = roundtrip(src)
        assert "(" not in out or "=>" in out, f"{src} -> {out}"


def test_needed_parens_kept():
    for src in ("a-(b-c)", "a/(b/c)", "a-(b+c)",
                "!(a||b)", "(a?b:c)?d:e"):
        out = roundtrip(src)
        assert "(" in out, f"{src} -> {out}"


def test_tricky_deep():
    roundtrip("(a+b)*(c-d)")
    roundtrip("f((a?b:c),d)")
    roundtrip("((x)=>x?1:0)(1)")
    roundtrip("- -a")
    roundtrip("a- -b")
    roundtrip("(a<b)==(c<d)")


def test_semantics_unchanged():
    from ft.api import run
    import contextlib
    import io

    def cap(src):
        b = io.StringIO()
        with contextlib.redirect_stdout(b):
            run("F main(){" + src + "}")
        return b.getvalue()

    assert cap("a=8 b=3 c=2 O(a-(b-c))") == cap("a=8 b=3 c=2 O(" + fmt_expr("a-(b-c)") + ")")
    assert cap("a=8 b=3 c=2 O((a+b)*c)") == cap("a=8 b=3 c=2 O(" + fmt_expr("(a+b)*c") + ")")


def test_lambda_and_call_shapes():
    assert fmt_expr("Mp(xs,(x)=>x*2)") == "Mp(xs, (x) => x * 2)"
    assert roundtrip("Mp(xs,(x)=>x*2)") == "Mp(xs, (x) => x * 2)"
    assert fmt_expr("xs[i+1]") == "xs[i + 1]"
    assert fmt_expr("Pt{x:1,y:2}.x") == "Pt{x: 1, y: 2}.x"


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
