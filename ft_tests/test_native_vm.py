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
    ("list_ops", "F main(){O(P([1,2],3)) O(C([1],[2])) O(Sm([1,2,3])) O(Mx([1,9,3])) O(Mn([4,2])) O(Ab(-5))}"),
    ("str_ops", 'F main(){O(Upr("ab")) O(Lwr("AB")) O(Trim("  x  ")) O(Rep("aaa","a","b"))}'),
    ("srt_uniq", "F main(){O(Srt([3,1,2])) O(Uniq([1,1,2,2,3]))}"),
    ("range_enum", "F main(){O(Rg(3)) O(Rg(1,4)) O(Enum([10,20]))}"),
    ("rec_eq", "R P{x,y}\nF main(){O(P{x:1,y:2}==P{x:1,y:2}) O(P{x:1,y:2}==P{x:1,y:3})}"),
    ("fact", "F fact(n)=n<=1?1:n*fact(n-1)\nF main(){O(fact(10))}"),
    ("closure", "F main(){x=1 f=()=>x O(f())}"),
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
        assert best < 20.0, f"fib(22) too slow: {best:.2f} ms"


def main() -> int:
    tests = [
        test_native_vm_parity,
        test_examples_parity,
        test_fib22_under_20ms,
    ]
    failed = 0
    for t in tests:
        try:
            t()
        except Exception as e:
            failed += 1
            print(f"FAIL {t.__name__}: {type(e).__name__}: {e}")
    if failed:
        print(f"{failed} test(s) failed")
        return 1
    print("all passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
