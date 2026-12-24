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
        # JsonS / JsonP / Match / FmtTime / Now+Since parity with the VM
        r'F main(){O(JsonS(1)) O(JsonS(1.5)) O(JsonS(3.0)) O(JsonS(true)) O(JsonS(null))'
        r' O(JsonS("a\"b")) O(JsonS([1,2,[3]])) O(JsonS({"b":1,"a":2}))}',
        r'F main(){O(Y(JsonP("1"))) O(Y(JsonP("1.5")))'
        r' O(JsonS(JsonP("{\"b\":1,\"a\":[1,2]}"))) O(JsonS(JsonP("[true,false,null,3.5]")))}',
        r'F main(){O(Y(JsonP("NaN"))) O(Y(JsonP("Infinity")))'
        r' O(JsonP("Infinity")>1000000) O(JsonP("-Infinity")<0)'
        r' O(JsonP("NaN")!=JsonP("NaN")) O(JsonP("1e999")>1000000)}',
        'F main(){O(Match("hello","h*o")) O(Match("hello","h?llo")) O(Match("abc","a?c"))'
        ' O(Match("abc","b*")) O(Match("","*")) O(Match("","?"))}',
        "F main(){O(FmtTime(0)) O(FmtTime(1700000000))}",
        "F main(){t=Now() O(t>1700000000) O(Since(t)<10.0) O(Since(t)>=0.0)}",
        # Lines / Pad parity with the VM
        'F main(){O(Lines("")) O(Lines("a\\nb\\n")) O(Lines("a\\r\\nb"))'
        ' O(Lines("x")) O(Lines("\\n")) O(Lines("a\\nb"))}',
        'F main(){O(Pad("b",3)) O(Pad("abcd",2)) O(Pad("x",1)) O(Pad("",3))'
        ' O(Pad("a","2")) O(Pad("ab",2.0))}',
    ]
    for src in cases:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            run(src)
        vm_out = buf.getvalue()
        with tempfile.TemporaryDirectory() as d:
            nat = _compile_and_run(emit_c(src), Path(d))
        assert nat == vm_out, (src, vm_out, nat)


def test_file_builtins_vm_parity(tmp_path=None):
    """Read/Write/Exist/App: VM vs buildc+C compile parity (binary-safe)."""
    import io
    import contextlib
    import tempfile
    from ft.api import run
    comp = find_c_compiler()
    if not comp:
        print("skip: no C compiler")
        return
    fname = "_t92_io_parity.txt"
    src = (
        'F main(){p="%s"\n'
        'O(Write(p,"a\\r\\nb")) O(Exist(p))\n'
        's=Read(p) O(s=="a\\r\\nb") O(Z(s))\n'
        'O(App(p,"c")) O(Z(Read(p)))\n'
        'O(Read("no_such_t92_file")) O(Exist("no_such_t92_file"))\n'
        'O(Write(p,"")) O(Z(Read(p)))}\n'
    ) % fname
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            run(src)
        vm_out = buf.getvalue()
        with tempfile.TemporaryDirectory() as d:
            nat = _compile_and_run(emit_c(src), Path(d))
        assert nat == vm_out, (src, vm_out, nat)
    finally:
        Path(fname).unlink(missing_ok=True)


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


# ---- VM builtins missing from the C backend must fail at compile time ----

def test_file_builtins_no_longer_unsupported():
    from ft.codegen_c import find_unsupported_builtins
    from ft.parser import parse
    src = ('F main(){p="a" O(Write(p,"x")) O(Read(p)) O(Exist(p)) '
           'App(p,"y") O(Lines("a\\nb")) O(Pad("c",2))}')
    assert find_unsupported_builtins(parse(src)) == []
    c = emit_c(src)
    for name in ("bi_Read", "bi_Write", "bi_Exist", "bi_App", "bi_Lines", "bi_Pad"):
        assert name in c, name


def test_gate_rejects_missing_name():
    """The unsupported-builtin gate still fires when a VM builtin is absent."""
    import ft.codegen_c as cg
    from ft.parser import parse
    saved = cg.C_BUILTIN_NAMES
    cg.C_BUILTIN_NAMES = frozenset(x for x in saved if x != "Read")
    try:
        src = 'F main(){O(Read("x"))}'
        assert cg.find_unsupported_builtins(parse(src)) == ["Read"]
        try:
            cg.emit_c(src)
            raise AssertionError("emit_c should reject Read")
        except cg.CBackendError as e:
            assert "Read" in str(e)
    finally:
        cg.C_BUILTIN_NAMES = saved


def test_supported_builtin_still_emits():
    c = emit_c("F main(){O(Fmt(\"{}\",1)) O(Guard(()=>1/0,-1))}")
    assert "bi_Fmt" in c and "bi_Guard" in c


def test_shadowed_unsupported_builtin_ok():
    from ft.codegen_c import find_unsupported_builtins
    from ft.parser import parse
    # user rebinds Read — not an unsupported builtin reference
    src = "F Read(x)=1\nF main(){O(Read(\"x\"))}"
    assert find_unsupported_builtins(parse(src)) == []


def test_log_c_parity():
    """Log(level,msg): emit contains bi_Log; stderr parity vs VM across FT_LOG_LEVEL."""
    import contextlib
    import io
    import os
    import tempfile as _tf
    c = emit_c('F main(){Log("info","x")}')
    assert "bi_Log" in c
    from ft.codegen_c import find_unsupported_builtins
    from ft.parser import parse
    assert find_unsupported_builtins(parse('F main(){Log("info","x")}')) == []
    comp = find_c_compiler()
    if not comp:
        print("skip: no C compiler")
        return
    src = 'F main(){Log("debug","d") Log("info","i") Log("warn","w") Log("error","e") O("prog")}'

    def vm_run(level):
        saved = os.environ.get("FT_LOG_LEVEL")
        if level is None:
            os.environ.pop("FT_LOG_LEVEL", None)
        else:
            os.environ["FT_LOG_LEVEL"] = level
        out_buf, err_buf = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                run(src)
        finally:
            if saved is None:
                os.environ.pop("FT_LOG_LEVEL", None)
            else:
                os.environ["FT_LOG_LEVEL"] = saved
        return out_buf.getvalue(), err_buf.getvalue()

    with _tf.TemporaryDirectory() as d:
        c_path = Path(d) / "t.c"
        exe_path = Path(d) / "t.exe"
        c_path.write_text(emit_c(src), encoding="utf-8")
        ok, cmd, outp = compile_c_to_exe(str(c_path), str(exe_path), comp)
        assert ok, f"compile failed: {cmd}\n{outp}"
        for level in (None, "debug", "warn", "error", "off", "bogus"):
            saved = os.environ.get("FT_LOG_LEVEL")
            if level is None:
                os.environ.pop("FT_LOG_LEVEL", None)
            else:
                os.environ["FT_LOG_LEVEL"] = level
            try:
                r = subprocess.run([str(exe_path)], capture_output=True, text=True,
                                   encoding="utf-8", errors="replace")
            finally:
                if saved is None:
                    os.environ.pop("FT_LOG_LEVEL", None)
                else:
                    os.environ["FT_LOG_LEVEL"] = saved
            vm_out, vm_err = vm_run(level)
            assert r.returncode == 0, (level, r.stderr)
            assert r.stdout == vm_out, (level, r.stdout, vm_out)
            assert r.stderr == vm_err, (level, r.stderr, vm_err)
        # unknown level: both error
        c_path.write_text(emit_c('F main(){Log("trace","x")}'), encoding="utf-8")
        ok, cmd, outp = compile_c_to_exe(str(c_path), str(exe_path), comp)
        assert ok, f"compile failed: {cmd}\n{outp}"
        r = subprocess.run([str(exe_path)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode != 0
        assert "unknown level" in r.stderr, r.stderr
    print("OK log c parity")


def test_buildc_cli_file_builtins_ok(tmp_path=None):
    import subprocess
    import sys
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "io.ft"
        f.write_text(
            'F main(){p="a" Write(p,"x") O(Read(p)) O(Exist(p))}\n',
            encoding="utf-8")
        r = subprocess.run(
            [sys.executable, "-m", "ft", "buildc", str(f)],
            capture_output=True, text=True, encoding="utf-8",
            cwd=str(ROOT),
        )
        assert r.returncode == 0, r.stdout + r.stderr


# ---- concurrency (Go/Wait/Sleep/Chan/Put/Take/Par) ------------------------

CONC_CASES = [
    ("go_wait", "F add(a,b){return a+b}\nF main(){t=Go(add,1,2) O(Wait(t))}"),
    ("go_wait_list",
     "F id(x){return x}\nF main(){ts=[Go(id,1),Go(id,2),Go(id,3)] O(Wait(ts))}"),
    ("go_lambda", "F main(){t=Go(()=>7*6) O(Wait(t))}"),
    ("go_side_effect",
     "F bump(xs){P(xs,99) return 0}\nF main(){xs=[] t=Go(bump,xs) Wait(t) O(xs)}"),
    ("chan_put_take",
     "F produce(ch){Put(ch,10) Put(ch,20) return 0}\n"
     "F main(){ch=Chan() t=Go(produce,ch) O(Take(ch)) O(Take(ch)) Wait(t)}"),
    ("chan_values",
     'F produce(ch){Put(ch,"a") Put(ch,"b") return 0}\n'
     "F main(){ch=Chan() t=Go(produce,ch) acc=[] "
     "acc=P(acc,Take(ch)) acc=P(acc,Take(ch)) Wait(t) O(acc)}"),
    ("par_map",
     "F sq(x){return x*x}\nF main(){O(Par([1,2,3,4],sq)) O(Par([],sq)) "
     "O(Par([2,4],(x)=>x+1))}"),
    ("task_type", "F main(){t=Go(()=>1) O(Y(t)) O(Y(Chan()))}"),
    ("sleep_seq", 'F main(){Sleep(1) O("slept")}'),
    ("go_aliases", "F main(){t=go(()=>7*6) O(wait(t)) sleep(1)}"),
    ("fire_and_forget",
     "F mark(xs){P(xs,1) return 0}\nF main(){xs=[] t=Go(mark,xs) Sleep(50) O(xs)}"),
    ("wait_err_guard",
     "F boom(){return 1/0}\n"
     'F main(){t=Go(boom) O(Guard(()=>Wait(t),"caught"))}'),
]


def test_buildc_concurrency_emits():
    c = emit_c("F main(){t=Go(()=>1) O(Wait(t)) O(Chan()) O(Par([1],(x)=>x))}")
    for name in ("bi_Go", "bi_Wait", "bi_Sleep", "bi_Chan", "bi_Put", "bi_Take",
                 "bi_Par", "join_pending_tasks"):
        assert name in c, name


def test_buildc_concurrency_no_longer_unsupported():
    from ft.codegen_c import find_unsupported_builtins
    from ft.parser import parse
    src = ("F main(){t=Go(()=>1) Wait(t) Sleep(1) ch=Chan() Put(ch,1) "
           "Take(ch) Par([1],(x)=>x)}")
    assert find_unsupported_builtins(parse(src)) == []


def test_buildc_json_time_match_no_longer_unsupported():
    from ft.codegen_c import find_unsupported_builtins
    from ft.parser import parse
    src = ('F main(){O(JsonS(1)) O(JsonP("1")) O(Now()) O(FmtTime(0)) '
           'O(Since(0)) O(Match("a","a"))}')
    assert find_unsupported_builtins(parse(src)) == []


def test_c_mapkey_strict_and_miss_throw_parity():
    """LIMITS L2/L7 on the C backend: typed keys + hard miss (parity with VM)."""
    import contextlib
    import io
    import tempfile
    from ft.api import run
    comp = find_c_compiler()
    if not comp:
        print("skip: no C compiler")
        return
    # 1) typed map keys + float boxing: C stdout == VM stdout
    src = ('F main(){O(G({1:0},1,"M")) O(G({1:0},"1","M")) '
           'O(G({"1":0},1,"M")) O(Y(2.0)) O(Y(1e-3))}')
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    vm_out = buf.getvalue()
    assert "0\nM\nM\nf\nf" in vm_out, vm_out
    with tempfile.TemporaryDirectory() as d:
        nat = _compile_and_run(emit_c(src), Path(d))
    assert nat == vm_out, (vm_out, nat)
    # 2) missing key via d[k] must fail like the VM (index get: key not found)
    miss = 'F main(){d={"a":1} O(d["b"])}'
    buf = io.StringIO()
    raised = None
    try:
        with contextlib.redirect_stdout(buf):
            run(miss)
    except Exception as e:  # noqa: BLE001 — VM raises FTError
        raised = e
    assert raised is not None and "key not found" in str(raised)
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        c_path, exe_path = tmp / "t.c", tmp / "t.exe"
        c_path.write_text(emit_c(miss), encoding="utf-8")
        ok, cmd, out = compile_c_to_exe(str(c_path), str(exe_path), comp)
        assert ok, f"compile failed: {cmd}\n{out}"
        r = subprocess.run([str(exe_path)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode != 0, "C should fail on missing key"
        assert "key not found" in (r.stderr + r.stdout), (r.stderr, r.stdout)


def test_buildc_go_wait_differential():
    """VM vs buildc+C compile parity for concurrency when a C compiler exists."""
    import io
    import contextlib
    import tempfile
    from ft.api import run
    comp = find_c_compiler()
    if not comp:
        print("skip: no C compiler")
        return
    for name, src in CONC_CASES:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            run(src)
        vm_out = buf.getvalue()
        with tempfile.TemporaryDirectory() as d:
            nat = _compile_and_run(emit_c(src), Path(d))
        assert nat == vm_out, (name, src, vm_out, nat)


def test_buildc_sleep_overlap_parallel():
    """Two 30ms naps should finish far under a serial budget."""
    import time
    import tempfile
    comp = find_c_compiler()
    if not comp:
        print("skip: no C compiler")
        return
    src = (
        "F nap(){Sleep(30) return 1}\n"
        "F main(){\n"
        "  a=Go(nap) b=Go(nap)\n"
        "  O(Wait([a,b]))\n"
        "}\n"
    )
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        c_path = tmp / "t.c"
        exe_path = tmp / "t.exe"
        c_path.write_text(emit_c(src), encoding="utf-8")
        ok, cmd, out = compile_c_to_exe(str(c_path), str(exe_path), comp)
        assert ok, f"compile failed: {cmd}\n{out}"
        # time only the run: compile+link varies too much across machines
        t0 = time.perf_counter()
        r = subprocess.run([str(exe_path)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        elapsed = time.perf_counter() - t0
    assert r.returncode == 0, r.stderr
    assert "[1,1]" in r.stdout
    assert elapsed < 1.0, f"parallel naps took {elapsed:.2f}s"


def test_buildc_guard_lambda_parity():
    """Guard(()=>..., fb) must call the thunk (not return the lambda)."""
    import io
    import contextlib
    import tempfile
    from ft.api import run
    comp = find_c_compiler()
    if not comp:
        print("skip: no C compiler")
        return
    for src in (
        "F main(){O(Guard(()=>1/0,-1)) O(Guard(()=>7,0))}",
        "F main(){O(Guard(1/0,-1))}",
    ):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            run(src)
        vm_out = buf.getvalue()
        with tempfile.TemporaryDirectory() as d:
            nat = _compile_and_run(emit_c(src), Path(d))
        assert nat == vm_out, (src, vm_out, nat)


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
