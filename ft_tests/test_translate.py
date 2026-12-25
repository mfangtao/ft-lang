"""Tests for `ft translate` (heuristic Python → FT) and the 5 translate samples."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ft.parser import parse
from ft.translate import TranslateError, translate_source

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "ft_bench" / "translate"
PY = sys.executable


def ft_cli(*args, cwd=None):
    return subprocess.run(
        [PY, "-m", "ft", *args],
        capture_output=True, text=True, cwd=str(cwd or ROOT), encoding="utf-8",
    )


def parses(ft_src: str) -> bool:
    try:
        parse(ft_src)
        return True
    except Exception:
        return False


# ---- construct-level translation -------------------------------------------

def test_tr_def_return_single_expr():
    out = translate_source("def f(x):\n    return x * 2\n")
    assert "F f(x)=(x*2)" in out or "F f(x)=(x*2)" in out.replace(" ", "")
    assert parses(out)


def test_tr_def_block_with_return():
    out = translate_source("def f(x):\n    y = x + 1\n    return y\n")
    assert "F f(x){" in out
    assert "return y" in out
    assert parses(out)


def test_tr_if_else():
    out = translate_source(
        "def f(x):\n    if x > 0:\n        return 1\n    else:\n        return 2\n")
    assert "T (" in out
    assert "}{" not in out.replace("}:{", "")  # else always carries `:`
    assert "}:{ " not in out  # no `T c{...}{...}` form
    assert parses(out)


def test_tr_elif_chain():
    out = translate_source(
        "def f(x):\n    if x < 0:\n        return 1\n    elif x == 0:\n"
        "        return 2\n    else:\n        return 3\n")
    assert out.count("T ") == 2  # nested T, no elif keyword
    assert "elif" not in out
    assert parses(out)


def test_tr_for_range_while():
    out = translate_source(
        "def f(n):\n    t = 0\n    for i in range(n):\n        t += i\n"
        "    while t > 10:\n        t -= 1\n    return t\n")
    assert "V i Rg(n){" in out
    assert "~(" in out
    assert "t+=i" in out.replace(" ", "")
    assert parses(out)


def test_tr_for_two_arg_range():
    # Rg(a,b) is two-arg (Python range(a,b) -> [a..b))
    out = translate_source("def f(n):\n    for i in range(1, n + 1):\n        pass\n")
    assert "Rg(1," in out
    assert "Sl(Rg(" not in out
    assert parses(out)


def test_tr_print_and_multi_print():
    out = translate_source("print(1)\nprint(1, 2)\n")
    assert "O(1)" in out
    assert 'O(Fmt("{} {}",1,2))' in out
    assert parses(out)


def test_tr_multi_assign_and_index():
    out = translate_source("a, b = 1, 2\nxs = [1, 2]\nxs[0] = 9\n")
    assert "a,b=[1,2]" in out.replace(" ", "")
    assert "xs[0]=9" in out.replace(" ", "")
    assert parses(out)


def test_tr_ternary_and_bool_ops():
    out = translate_source("y = 1 if a and b else 2\n")
    assert "?1:2" in out.replace(" ", "")
    assert "&&" in out
    assert parses(out)


def test_tr_floor_and_true_div():
    out = translate_source("x = a // b\ny = a / b\n")
    assert "(a/b)" in out.replace(" ", "")  # Python // → FT floor-div /
    assert "Fv(a)/Fv(b)" in out.replace(" ", "")  # Python / → true division
    assert parses(out)


def test_tr_string_escapes_and_no_sci():
    out = translate_source('s = "a\\"b\\\\c"\nx = 1e-05\n')
    assert "1e-05" not in out  # FT lexer has no scientific notation
    assert parses(out)


def test_tr_fstring():
    out = translate_source('s = f"a{x}b"\n')
    assert "Fmt(" in out
    assert parses(out)


def test_tr_listcomp_to_map():
    out = translate_source("ys = [w.upper() for w in ws]\n")
    assert "map(" in out
    assert "Upr(" in out
    assert parses(out)


def test_tr_method_short_names_unshadowable():
    # `upper = w.upper()` must call the builtin even when `upper` is assigned
    out = translate_source("upper = w.upper()\n")
    assert "Upr(w)" in out
    assert parses(out)


def test_tr_main_guard_stripped():
    out = translate_source(
        "def main():\n    print(1)\n\nif __name__ == '__main__':\n    main()\n")
    assert "__name__" not in out
    assert "F main(" in out
    assert parses(out)


def test_tr_top_level_implicit_main():
    out = translate_source("x = 1\nprint(x)\n")
    assert "F main(" not in out  # implicit main from top-level stmts
    assert parses(out)


def test_tr_unsupported_dropped_not_fatal():
    out = translate_source("class C:\n    pass\ntry:\n    x = 1\nexcept Exception:\n    pass\n")
    assert "// py-drop:" in out
    assert parses(out)


def test_tr_python_syntax_error():
    try:
        translate_source("def f(:\n")
    except TranslateError as e:
        assert "syntax" in str(e).lower()
    else:
        raise AssertionError("expected TranslateError")


def test_tr_python_map_filter_arg_order():
    # Python map(fn, xs) / filter(fn, xs); FT map(xs, fn) / filter(xs, fn).
    out = translate_source("ys = map(lambda n: n * 2, xs)\nzs = filter(lambda n: n > 0, xs)\n")
    assert "map(xs," in out.replace(" ", "")
    assert "filter(xs," in out.replace(" ", "")
    assert parses(out)


def test_tr_python_map_multi_iterable_dropped():
    out = translate_source("ys = map(lambda a, b: a + b, xs, zs)\n")
    assert "py-drop count: 1" in out
    assert "ys=[]" in out.replace(" ", "")
    assert parses(out)


# ---- the 5 samples: must at least `ft parse` -------------------------------

def _sample_names():
    return ["s1.py", "s2.py", "s3.py", "s4.py", "s5.py"]


def test_samples_translate_parse_rate():
    """Acceptance: all 5 samples translate to FT that `ft parse` accepts."""
    ok = 0
    for name in _sample_names():
        src = (SAMPLES / name).read_text(encoding="utf-8")
        out = translate_source(src)
        assert parses(out), f"{name} did not parse:\n{out}"
        ok += 1
    assert ok == 5, f"parse rate {ok}/5"


def test_samples_checked_in_ft_up_to_date():
    """The committed sN.ft files are exactly what `ft translate` emits today."""
    for name in _sample_names():
        src = (SAMPLES / name).read_text(encoding="utf-8")
        want = translate_source(src)
        got = (SAMPLES / name.replace(".py", ".ft")).read_text(encoding="utf-8")
        assert got == want, f"{name}: checked-in .ft is stale"


def test_samples_cli_output_file(tmp_path):
    r = ft_cli("translate", str(SAMPLES / "s1.py"), "-o", str(tmp_path / "s1.ft"))
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_path / "s1.ft").is_file()
    assert "translated" in r.stdout
    assert parses((tmp_path / "s1.ft").read_text(encoding="utf-8"))


def test_samples_cli_stdout_default():
    r = ft_cli("translate", str(SAMPLES / "s2.py"))
    assert r.returncode == 0, r.stderr
    assert parses(r.stdout)


def test_samples_run_output_matches_python():
    """All 5 translated programs run and match Python stdout byte for byte."""
    import contextlib
    import io
    from ft.api import run
    for name in _sample_names():
        py_src = (SAMPLES / name).read_text(encoding="utf-8")
        want = subprocess.run([PY, str(SAMPLES / name)], capture_output=True,
                              text=True, encoding="utf-8").stdout.strip()
        ft_src = translate_source(py_src)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            run(ft_src)
        got = buf.getvalue().strip()
        assert got == want, f"{name}: FT\n{got}\n!= Python\n{want}"


def test_translate_missing_file():
    r = ft_cli("translate", "no_such_file_xyz.py")
    assert r.returncode == 1
    assert "no such file" in r.stderr


if __name__ == "__main__":
    import sys as _sys
    _sys.path.insert(0, str(ROOT))
    fns = [v for k, v in sorted(globals().items())
           if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            if fn.__code__.co_argcount:
                import tempfile
                from pathlib import Path as _P
                with tempfile.TemporaryDirectory() as d:
                    fn(_P(d))
            else:
                fn()
            print(f"ok   {fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"fail {fn.__name__}: {e}")
    print(f"{len(fns) - failed} passed, {failed} failed")
    raise SystemExit(1 if failed else 0)
