"""G1 items 151/152 — `return` early exit and T-statement tail values.

Covers:
  151. `return e` / bare `return` as a statement inside F bodies and loops
  152. `F f(){T c{1}:{2}}` returns the taken branch's last expression
       (non-tail T still discards branch values)

Parity checks run on VM always, JS when node exists, C when a compiler exists.
"""
from ft.api import run
from ft.errors import FTError
import contextlib
import io
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# backend helpers (parity; skip cleanly when node / C compiler absent)
# ---------------------------------------------------------------------------

def _run_js(src: str):
    from ft.codegen_js import emit_js
    js = emit_js(src)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.js"
        p.write_text(js, encoding="utf-8")
        r = subprocess.run(["node", str(p)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        return r.stdout


def _run_native(src: str):
    from ft.codegen_c import emit_c, find_c_compiler, compile_c_to_exe
    comp = find_c_compiler()
    if not comp:
        return None
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        c_path, exe_path = d / "t.c", d / "t.exe"
        c_path.write_text(emit_c(src), encoding="utf-8")
        ok, cmd, out = compile_c_to_exe(str(c_path), str(exe_path), comp)
        assert ok, f"compile failed: {cmd}\n{out}"
        r = subprocess.run([str(exe_path)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        return r.stdout


def _parity(src: str, expect: str):
    out = run_capture(src)
    assert expect in out, ("vm", src, out)
    js_out = _run_js(src)
    assert expect in js_out, ("js", src, js_out)
    nat = _run_native(src)
    if nat is not None:
        assert expect in nat, ("c", src, nat)


# ===========================================================================
# 151. return
# ===========================================================================

def test_return_with_value():
    out = run_capture("F f(){return 42}\nF main(){O(f())}")
    assert out.strip() == "42"


def test_bare_return_null():
    out = run_capture("F f(){return}\nF main(){O(f())}")
    assert out.strip() == "null"


def test_early_return_skips_tail():
    out = run_capture('F f(){T 1{return 7} O("no") 3}\nF main(){O(f())}')
    assert out.split() == ["7"]


def test_return_in_while():
    out = run_capture(
        "F f(){i=0 ~i<10{i=i+1 T i==4{return i}} 0}\nF main(){O(f())}")
    assert out.strip() == "4"


def test_return_in_for():
    out = run_capture(
        "F f(){V x [1,2,3,4]{T x==3{return x}} 0}\nF main(){O(f())}")
    assert out.strip() == "3"


def test_return_in_if_branches():
    out = run_capture(
        "F f(){T 1{return 1}:{return 2}}\nF g(){T 0{return 1}:{return 2}}\n"
        "F main(){O(f()) O(g())}")
    assert out.split() == ["1", "2"]


def test_return_in_if_block_else():
    out = run_capture(
        'F f(){T 0{O("a")}:{return 5}}\nF main(){O(f())}')
    assert out.strip() == "5"


def test_return_in_nested_loops():
    out = run_capture(
        "F f(){V x [1,2]{V y [1,2]{T y==2{return x*10+y}}} 0}\nF main(){O(f())}")
    assert out.strip() == "12"


def test_return_breaks_function_not_loop():
    # return exits f entirely — the loop's post-return code never runs
    out = run_capture(
        'F f(){V x [1,2,3]{T x==2{return "out"} O("iter")}}\nF main(){O(f())}')
    assert out.split() == ["iter", "out"]


def test_bare_return_in_loop():
    out = run_capture(
        'F f(){s=0 V x [1,2,3]{T x==2{return} s=s+x} s}\nF main(){O(f())}')
    assert out.strip() == "null"


def test_last_expr_still_works():
    out = run_capture("F f(){1 2 3}\nF main(){O(f())}")
    assert out.strip() == "3"


def test_return_then_dead_tail():
    out = run_capture('F f(){return 9 O("dead") 1}\nF main(){O(f())}')
    assert out.split() == ["9"]


def test_return_top_level_script():
    out = run_capture('O("a")\nT 1{return 8}\nO("no")')
    assert out.split() == ["a"]


def test_return_expr_same_line_only():
    # `return` then a newline starts a new statement (bare return wins)
    out = run_capture("F f(){return\n1}\nF main(){O(f())}")
    assert out.strip() == "null"


def test_return_in_guard_thunk_still_ok():
    out = run_capture("F f(){return Guard(1/0,5)}\nF main(){O(f())}")
    assert out.strip() == "5"


def test_parity_return():
    _parity("F f(){T 1{return 7} 3}\nF main(){O(f())}", "7")
    _parity("F f(){i=0 ~i<10{i=i+1 T i==4{return i}} 0}\nF main(){O(f())}", "4")
    _parity("F f(){V x [1,2,3,4]{T x==3{return x}} 0}\nF main(){O(f())}", "3")
    _parity("F f(){T 1{return 1}:{return 2}}\nF main(){O(f())}", "1")
    _parity("F f(){return}\nF main(){O(f())}", "null")
    _parity("F f(){return 42}\nF main(){O(f())}", "42")


# ===========================================================================
# 152. T-statement as function tail
# ===========================================================================

def test_t_tail_taken_branch():
    out = run_capture("F f(){T 1{1}:{2}}\nF g(){T 0{1}:{2}}\nF main(){O(f()) O(g())}")
    assert out.split() == ["1", "2"]


def test_t_tail_no_else():
    out = run_capture("F f(){T 1{1}}\nF g(){T 0{1}}\nF main(){O(f()) O(g())}")
    assert out.split() == ["1", "null"]


def test_t_tail_non_tail_discards():
    out = run_capture("F f(){T 1{1}:{2} 9}\nF main(){O(f())}")
    assert out.strip() == "9"


def test_t_tail_nested():
    out = run_capture("F f(){T 1{T 0{1}:{2}}:{3}}\nF main(){O(f())}")
    assert out.strip() == "2"


def test_t_tail_branch_assigns():
    out = run_capture("F f(){T 1{x=5 x}:{y=6 y}}\nF main(){O(f())}")
    assert out.strip() == "5"


def test_t_tail_empty_branch():
    out = run_capture("F f(){T 1{}:{2}}\nF g(){T 0{1}:{}}\nF main(){O(f()) O(g())}")
    assert out.split() == ["null", "null"]


def test_t_tail_with_return():
    out = run_capture("F f(){T 1{return 4}:{2}}\nF main(){O(f())}")
    assert out.strip() == "4"


def test_t_tail_stmt_then_value():
    # branch tail that is a call: its return value is the function value
    out = run_capture("F f(){T 1{O(\"x\")}:{O(\"y\")}}\nF main(){O(f())}")
    assert out.split() == ["x", "null"]


def test_t_non_tail_in_loop_still_discards():
    out = run_capture("F f(){n=0 V x [1,2]{T x>0{99} n=n+1} n}\nF main(){O(f())}")
    assert out.strip() == "2"


def test_parity_t_tail():
    _parity("F f(){T 1{1}:{2}}\nF main(){O(f())}", "1")
    _parity("F f(){T 0{1}:{2}}\nF main(){O(f())}", "2")
    _parity("F f(){T 1{1}}\nF main(){O(f())}", "1")
    _parity("F f(){T 0{1}}\nF main(){O(f())}", "null")
    _parity("F f(){T 1{x=5 x}:{y=6 y}}\nF main(){O(f())}", "5")
    _parity("F f(){T 1{T 0{1}:{2}}:{3}}\nF main(){O(f())}", "2")


# ===========================================================================

if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
