"""Tests for the native C backend (ft.codegen_c)."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft.codegen_c import emit_c, find_c_compiler, compile_c_to_exe
from ft.api import run

FIB_SRC = "F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(10)) O(fib(20))}"


def _brace_balance(c: str) -> bool:
    """Count {} outside C string/char literals (Fmt uses '{' '}' chars)."""
    n = 0
    i = 0
    N = len(c)
    while i < N:
        ch = c[i]
        if ch == '"' or ch == "'":
            q = ch
            i += 1
            while i < N:
                if c[i] == "\\":
                    i += 2
                    continue
                if c[i] == q:
                    i += 1
                    break
                i += 1
            continue
        if ch == "/" and i + 1 < N and c[i + 1] == "/":
            while i < N and c[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < N and c[i + 1] == "*":
            i += 2
            while i + 1 < N and not (c[i] == "*" and c[i + 1] == "/"):
                i += 1
            i += 2
            continue
        if ch == "{":
            n += 1
        elif ch == "}":
            n -= 1
        i += 1
    return n == 0


def test_emit_c_shape():
    c = emit_c(FIB_SRC)
    assert "int main(" in c
    assert "f_fib" in c
    assert "f_main" in c
    assert _brace_balance(c)
    assert "v_add" in c and "v_call" in c
    assert "#include <stdio.h>" in c


def test_emit_c_builtins_present():
    c = emit_c("F main(){O(1)}")
    for name in ("bi_O", "bi_Rg", "bi_Sp", "bi_G", "bi_P", "bi_C"):
        assert name in c, name


def test_emit_c_examples():
    for ex in ("fib.ft", "sum.ft", "wordcount.ft"):
        src = (ROOT / "ft_examples" / ex).read_text(encoding="utf-8")
        c = emit_c(src, str(ROOT / "ft_examples"))
        assert "int main(" in c
        assert _brace_balance(c)


def _compile_and_run(c_src, tmp: Path):
    comp = find_c_compiler()
    if not comp:
        return None
    c_path = tmp / "t.c"
    exe_path = tmp / "t.exe"
    c_path.write_text(c_src, encoding="utf-8")
    ok, cmd, out = compile_c_to_exe(str(c_path), str(exe_path), comp)
    assert ok, f"compile failed: {cmd}\n{out}"
    r = subprocess.run([str(exe_path)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_native_fib_55_6765(tmp_path=None):
    import tempfile
    comp = find_c_compiler()
    if not comp:
        print("skip: no C compiler")
        return
    with tempfile.TemporaryDirectory() as d:
        out = _compile_and_run(emit_c(FIB_SRC), Path(d))
    assert "55" in out
    assert "6765" in out


def test_native_matches_vm(tmp_path=None):
    import io
    import contextlib
    import tempfile
    comp = find_c_compiler()
    if not comp:
        print("skip: no C compiler")
        return
    cases = [
        "F sum(xs){t=0 V x xs{t=t+x} t}F main(){O(sum([1,2,3,4,5]))}",
        'F main(){d={} V w Sp("a b a"," "){T w!=""{d[w]=G(d,w,0)+1}} O(d)}',
        "F map2(xs,f){out=[] V x xs{P(out,f(x))} out} F main(){O(map2([1,2,3],(x)=>x*x))}",
        "R Pt{x,y}\nF main(){p=Pt{x:3,y:4} O(p.x*p.x+p.y*p.y)}",
    ]
    for src in cases:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            run(src)
        vm_out = buf.getvalue()
        with tempfile.TemporaryDirectory() as d:
            nat = _compile_and_run(emit_c(src), Path(d))
        assert nat == vm_out, (src, vm_out, nat)


def test_native_fib_example_file():
    comp = find_c_compiler()
    if not comp:
        print("skip: no C compiler")
        return
    src = (ROOT / "ft_examples" / "fib.ft").read_text(encoding="utf-8")
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        out = _compile_and_run(emit_c(src, str(ROOT / "ft_examples")), Path(d))
    assert "55" in out
    assert "6765" in out


# ---- unknown VM builtins must fail at compile time (not silent env_get) ----

def test_unsupported_builtin_now():
    from ft.codegen_c import CBackendError, find_unsupported_builtins
    from ft.parser import parse
    src = "F main(){O(Now())}"
    assert find_unsupported_builtins(parse(src)) == ["Now"]
    try:
        emit_c(src)
        raise AssertionError("emit_c should reject Now")
    except CBackendError as e:
        assert "Now" in str(e)


def test_unsupported_builtin_read_write_exist():
    from ft.codegen_c import CBackendError
    src = 'F main(){Write("a","x") O(Read("a")) O(Exist("a"))}'
    try:
        emit_c(src)
        raise AssertionError("emit_c should reject Read/Write/Exist")
    except CBackendError as e:
        msg = str(e)
        for name in ("Read", "Write", "Exist"):
            assert name in msg


def test_supported_builtin_still_emits():
    c = emit_c("F main(){O(Fmt(\"{}\",1)) O(Guard(()=>1/0,-1))}")
    assert "bi_Fmt" in c and "bi_Guard" in c


def test_shadowed_unsupported_builtin_ok():
    from ft.codegen_c import find_unsupported_builtins
    from ft.parser import parse
    # user rebinds Now — not an unsupported builtin reference
    src = "F Now()=1\nF main(){O(Now())}"
    assert find_unsupported_builtins(parse(src)) == []


def test_buildc_cli_unknown_builtin(tmp_path=None):
    import subprocess
    import sys
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "bad.ft"
        f.write_text("F main(){O(Now())}\n", encoding="utf-8")
        r = subprocess.run(
            [sys.executable, "-m", "ft", "buildc", str(f)],
            capture_output=True, text=True, encoding="utf-8",
            cwd=str(ROOT),
        )
        assert r.returncode == 1, r.stdout + r.stderr
        assert "Now" in (r.stderr + r.stdout)


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
