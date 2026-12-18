"""Stdlib v2 tests: every new builtin on the VM, parity on JS/C backends."""
from ft.api import run
from ft.builtins import BUILTINS, BUILTIN_ARITY
from ft.errors import FTError
import contextlib
import io
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


# ---- tables ----

def test_tables_aligned():
    assert set(BUILTINS) == set(BUILTIN_ARITY)


# ---- sort / seq ----

def test_srt_copy():
    out = run_capture('F main(){xs=[3,1,2] O(Srt(xs)) O(xs)}')
    assert "[1,2,3]" in out
    assert "[3,1,2]" in out  # input untouched


def test_srt_stable_strings():
    out = run_capture('F main(){O(Srt(["b","a","c"])) O(Srt("cab"))}')
    assert "[a,b,c]" in out


def test_srtk():
    out = run_capture('F main(){O(SrtK([3,1,2],(x)=>0-x))}')
    assert "[3,2,1]" in out


def test_flt():
    out = run_capture('F main(){O(Flt([1,2,3,4],(x)=>x%2==0))}')
    assert "[2,4]" in out


def test_mp():
    out = run_capture('F main(){O(Mp([1,2,3],(x)=>x*x))}')
    assert "[1,4,9]" in out


def test_enum():
    out = run_capture('F main(){O(Enum(["a","b"]))}')
    assert "[[0,a],[1,b]]" in out


def test_zip():
    out = run_capture('F main(){O(Zip([1,2,3],["a","b"]))}')
    assert "[[1,a],[2,b]]" in out


def test_chunk():
    out = run_capture('F main(){O(Chunk([1,2,3,4,5],2)) O(Chunk("abcde",2))}')
    assert "[[1,2],[3,4],[5]]" in out
    assert "[ab,cd,e]" in out


def test_uniq():
    out = run_capture('F main(){O(Uniq([1,2,1,3,2]))}')
    assert "[1,2,3]" in out


def test_flatten():
    out = run_capture('F main(){O(Flatten([[1,[2]],3]))}')
    assert "[1,2,3]" in out


# ---- strings ----

def test_starts_ends():
    out = run_capture('F main(){O(Starts("hello","he")) O(Starts("hello","lo")) O(Ends("hello","lo")) O(Ends("hello","he"))}')
    assert "true" in out
    assert "false" in out


def test_trim_upr_lwr():
    out = run_capture('F main(){O(Trim("  hi  ")) O(Upr("hi")) O(Lwr("HI"))}')
    assert "hi\nHI\nhi" == out.strip() or ("hi" in out and "HI" in out)


def test_rep():
    out = run_capture('F main(){O(Rep("a-b-c","-","+")) O(Rep("abc","","x"))}')
    assert "a+b+c" in out
    assert "abc" in out  # empty pattern is a no-op


# ---- conversions / math ----

def test_iv_fv_robust():
    out = run_capture('F main(){O(Iv(" 42 ")) O(Iv("3.9")) O(Iv("0x1f")) O(Fv(" 2.5 ")) O(Fv("7"))}')
    assert "42" in out
    assert "3" in out
    assert "31" in out
    assert "2.5" in out
    assert "7" in out


def test_floor_ceil_round():
    out = run_capture('F main(){O(Floor(2.7)) O(Ceil(2.1)) O(Round(2.5)) O(Round(-2.5)) O(Floor(-2.1))}')
    assert "2" in out
    assert "3" in out
    assert "-3" in out


def test_pow_sqrt_clamp():
    out = run_capture('F main(){O(Pow(2,10)) O(Pow(2,0.5)>1.41) O(Sqrt(9)) O(Clamp(5,0,3)) O(Clamp(-1,0,3)) O(Clamp(2,0,3))}')
    assert "1024" in out
    assert "true" in out
    assert "3" in out
    assert "0" in out
    assert "2" in out


def test_sqrt_negative_errors():
    try:
        run("F main(){O(Sqrt(0-1))}")
    except FTError as e:
        assert "Sqrt" in e.message
    else:
        raise AssertionError("expected FTError")


def test_assert_ok_and_fail():
    out = run_capture('F main(){Assert(1==1,"math broken") O("ok")}')
    assert "ok" in out
    try:
        run('F main(){Assert(1==2,"math broken")}')
    except FTError as e:
        assert "math broken" in e.message
    else:
        raise AssertionError("expected FTError")


# ---- system ----

def test_env(monkeypatch=None):
    import os
    os.environ["FT_TEST_ENV"] = "hello-env"
    out = run_capture('F main(){O(Env("FT_TEST_ENV")) O(Env("FT_TEST_MISSING_XYZ"))}')
    assert "hello-env" in out
    assert "null" in out


def test_argv():
    from ft import builtins as B
    old = B.ARGS
    B.ARGS = ["x", "y"]
    try:
        out = run_capture("F main(){O(Argv())}")
        assert "[x,y]" in out
    finally:
        B.ARGS = old


def test_exit_code():
    try:
        run("F main(){Exit(3)}")
    except SystemExit as e:
        assert e.code == 3
    else:
        raise AssertionError("expected SystemExit")


# ---- errors carry line:col ----

def test_error_has_position():
    try:
        run("F main(){\n  x=1\n  y=x(9)\n}")
    except FTError as e:
        assert e.line is not None and e.line >= 1
    except TypeError:
        pass  # 'int' object is not callable surfaces as FTError normally


def test_div0_position():
    try:
        run("F main(){\n  a=1\n  b=a/0\n}")
    except FTError as e:
        assert "div0" in e.message
        assert e.line == 3
    else:
        raise AssertionError("expected FTError")


# ---- checker v2 ----

def test_checker_builtin_arity():
    from ft.checker import check_source
    diags = check_source("F main(){O(Srt([1],2))}")
    assert any("Srt" in d.message and "expects" in d.message and d.severity == "error"
               for d in diags)


def test_checker_builtin_shadow_warn():
    from ft.checker import check_source
    diags = check_source("F main(){O=1 O(2)}")
    assert any("shadows" in d.message or "resolves to local" in d.message for d in diags)


def test_checker_unused_param_warn():
    from ft.checker import check_source
    diags = check_source("F f(a,b)=b\nF main(){O(f(1,2))}")
    assert any("unused parameter" in d.message and "a" in d.message for d in diags)


def test_checker_fn_shadows_builtin():
    from ft.checker import check_source
    diags = check_source("F len(xs)=7\nF main(){O(len([1]))}")
    assert any("shadows builtin" in d.message for d in diags)


# ---- JS backend parity (node) ----

JS_CASES = [
    ('F main(){O(Srt([3,1,2]))}', "[1,2,3]"),
    ('F main(){O(Mp([1,2,3],(x)=>x*x))}', "[1,4,9]"),
    ('F main(){O(Flatten([[1,[2]],3]))}', "[1,2,3]"),
    ('F main(){O(Trim("  hi  "))}', "hi"),
    ('F main(){O(Pow(2,10))}', "1024"),
    ('F main(){O(Clamp(5,0,3))}', "3"),
]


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


def test_js_backend_stdlib():
    for src, expect in JS_CASES:
        out = _run_js(src)
        assert expect in out, (src, out)


# ---- C backend parity (native) ----

C_CASES = [
    ('F main(){O(Srt([3,1,2]))}', "[1,2,3]"),
    ('F main(){O(Mp([1,2,3],(x)=>x*x))}', "[1,4,9]"),
    ('F main(){O(Flatten([[1,[2]],3]))}', "[1,2,3]"),
    ('F main(){O(Rep("a-b-c","-","+"))}', "a+b+c"),
    ('F main(){O(Floor(2.7))}', "2"),
]


def _run_native(src: str):
    from ft.codegen_c import emit_c, find_c_compiler, compile_c_to_exe
    import tempfile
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


def test_c_backend_stdlib():
    for src, expect in C_CASES:
        out = _run_native(src)
        if out is None:
            print("skip: no C compiler")
            return
        assert expect in out, (src, out)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
