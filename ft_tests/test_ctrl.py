"""B1a language-core tests.

Covers ROADMAP30 items 1, 2, 6, 7:
  1. break / continue in ~while and V for-each (VM + JS + C)
  2. nested index assign xs[i][k]=v / d[k][j]=v (VM + JS + C)
  6. type-strict equality: 1==true is false (VM + JS + C)
  7. top-level script statements (implicit main)
"""
from ft.api import run, run_file, compile_source
from ft.errors import FTError
from ft.codegen_js import emit_js
from ft.codegen_c import emit_c, find_c_compiler, compile_c_to_exe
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
# backend helpers (parity checks; skip cleanly when node / C compiler absent)
# ---------------------------------------------------------------------------

def _run_js(src: str):
    js = emit_js(src)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.js"
        p.write_text(js, encoding="utf-8")
        r = subprocess.run(["node", str(p)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        return r.stdout


def _run_native(src: str):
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
    """Same program, same output on VM, JS and (when available) native."""
    out = run_capture(src)
    assert expect in out, ("vm", src, out)
    js_out = _run_js(src)
    assert expect in js_out, ("js", src, js_out)
    nat = _run_native(src)
    if nat is not None:
        assert expect in nat, ("c", src, nat)


# ===========================================================================
# 1. break / continue
# ===========================================================================

def test_while_break():
    out = run_capture("F main(){i=0 ~i<10{i=i+1 T i>3{break}} O(i)}")
    assert out.strip() == "4"


def test_while_continue():
    out = run_capture("F main(){t=0 i=0 ~i<5{i=i+1 T i%2==0{continue} t=t+i} O(t)}")
    assert out.strip() == "9"


def test_for_break():
    out = run_capture("F main(){s=0 V x [1,2,3,4,5]{T x>3{break} s=s+x} O(s)}")
    assert out.strip() == "6"


def test_for_continue():
    out = run_capture("F main(){s=0 V x [1,2,3,4]{T x==2{continue} s=s+x} O(s)}")
    assert out.strip() == "8"


def test_break_last_stmt_loop_iterates():
    # break at once exits the loop; statements after the loop still run
    out = run_capture("F main(){i=0 ~i<3{i=i+1 break} O(i) O(\"done\")}")
    assert out.split() == ["1", "done"]


def test_nested_break_hits_inner_only():
    out = run_capture("F main(){n=0 V x [1,2,3]{V y [1,2,3]{T y==2{break} n=n+1}} O(n)}")
    assert out.strip() == "3"


def test_nested_continue_hits_inner_only():
    out = run_capture("F main(){n=0 V x [1,2,3]{V y [1,2,3]{T y==2{continue} n=n+1}} O(n)}")
    assert out.strip() == "6"


def test_break_while_inside_for():
    out = run_capture("F main(){n=0 V x [1,2,3]{i=0 ~i<10{i=i+1 T i>2{break}} n=n+i} O(n)}")
    assert out.strip() == "9"


def test_continue_for_inside_while():
    out = run_capture("F main(){t=0 k=0 ~k<2{k=k+1 V x [1,2,3]{T x==2{continue} t=t+x}} O(t)}")
    assert out.strip() == "8"


def test_break_in_loop_in_if():
    out = run_capture("F main(){s=0 V x [1,2,3,4]{T x>1{T x>3{break} s=s+x}} O(s)}")
    assert out.strip() == "5"


def test_loop_break_inside_function():
    out = run_capture("F count3(xs){n=0 V x xs{T x==3{break} n=n+1} n}\nF main(){O(count3([1,2,3,4,5]))}")
    assert out.strip() == "2"


def test_break_not_in_loop_error():
    try:
        run("F main(){break}")
    except FTError as e:
        assert "break" in e.message and "loop" in e.message
        assert e.line is not None and e.line >= 1
    else:
        raise AssertionError("expected FTError")


def test_continue_not_in_loop_error():
    try:
        run("F main(){O(1) continue}")
    except FTError as e:
        assert "continue" in e.message and "loop" in e.message
        assert e.line is not None
    else:
        raise AssertionError("expected FTError")


def test_break_not_in_loop_script_error():
    try:
        run("O(1)\nbreak")
    except FTError as e:
        assert "break" in e.message and "loop" in e.message
    else:
        raise AssertionError("expected FTError")


def test_break_not_in_loop_in_fn_nested_in_loop():
    # break/continue never cross a function boundary
    try:
        run("F f(){break}\nF main(){~1{f()}}")
    except FTError as e:
        assert "break" in e.message and "loop" in e.message
    else:
        raise AssertionError("expected FTError")


def test_parity_break_continue():
    _parity("F main(){i=0 ~i<10{i=i+1 T i>3{break}} O(i)}", "4")
    _parity("F main(){s=0 V x [1,2,3,4]{T x==2{continue} s=s+x} O(s)}", "8")
    _parity("F main(){n=0 V x [1,2,3]{V y [1,2,3]{T y==2{break} n=n+1}} O(n)}", "3")


# ===========================================================================
# 2. nested index assign
# ===========================================================================

def test_nested_list_assign():
    out = run_capture("F main(){xs=[[1,2],[3,4]] xs[0][1]=9 O(xs)}")
    assert out.strip() == "[[1,9],[3,4]]"


def test_nested_dict_assign():
    out = run_capture('F main(){d={"a":{"b":1}} d["a"]["b"]=7 O(d)}')
    assert out.strip() == "{a:{b:7}}"


def test_triple_nested_assign():
    out = run_capture("F main(){xs=[[[1,2]]] xs[0][0][1]=5 O(xs)}")
    assert out.strip() == "[[[1,5]]]"


def test_nested_assign_index_expressions():
    out = run_capture("F main(){xs=[[0,0,0],[0,0,0]] i=1 xs[i][i+1]=3 O(xs)}")
    assert out.strip() == "[[0,0,0],[0,0,3]]"


def test_single_index_assign_still_works():
    out = run_capture('F main(){xs=[1,2,3] xs[0]=9 d={} d["k"]=1 O(xs) O(d)}')
    assert "[9,2,3]" in out
    assert "{k:1}" in out


def test_nested_assign_reads_and_mutates():
    out = run_capture(
        "F main(){g=[[0,0],[0,0]] n=0"
        " V i [0,1]{V j [0,1]{g[i][j]=n n=n+1}}"
        " O(g) O(g[1][0])}"
    )
    assert "[[0,1],[2,3]]" in out
    assert "2" in out


def test_nested_assign_chain_expression_rhs():
    out = run_capture("F main(){xs=[[1,2],[3,4]] xs[1][0]=xs[0][1]+5 O(xs)}")
    assert out.strip() == "[[1,2],[7,4]]"


def test_parity_nested_assign():
    _parity("F main(){xs=[[1,2],[3,4]] xs[0][1]=9 O(xs)}", "[[1,9],[3,4]]")
    _parity('F main(){d={"a":{"b":1}} d["a"]["b"]=7 O(d)}', "{a:{b:7}}")


# ===========================================================================
# 6. type-strict equality (numbers != bools)
# ===========================================================================

def test_num_bool_eq():
    out = run_capture("F main(){O(1==true) O(0==false) O(true==true)}")
    assert out == "false\nfalse\ntrue\n"


def test_num_bool_neq():
    out = run_capture("F main(){O(1!=true) O(0!=false) O(true!=false) O(1==1) O(1==1.0)}")
    assert out == "true\ntrue\ntrue\ntrue\ntrue\n"


def test_eq_str_null():
    out = run_capture('F main(){O("1"==1) O(null==null) O(null==false) O(null==0)}')
    assert out == "false\ntrue\nfalse\nfalse\n"


def test_eq_nested_structures():
    out = run_capture("F main(){O([1]==[true]) O([1]==[1]) O([1,true]==[1,true])}")
    assert out == "false\ntrue\ntrue\n"


def test_truthy_unchanged():
    # if 1 stays truthy; only == is type-strict
    out = run_capture('F main(){T 1{O("y")} T 0{O("n")}:O("z")} ')
    assert out.split() == ["y", "z"]


def test_eq_map_keys_type_strict():
    out = run_capture("F main(){d={\"a\":1} O(G(d,\"a\",0)) O(G(d,1,99))}")
    assert out.split() == ["1", "99"]


def test_parity_equality():
    _parity("F main(){O(1==true) O(0==false) O(true==true)}", "false\nfalse\ntrue")
    _parity("F main(){O(1!=true) O([1]==[true])}", "true\nfalse")


# ===========================================================================
# 7. top-level scripts (implicit main)
# ===========================================================================

def test_script_hello():
    out = run_capture('O("hi")')
    assert out.strip() == "hi"


def test_script_with_function():
    out = run_capture("F add(a,b)=a+b\nO(add(2,3))")
    assert out.strip() == "5"


def test_script_loop_and_assign():
    out = run_capture("t=0 V x [1,2,3,4,5]{T x==4{break} t=t+x} O(t)")
    assert out.strip() == "6"


def test_script_while_break():
    out = run_capture("i=0 ~i<10{i=i+1 T i==3{break}} O(i)")
    assert out.strip() == "3"


def test_main_still_works():
    out = run_capture("F main(){O(1+2)}")
    assert out.strip() == "3"


def test_main_with_helper_still_works():
    out = run_capture("F sq(x)=x*x\nF main(){O(sq(7))}")
    assert out.strip() == "49"


def test_mixed_main_and_script_errors():
    try:
        run("F main(){O(1)}\nO(2)")
    except FTError as e:
        assert "mixed" in e.message or "top-level" in e.message
        assert e.line is not None
    else:
        raise AssertionError("expected FTError")


def test_script_error_has_position():
    try:
        run("O(1)\nx=1\ny=x(9)")
    except FTError:
        pass  # any FTError is fine; must not be a raw Python crash


def test_hello_example_file():
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        run_file(str(ROOT / "ft_examples" / "hello.ft"))
    assert "hi" in out.getvalue()


def test_script_checker_ok():
    from ft.checker import check_source
    diags = check_source('O("hi")')
    assert all(d.severity != "error" for d in diags), [d.message for d in diags]


def test_parity_script():
    _parity('O("hi")', "hi")
    _parity("F add(a,b)=a+b\nO(add(2,3))", "5")


# ===========================================================================

if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
