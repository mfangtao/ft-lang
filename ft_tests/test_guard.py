"""Guard(expr, fallback) tests: div0/assert/undefined/index caught; JS parity."""
from ft.api import run
from ft.errors import FTError
from ft.checker import check_source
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


def test_guard_div0():
    out = run_capture("F main(){O(Guard(1/0,42))}")
    assert "42" in out


def test_guard_assert():
    out = run_capture('F main(){O(Guard(Assert(1==2,"boom"),0))}')
    assert "0" in out


def test_guard_undefined_name():
    out = run_capture("F main(){O(Guard(zzz,0))}")
    assert "0" in out


def test_guard_index_error():
    out = run_capture("F main(){xs=[1,2] O(Guard(xs[9],0)) O(Guard(xs[\"k\"],0))}")
    assert "0\n0" in out


def test_guard_ok_passthrough():
    out = run_capture("F main(){O(Guard(3+4,0)) O(Guard(fib(3),0))}F fib(n)=n<2?n:fib(n-1)+fib(n-2)")
    assert "7" in out
    assert "2" in out


def test_guard_nested_and_side_effect_free():
    out = run_capture("F main(){O(Guard(Guard(1/0,1/0),7))}")
    assert "7" in out


def test_guard_error_inside_call():
    out = run_capture("F bad(n)=10/n\nF main(){O(Guard(bad(0),-1)) O(Guard(bad(5),-1))}")
    assert "-1" in out
    assert "2" in out


def test_guard_in_expression():
    out = run_capture("F main(){x=Guard(1/0,8)+1 O(x)}")
    assert "9" in out


def test_guard_sys_exit_not_caught():
    try:
        run("F main(){O(Guard(Exit(3),0))}")
    except SystemExit as e:
        assert e.code == 3
    else:
        raise AssertionError("expected SystemExit")


def test_guard_fallback_error_propagates():
    try:
        run("F main(){O(Guard(1/0,1/0))}")
    except FTError as e:
        assert "div0" in e.message
    else:
        raise AssertionError("expected FTError")


def test_guard_checker_sees_fallback():
    diags = check_source("F main(){O(Guard(1,unknown_name))}")
    assert any("unknown_name" in d.message for d in diags)


# ---- JS parity (div0 / assert / undefined; JS has no index throws) ----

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


def test_guard_js_parity():
    cases = [
        ("F main(){O(Guard(1/0,42))}", "42"),
        ('F main(){O(Guard(Assert(1==2,"boom"),0))}', "0"),
        ("F main(){O(Guard(zzz,0))}", "0"),
        ("F main(){O(Guard(3+4,0))}", "7"),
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
