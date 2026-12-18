"""Multi-value returns / destructuring tests: a,b=f() plus record fields."""
from ft.api import run
from ft.errors import FTError
from ft.fmt import fmt_source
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


def test_multi_from_list():
    out = run_capture("F pair()=[3,4]\nF main(){a,b=pair() O(a) O(b)}")
    assert "3\n4" in out


def test_multi_three():
    out = run_capture("F f()=[1,2,3]\nF main(){a,b,c=f() O(a+b+c)}")
    assert "6" in out


def test_multi_tuple_rhs():
    out = run_capture("F main(){a,b=1,2 O(a) O(b)}")
    assert "1\n2" in out


def test_multi_swap():
    out = run_capture("F main(){a=1 b=2 a,b=b,a O(a) O(b)}")
    assert "2\n1" in out


def test_multi_in_loop():
    out = run_capture(
        "F main(){t=0 V p [[1,2],[3,4],[5,6]]{a,b=p t=t+a*b} O(t)}")
    assert "44" in out


def test_multi_overwrite():
    out = run_capture("F main(){a=9 b=9 a,b=[1,2] O(a) O(b)}")
    assert "1\n2" in out


def test_multi_too_few_errors():
    try:
        run("F main(){a,b=[1]}")
    except FTError as e:
        assert "index" in e.message
    else:
        raise AssertionError("expected FTError")


def test_multi_non_list_errors():
    try:
        run("F main(){a,b=5}")
    except FTError as e:
        assert "index" in e.message
    else:
        raise AssertionError("expected FTError")


def test_multi_last_stmt_returns_null():
    out = run_capture("F f(){a,b=[1,2]}F main(){O(f())}")
    assert "null" in out


def test_record_single_assign_fields():
    out = run_capture(
        "R Pt{x,y}\nF mk()=Pt{x:1,y:2}\nF main(){p=mk() O(p.x+p.y)}")
    assert "3" in out


def test_list_single_assign_fields():
    out = run_capture("F pair()=[3,4]\nF main(){p=pair() O(p[0]*p[1])}")
    assert "12" in out


def test_multi_fmt_roundtrip():
    src = "F pair()=[3,4]\nF main(){a,b=pair() O(a) O(b)}"
    out = fmt_source(src)
    assert "a, b = pair()" in out
    assert fmt_source(out) == out
    assert "3\n4" in run_capture(out)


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


def test_multi_js_parity():
    cases = [
        ("F pair()=[3,4]\nF main(){a,b=pair() O(a) O(b)}", "3\n4"),
        ("F main(){a,b=1,2 O(a*b)}", "2"),
        ("F main(){a=1 b=2 a,b=b,a O(a) O(b)}", "2\n1"),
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
