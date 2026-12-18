"""Fmt builtin tests: positional/1-indexed placeholders, escapes, errors, parity."""
from ft.api import run
from ft.errors import FTError
import contextlib
import io
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


def test_fmt_auto_positional():
    out = run_capture('F main(){O(Fmt("a={} b={}",1,2))}')
    assert "a=1 b=2" in out


def test_fmt_1_indexed():
    out = run_capture('F main(){x=9 O(Fmt("a:{1}",x))}')
    assert "a:9" in out


def test_fmt_explicit_index():
    out = run_capture('F main(){O(Fmt("{2} then {1} then {}",5,6,7))}')
    assert "6 then 5 then 7" in out


def test_fmt_escapes():
    out = run_capture('F main(){O(Fmt("{{}} = {}",5))}')
    assert "{} = 5" in out


def test_fmt_values_and_types():
    out = run_capture('F main(){O(Fmt("{} {} {} {}",1,2.5,"s",true)) O(Fmt("{}",[1,2]))}')
    assert "1 2.5 s true" in out
    assert "[1,2]" in out


def test_fmt_no_args():
    out = run_capture('F main(){O(Fmt("plain"))}')
    assert "plain" in out


def test_fmt_not_enough_args():
    try:
        run('F main(){O(Fmt("{} {} {}",1,2))}')
    except FTError as e:
        assert "Fmt" in e.message
    else:
        raise AssertionError("expected FTError")


def test_fmt_bad_placeholder():
    try:
        run('F main(){O(Fmt("{x}",1))}')
    except FTError as e:
        assert "Fmt" in e.message
    else:
        raise AssertionError("expected FTError")


def test_fmt_index_zero_rejected():
    try:
        run('F main(){O(Fmt("{0}",1))}')
    except FTError as e:
        assert "Fmt" in e.message
    else:
        raise AssertionError("expected FTError")


def test_fmt_unmatched_braces():
    for src in ('F main(){O(Fmt("{",1))}', 'F main(){O(Fmt("}",1))}'):
        try:
            run(src)
        except FTError as e:
            assert "Fmt" in e.message
        else:
            raise AssertionError("expected FTError for " + src)


def test_fmt_builtin_registered():
    from ft.builtins import BUILTINS, BUILTIN_ARITY
    assert "Fmt" in BUILTINS
    assert BUILTIN_ARITY["Fmt"] == (1, None)
    assert set(BUILTINS) == set(BUILTIN_ARITY)


# ---- JS parity ----

def _run_js(src: str):
    from ft.codegen_js import emit_js
    import tempfile
    js = emit_js(src)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.js"
        p.write_text(js, encoding="utf-8")
        r = subprocess.run(["node", str(p)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        return r.stdout


def test_fmt_js_parity():
    cases = [
        ('F main(){O(Fmt("a={} b={}",1,2))}', "a=1 b=2"),
        ('F main(){O(Fmt("{2} then {1} then {}",5,6,7))}', "6 then 5 then 7"),
        ('F main(){O(Fmt("{{}} = {}",5))}', "{} = 5"),
        ('F main(){O(Fmt("{} {} {} {}",1,2.5,"s",true))}', "1 2.5 s true"),
    ]
    for src, expect in cases:
        out = _run_js(src)
        assert expect in out, (src, out)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(ROOT))
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
