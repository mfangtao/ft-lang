"""Differential tests: Python VM vs native ftvm exe.

Run:  python -m ft_tests.test_native_vm
Skip (no C compiler / no MSVC): tests report SKIP and exit 0.
"""
from __future__ import annotations

import io
import contextlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft.api import run  # noqa: E402
from ft.codegen_c import find_c_compiler  # noqa: E402
from ft.codegen_native import buildx  # noqa: E402


def _vm_output(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


def _skip(reason: str) -> None:
    print(f"SKIP: {reason}")


def _native_output(src: str, workdir: Path) -> str:
    ft = workdir / "prog.ft"
    ft.write_text(src, encoding="utf-8")
    exe = workdir / "prog.exe"
    code, exe_s = buildx(str(ft), str(exe))
    if code != 0:
        raise RuntimeError(f"buildx failed for:\n{src}")
    r = subprocess.run([exe_s], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=60)
    return r.stdout


def _native_run(src: str, workdir: Path, tag: str = "prog"):
    """Build + run, returning (returncode, stdout, stderr). Does not raise on
    non-zero exit (needed for uncaught-error cases)."""
    ft = workdir / f"{tag}.ft"
    ft.write_text(src, encoding="utf-8")
    exe = workdir / f"{tag}.exe"
    code, exe_s = buildx(str(ft), str(exe))
    if code != 0:
        raise RuntimeError(f"buildx failed for:\n{src}")
    r = subprocess.run([exe_s], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=60)
    return r.returncode, r.stdout, r.stderr


def _vm_err(src: str) -> str:
    """Return `ft error: ...` for an uncaught Python-VM error (mirrors ft.cli)."""
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            run(src)
    except Exception as e:  # noqa: BLE001 - any FTError
        from ft.errors import FTError
        if isinstance(e, FTError):
            return "ft error: " + e.format(None)
        return f"ft error: {e}"
    raise AssertionError(f"expected a runtime error for:\n{src}")


def _assert_parity(src: str, workdir: Path) -> None:
    vm = _vm_output(src)
    nat = _native_output(src, workdir)
    assert vm == nat, (
        f"parity fail\n--- source ---\n{src}\n--- vm ---\n{vm!r}\n--- native ---\n{nat!r}"
    )


CASES = [
    ("arith", "F main(){O(1+2*3) O(7/2) O(7%3) O((-7)/2) O((-7)%3) O(7/(-2)) O(7%(-2))}"),
    ("bool_strict", "F main(){O(1==true) O(1!=true) O(true==true) O(0==false) O(2>1) O(\"a\"==\"a\")}"),
    ("fib", "F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(10))}"),
    ("sum_for", "F sum(xs){t=0 V x xs{t=t+x} t}\nF main(){O(sum([1,2,3,4,5]))}"),
    ("while", "F main(){i=0 t=0 ~i<5{i=i+1 t=t+i} O(t)}"),
    ("ternary", "F main(){x=3 O(x>2?\"big\":\"small\") T x>2{O(\"yes\")}}"),
    ("lambda", "F main(){add=(a,b)=>a+b O(add(20,22))}"),
    ("list_map", 'F main(){d={} d["a"]=1 d["a"]=d["a"]+1 O(d["a"]) O([1,2,3])}'),
    ("record", "R Pt{x,y}\nF main(){p=Pt{x:3,y:4} O(p.x*p.x+p.y*p.y) O(p)}"),
    ("string", 'F main(){O("x"+"y") O(Sp("a,b",",")) O(Z("hello"))}'),
    ("wordcount", 'F main(){d={} V w Sp("a b a"," "){T w!=""{d[w]=G(d,w,0)+1}} O(d)}'),
    ("break_cont", "F main(){i=0 ~i<5{i=i+1 T i==3{continue} T i==4{break}} O(i)}"),
    ("multi", "F main(){a,b=1,2 O(a+b)}"),
    ("guard", "F main(){O(Guard(()=>1/0,-1)) O(Guard(()=>7,0))}"),
    ("fmt", 'F main(){O(Fmt("a={} b={}",1,2)) O(Fmt("{2}-{1}",10,20))}'),
    ("nested_list", "F main(){O([[1,2],[3,4]]) O(Z([[1,2],[3,4]]))}"),
    ("for_break", "F main(){t=0 V x [1,2,3,4,5]{T x>3{break} t=t+x} O(t)}"),
    ("null_or", "F main(){O(null) O(Or(null,3)) O(Or(2,3))}"),
    ("binops", "F main(){O(2<3) O(2>=2) O(!(1==2)) O(-5) O(3*4)}"),
    ("map_keys", 'F main(){d={"a":1,"b":2} O(K(d)) O(G(d,"a")) O(H(d,"b"))}'),
    ("in_op", 'F main(){O(2 in [1,2,3]) O(9 in [1,2]) O("b" in "abc")}'),
    ("float_add", "F main(){O(1.5+2.5) O(1/2) O(3.0)}"),
    ("float_repr", "F main(){O(0.1) O(0.3) O(0.1+0.2) O(1.0/3) O(2.5) O(100000000000000000000.0)}"),
    ("list_ops", "F main(){O(P([1,2],3)) O(C([1],[2])) O(Sm([1,2,3])) O(Mx([1,9,3])) O(Mn([4,2])) O(Ab(-5))}"),
    ("str_ops", 'F main(){O(Upr("ab")) O(Lwr("AB")) O(Trim("  x  ")) O(Rep("aaa","a","b"))}'),
    ("srt_uniq", "F main(){O(Srt([3,1,2])) O(Uniq([1,1,2,2,3]))}"),
    ("srt_uniq_map_str",
     'F main(){O(Srt({"b":2,"a":1})) O(Uniq({"a":1,"b":1,"c":1}))'
     ' O(Srt("cba")) O(Srt([[10],[2]])) O(Uniq("aabc"))}'),
    ("zip_flt_mp_chunk",
     'F main(){O(Zip("ab",[1,2,3])) O(Zip({"a":1,"b":2},[10,20,30]))'
     ' O(Flt({"a":1,"b":2},(kv)=>kv[1]>1)) O(Mp("ab",(c)=>c+c))'
     ' O(Chunk({"a":1,"b":2,"c":3},2)) O(Chunk("abcde",2)) O(Chunk([1,2,3],2))}'),
    ("jsonp_nan_inf",
     'F main(){O(Y(JsonP("NaN"))) O(Y(JsonP("Infinity"))) O(JsonP("Infinity")>1000000)'
     ' O(JsonP("-Infinity")<0) O(JsonP("NaN")!=JsonP("NaN")) O(JsonP("1e999")>1000000)}'),
    ("range_enum", "F main(){O(Rg(3)) O(Rg(1,4)) O(Enum([10,20]))}"),
    ("rec_eq", "R P{x,y}\nF main(){O(P{x:1,y:2}==P{x:1,y:2}) O(P{x:1,y:2}==P{x:1,y:3})}"),
    ("fact", "F fact(n)=n<=1?1:n*fact(n-1)\nF main(){O(fact(10))}"),
    ("closure", "F main(){x=1 f=()=>x O(f())}"),
    # Escaped closure must keep its captured frame after the creating call
    # returned and later calls reused the pooled frame (ftvm frame pool).
    ("closure_escape",
     "F mk(k){f=()=>k f}\nF main(){g=mk(5) h=mk(9) O(g()) O(h()) O(mk(7)()) O(g())}"),
    ("srtk", 'F main(){O(SrtK([3,1,2],(x)=>x)) O(SrtK(["bb","a","ccc"],(x)=>Z(x))) O(SrtK([1,2,3,4],(x)=>0))}'),
    # deciding-operand &&/|| + list lexicographic compare (cmp_values list branch)
    ("andor_decide",
     'F land(a,b)=a&&b\nF lor(a,b)=a||b\n'
     'F main(){O(land(0,5)) O(land(2,5)) O(lor(0,5)) O(lor(2,5)) '
     'O(Y(land(2,5))) O(land("",5)) O(lor("x","y")) O(land(null,5))}'),
    ("listcmp_runtime",
     'F lt(a,b)=a<b\n'
     'F main(){O(lt([1,2],[1,3])) O(lt([2],[1,3])) O(lt([1,2],[1,2])) '
     'O(lt(["a"],["b"])) O(lt([[1]],[[2]])) O(lt([1],[1,0])) '
     'O(lt([{"a":1}],[{"a":1}])) O(lt([null],[null])) O(lt([1],[true,0])) '
     'O(Srt([[2],[1,0],[true]]))}'),
    # seq index int/bool only (float → not indexable) + Rg string/bool coercion
    ("idx_bool_float",
     'F main(){O([1,2,3][true]) O([1,2,3][false]) xs=[1,2,3] xs[true]=9 O(xs) '
     'O("abc"[true])}'),
    ("rg_coerce",
     'F main(){O(Rg("3")) O(Rg(true)) O(Rg(2.5)) O(Rg(" 7 "))}'),
    ("match", 'F main(){O(Match("hello","h*o")) O(Match("hello","h?llo")) O(Match("abc","a?c")) O(Match("abc","b*")) O(Match("","*")) O(Match("","?"))}'),
    ("jsons", r'F main(){O(JsonS(1)) O(JsonS(1.5)) O(JsonS(3.0)) O(JsonS(true)) O(JsonS(null)) O(JsonS("a\"b")) O(JsonS([1,2,[3]])) O(JsonS({"b":1,"a":2}))}'),
    ("jsonp", r'F main(){O(Y(JsonP("1"))) O(Y(JsonP("1.5"))) O(JsonS(JsonP("{\"b\":1,\"a\":[1,2]}"))) O(JsonS(JsonP("[true,false,null,3.5]")))}'),
    ("fmttime", "F main(){O(FmtTime(0)) O(FmtTime(1700000000))}"),
    ("now_since", "F main(){t=Now() O(t>1700000000) O(Since(t)<10.0) O(Since(t)>=0.0)}"),
    ("go_wait", "F add(a,b){return a+b}\nF main(){t=Go(add,1,2) O(Wait(t)) O(Wait(Go(add,1,2)))}"),
    ("go_wait_list",
     "F id(x){return x}\nF main(){ts=[Go(id,1),Go(id,2),Go(id,3)] O(Wait(ts))}"),
    ("go_lambda", "F main(){t=Go(()=>7*6) O(Wait(t))}"),
    ("go_args", "F add(a,b){return a+b}\nF main(){O(Wait(Go(add,10,20)))}"),
    ("go_side_effect",
     "F bump(xs){P(xs,99) return 0}\nF main(){xs=[] t=Go(bump,xs) Wait(t) O(xs)}"),
    ("chan_put_take",
     "F produce(ch){Put(ch,10) Put(ch,20) return 0}\n"
     "F main(){ch=Chan() t=Go(produce,ch) O(Take(ch)) O(Take(ch)) Wait(t)}"),
    ("chan_values",
     "F produce(ch){Put(ch,\"a\") Put(ch,\"b\") return 0}\n"
     "F main(){ch=Chan() t=Go(produce,ch) acc=[] acc=P(acc,Take(ch)) acc=P(acc,Take(ch)) Wait(t) O(acc)}"),
    ("par_map", "F sq(x){return x*x}\nF main(){O(Par([1,2,3,4],sq)) O(Par([],sq)) O(Par([2,4],(x)=>x+1))}"),
    ("task_type", "F main(){t=Go(()=>1) O(Y(t)) O(Y(Chan()))}"),
    ("sleep_seq", "F main(){Sleep(1) O(\"slept\")}"),
]


def test_native_vm_parity() -> None:
    if not find_c_compiler():
        _skip("no C compiler")
        return
    with tempfile.TemporaryDirectory(prefix="ft_native_test_") as td:
        workdir = Path(td)
        for name, src in CASES:
            _assert_parity(src, workdir)
            print("OK", name)


def _assert_parity_paths(tmpl: str, workdir: Path, npaths: int) -> None:
    """Parity with per-backend temp paths ({P0}.. tokens), so file state is isolated."""
    outs = {}
    for kind in ("vm", "nat"):
        sub = workdir / kind
        sub.mkdir(parents=True, exist_ok=True)
        src = tmpl
        for i in range(npaths):
            p = str(sub / f"f{i}.txt").replace("\\", "/")
            src = src.replace("{P%d}" % i, p)
        outs[kind] = _vm_output(src) if kind == "vm" else _native_output(src, workdir)
    assert outs["vm"] == outs["nat"], (
        f"path parity fail\n--- source ---\n{tmpl}\n--- vm ---\n{outs['vm']!r}"
        f"\n--- native ---\n{outs['nat']!r}"
    )


def test_file_json_time_paths() -> None:
    if not find_c_compiler():
        _skip("no C compiler")
        return
    with tempfile.TemporaryDirectory(prefix="ft_native_files_") as td:
        workdir = Path(td)
        # file IO
        _assert_parity_paths(
            'F main(){O(Exist("{P0}")) O(Write("{P0}","hello")) O(Exist("{P0}"))'
            ' O(Read("{P0}")) O(App("{P0}"," world")) O(Read("{P0}"))'
            ' O(Read("{P1}")) O(Write("{P1}","x")) O(Read("{P1}"))}',
            workdir, 2)
        print("OK file_io")
        # json round-trip through a file
        _assert_parity_paths(
            r'F main(){v={"b":[1,2],"a":"x"} s=JsonS(v) O(Write("{P0}",s))'
            r' d=JsonP(Read("{P0}")) O(G(d,"a")) O(JsonS(d))}',
            workdir, 1)
        print("OK json_file")
        # time read back from a file
        _assert_parity_paths(
            'F main(){O(Write("{P0}","1700000000")) t=Fv(Read("{P0}"))'
            ' O(FmtTime(t)) O(Since(t)>0.0)}',
            workdir, 1)
        print("OK time_file")


def test_native_refuses_ccall() -> None:
    from ft.codegen_native import compile_to_c
    from ft.errors import FTError
    # ccall still refused (no host FFI registry in ftvm). Concurrency
    # (Go/Wait/Sleep/Chan/Put/Take/Par) is implemented — see CASES.
    cases = [
        ("ccall", 'F main(){ccall("x")}'),
    ]
    for name, src in cases:
        try:
            compile_to_c(src)
        except FTError as e:
            assert "not supported in native ftvm" in str(e), e
            assert name in str(e), e
        else:
            raise AssertionError(f"expected refusal for {name}")
    print("OK refuses ccall")


def test_native_concurrency_compiles() -> None:
    """Go/Wait/Sleep/Chan/Put/Take/Par must no longer be compile-refused."""
    from ft.codegen_native import compile_to_c
    srcs = [
        "F main(){t=Go(()=>1) O(Wait(t))}",
        "F main(){Sleep(1)}",
        "F main(){ch=Chan() Put(ch,1) O(Take(ch))}",
        "F main(){O(Par([1,2],(x)=>x))}",
        "F main(){t=go(()=>1) Wait(t) sleep(1)}",
    ]
    for src in srcs:
        c = compile_to_c(src)
        assert "ftvm_main" in c
    print("OK concurrency compiles")


def test_examples_parity() -> None:
    if not find_c_compiler():
        _skip("no C compiler")
        return
    examples = [
        ROOT / "ft_examples" / "fib.ft",
        ROOT / "ft_examples" / "sum.ft",
        ROOT / "ft_examples" / "wordcount.ft",
        ROOT / "ft_examples" / "feat_demo.ft",
    ]
    with tempfile.TemporaryDirectory(prefix="ft_native_ex_") as td:
        workdir = Path(td)
        for ex in examples:
            src = ex.read_text(encoding="utf-8")
            ft = workdir / "prog.ft"
            ft.write_text(src, encoding="utf-8")
            exe = workdir / "prog.exe"
            code, exe_s = buildx(str(ft), str(exe))
            assert code == 0, f"buildx failed for {ex}"
            r = subprocess.run([exe_s], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=60)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                run(src, base_dir=str(ex.parent), root=str(ex))
            vm = buf.getvalue()
            assert vm == r.stdout, (
                f"{ex.name} parity fail\n--- vm ---\n{vm!r}\n--- native ---\n{r.stdout!r}"
            )
            print("OK", ex.name)


def test_fib22_under_20ms() -> None:
    if not find_c_compiler():
        _skip("no C compiler")
        return
    src = "F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(22))}\n"
    with tempfile.TemporaryDirectory(prefix="ft_native_perf_") as td:
        workdir = Path(td)
        ft = workdir / "fib22.ft"
        ft.write_text(src, encoding="utf-8")
        exe = workdir / "fib22.exe"
        code, exe_s = buildx(str(ft), str(exe))
        assert code == 0
        # warm once (process startup / AV)
        subprocess.run([exe_s], capture_output=True, text=True, timeout=60)
        best = 1e9
        for _ in range(5):
            t0 = os.times()
            r = subprocess.run([exe_s], capture_output=True, text=True, timeout=60)
            t1 = os.times()
            # wall-clock via elapsed of the child is imperfect on Windows;
            # use a simple external measure instead
            import time
            st = time.perf_counter()
            subprocess.run([exe_s], capture_output=True, text=True, timeout=60)
            el = (time.perf_counter() - st) * 1000.0
            best = min(best, el)
            assert "17711" in r.stdout
        print(f"OK fib22 best={best:.2f} ms")
        # CI runners are noisy (AV, shared CPU); keep a tight local bound.
        import os as _os
        limit = 80.0 if (_os.environ.get("GITHUB_ACTIONS") or _os.environ.get("CI")) else 20.0
        assert best < limit, f"fib(22) too slow: {best:.2f} ms (limit {limit})"


def test_uncaught_error_format() -> None:
    """Uncaught runtime errors print `ft error: line:col: msg`, matching the VM."""
    if not find_c_compiler():
        _skip("no C compiler")
        return
    cases = [
        ("div0", "F main(){O(1/0)}"),
        ("index_oob", "F main(){O([1,2][9])}"),
        ("undefined", "F main(){O(nope)}"),
        ("assert", "F main(){Assert(false)}"),
        ("recursion", "F f(n)=f(n+1)\nF main(){f(0)}"),
        ("wait_err", "F boom(){return 1/0}\nF main(){t=Go(boom) O(Wait(t))}"),
    ]
    with tempfile.TemporaryDirectory(prefix="ft_native_err_") as td:
        workdir = Path(td)
        for name, src in cases:
            expect = _vm_err(src)
            code, _out, err = _native_run(src, workdir, tag=name)
            got = (err or "").strip()
            assert code != 0, f"{name}: native should exit non-zero"
            assert got.startswith("ft error: "), f"{name}: bad prefix: {got!r}"
            assert got == expect, (
                f"{name}: error mismatch\n--- source ---\n{src}\n"
                f"--- vm ---\n{expect!r}\n--- native ---\n{got!r}"
            )
            print("OK err", name, "->", got)


def _vm_stderr(src: str, level: "str | None") -> str:
    """Run `src` on the VM with FT_LOG_LEVEL=level; return captured stderr."""
    saved = os.environ.get("FT_LOG_LEVEL")
    if level is None:
        os.environ.pop("FT_LOG_LEVEL", None)
    else:
        os.environ["FT_LOG_LEVEL"] = level
    buf = io.StringIO()
    try:
        with contextlib.redirect_stderr(buf):
            run(src)
    finally:
        if saved is None:
            os.environ.pop("FT_LOG_LEVEL", None)
        else:
            os.environ["FT_LOG_LEVEL"] = saved
    return buf.getvalue()


def _native_stderr(src: str, workdir: Path, level: "str | None") -> tuple:
    """Build+run natively with FT_LOG_LEVEL=level; return (rc, stdout, stderr)."""
    saved = os.environ.get("FT_LOG_LEVEL")
    if level is None:
        os.environ.pop("FT_LOG_LEVEL", None)
    else:
        os.environ["FT_LOG_LEVEL"] = level
    try:
        return _native_run(src, workdir, tag="logprog")
    finally:
        if saved is None:
            os.environ.pop("FT_LOG_LEVEL", None)
        else:
            os.environ["FT_LOG_LEVEL"] = saved


def test_log_native_parity() -> None:
    """Log(level,msg): VM vs native ftvm stderr parity across FT_LOG_LEVEL."""
    if not find_c_compiler():
        _skip("no C compiler")
        return
    src = 'F main(){Log("debug","d") Log("info","i") Log("warn","w") Log("error","e") O("prog")}'
    with tempfile.TemporaryDirectory(prefix="ft_native_log_") as td:
        workdir = Path(td)
        for level in (None, "debug", "warn", "error", "off", "bogus"):
            expect_err = _vm_stderr(src, level)
            rc, out, err = _native_stderr(src, workdir, level)
            assert rc == 0, f"level={level}: rc={rc} err={err!r}"
            assert out == "prog\n", f"level={level}: stdout={out!r}"
            assert err == expect_err, (
                f"level={level}: stderr mismatch\n--- vm ---\n{expect_err!r}"
                f"\n--- native ---\n{err!r}"
            )
            print(f"OK log level={level!r} -> {err!r}")
        # unknown level errors on both backends
        bad = 'F main(){Log("trace","x")}'
        try:
            _vm_stderr(bad, None)
        except Exception as e:  # noqa: BLE001 - FTError expected
            expect_msg = str(e)
        else:
            raise AssertionError("VM should raise on unknown level")
        rc, _out, err = _native_stderr(bad, workdir, None)
        assert rc != 0, "native should exit non-zero on unknown level"
        assert "unknown level" in err and "unknown level" in expect_msg, (
            f"vm={expect_msg!r} native={err!r}"
        )
        print("OK log bad level")


def test_int64_overflow_wrap() -> None:
    """int64 overflow WRAPS (two's complement) in native ftvm.

    This is a deliberate divergence from the Python VM (arbitrary precision).
    Policy is documented in ft_docs/NATIVE_VM.md; this pins the wrap semantics.
    """
    if not find_c_compiler():
        _skip("no C compiler")
        return
    with tempfile.TemporaryDirectory(prefix="ft_native_ovf_") as td:
        workdir = Path(td)
        # INT64_MAX + 1 -> INT64_MIN
        code, out, err = _native_run(
            "F main(){O(9223372036854775807+1)}", workdir, tag="ovf_add")
        assert code == 0, f"ovf_add failed: {err}"
        assert out.strip() == "-9223372036854775808", f"ovf_add wrap: {out!r}"
        # INT64_MAX * 2 -> -2
        code, out, err = _native_run(
            "F main(){O(9223372036854775807*2)}", workdir, tag="ovf_mul")
        assert code == 0, f"ovf_mul failed: {err}"
        assert out.strip() == "-2", f"ovf_mul wrap: {out!r}"
        # a+a (both INT64_MAX) -> -2
        code, out, err = _native_run(
            "F main(){a=9223372036854775807 O(a+a)}", workdir, tag="ovf_sum")
        assert code == 0, f"ovf_sum failed: {err}"
        assert out.strip() == "-2", f"ovf_sum wrap: {out!r}"
        # in-range stays exact
        code, out, err = _native_run(
            "F main(){O(1000000000000000000+7)}", workdir, tag="ovf_ok")
        assert code == 0, f"ovf_ok failed: {err}"
        assert out.strip() == "1000000000000000007", f"ovf_ok: {out!r}"
        print("OK int64 overflow wraps")


def test_vm_large_int_print() -> None:
    """VM ints are unbounded (Python bigint); print shows the full value.

    No C compiler needed. Policy: ft_docs/NUMPOLICY.md §6.
    Cross-backend parity with native/JS is intentionally SKIPPED for these
    expressions (see test_cross_backend_overflow_differs).
    """
    out = _vm_output(
        "F main(){O(9223372036854775807+1) O(9223372036854775807*2)"
        " O(10000000000000000000000000)}")
    lines = out.strip().splitlines()
    assert lines[0] == "9223372036854775808", f"vm big add: {out!r}"
    assert lines[1] == "18446744073709551614", f"vm big mul: {out!r}"
    assert lines[2] == "10000000000000000000000000", f"vm big lit: {out!r}"
    # doubling loop reaches 2^70 exactly
    out2 = _vm_output("F main(){x=1 i=0 ~i<70{x=x*2 i=i+1} O(x)}")
    assert out2.strip() == "1180591620717411303424", f"vm 2^70: {out2!r}"
    print("OK vm large-int print (bigint)")


def test_native_large_int_wrap_print() -> None:
    """Native wraps computed large ints (2^70 via doubling → 0).

    Also pins literal behavior: values in [2^63, 2^64) wrap at compile time;
    values ≥ 2^64 fail to compile (MSVC C2177 "constant too large").
    Do NOT parity-check this against the VM — wrap is a deliberate divergence.
    Policy: ft_docs/NUMPOLICY.md §6 / NATIVE_VM.md.
    """
    if not find_c_compiler():
        _skip("no C compiler")
        return
    with tempfile.TemporaryDirectory(prefix="ft_native_big_") as td:
        workdir = Path(td)
        # 2^70 via doubling: 64 shifts clear the low 64 bits → 0
        code, out, err = _native_run(
            "F main(){x=1 i=0 ~i<70{x=x*2 i=i+1} O(x)}", workdir, tag="big_dbl")
        assert code == 0, f"big_dbl failed: {err}"
        assert out.strip() == "0", f"native 2^70 wrap: {out!r}"
        # literal 2^64-1 wraps to signed -1 at compile time
        code, out, err = _native_run(
            "F main(){O(18446744073709551615)}", workdir, tag="big_lit")
        assert code == 0, f"big_lit failed: {err}"
        assert out.strip() == "-1", f"native 2^64-1 wrap: {out!r}"
        # literal ≥ 2^64: MSVC rejects (C2177); gcc may accept with wrap/warn.
        # Accept either compile failure or a wrapped runtime print.
        ft64 = workdir / "big_lit64.ft"
        ft64.write_text("F main(){O(18446744073709551616)}", encoding="utf-8")
        build_code, _ = buildx(str(ft64), str(workdir / "big_lit64.exe"))
        if build_code != 0:
            print("OK native large-int wrap print (2^64 literal rejected)")
        else:
            code, out, err = _native_run(
                "F main(){O(18446744073709551616)}", workdir, tag="big_lit64b")
            assert code == 0, f"lit64 run failed: {err}"
            print(f"OK native large-int wrap print (2^64 literal ran as {out.strip()!r})")


def test_cross_backend_overflow_differs() -> None:
    """Pin the VM↔native overflow mismatch so parity suites skip these cases.

    VM prints unbounded bigint; native wraps. Asserting the *difference*
    documents why `test_diff_backend` must not include overflow programs.
    """
    if not find_c_compiler():
        _skip("no C compiler")
        return
    src = "F main(){O(9223372036854775807+1)}"
    vm = _vm_output(src).strip()
    with tempfile.TemporaryDirectory(prefix="ft_native_xb_") as td:
        nat = _native_output(src, Path(td)).strip()
    assert vm == "9223372036854775808", f"vm: {vm!r}"
    assert nat == "-9223372036854775808", f"native: {nat!r}"
    assert vm != nat, "overflow must diverge (otherwise parity could be enabled)"
    print("OK cross-backend overflow differs (parity skip justified)")


def main() -> int:
    tests = [
        test_native_vm_parity,
        test_file_json_time_paths,
        test_native_refuses_ccall,
        test_native_concurrency_compiles,
        test_examples_parity,
        test_fib22_under_20ms,
        test_uncaught_error_format,
        test_log_native_parity,
        test_int64_overflow_wrap,
        test_vm_large_int_print,
        test_native_large_int_wrap_print,
        test_cross_backend_overflow_differs,
    ]
    failed = 0
    for t in tests:
        try:
            t()
        except Exception as e:
            failed += 1
            print(f"FAIL {t.__name__}: {type(e).__name__}: {e}")
            import traceback
            traceback.print_exc()
    if failed:
        print(f"{failed} test(s) failed")
        return 1
    print("all passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
