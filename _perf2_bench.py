"""Perf pass 2 baseline: fib22 + sum1e5 on Python VM (in-process) and native ftvm."""
from __future__ import annotations
import io, contextlib, os, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

FIB22 = "F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(22))}\n"
SUM1E5 = "F main(){s=0 i=0 ~i<100000{s=s+i i=i+1} O(s)}\n"

def vm_best(src, expect, reps=7):
    from ft.api import run
    # warm
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src, base_dir=str(ROOT))
    assert expect in buf.getvalue(), f"vm out {buf.getvalue()!r} != {expect}"
    best = 1e9
    for _ in range(reps):
        buf = io.StringIO()
        t0 = time.perf_counter()
        with contextlib.redirect_stdout(buf):
            run(src, base_dir=str(ROOT))
        dt = (time.perf_counter() - t0) * 1000.0
        assert expect in buf.getvalue()
        best = min(best, dt)
    return best

def native_best(src, expect, reps=7):
    from ft.codegen_native import buildx
    with tempfile.TemporaryDirectory(prefix="ft_p2_") as td:
        d = Path(td)
        ft = d / "b.ft"; ft.write_text(src, encoding="utf-8")
        exe = d / "b.exe"
        code, exe_s = buildx(str(ft), str(exe))
        if code != 0:
            return None
        subprocess.run([exe_s], capture_output=True, text=True, timeout=60)  # warm
        best = 1e9
        for _ in range(reps):
            st = time.perf_counter()
            r = subprocess.run([exe_s], capture_output=True, text=True, timeout=60)
            el = (time.perf_counter() - st) * 1000.0
            assert expect in (r.stdout or ""), f"nat out {r.stdout!r}"
            best = min(best, el)
        return best

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "both"
    if which in ("vm", "both"):
        print(f"VM  fib22   = {vm_best(FIB22, '17711'):.2f} ms")
        print(f"VM  sum1e5  = {vm_best(SUM1E5, '4999950000'):.2f} ms")
    if which in ("nat", "both"):
        n1 = native_best(FIB22, "17711")
        n2 = native_best(SUM1E5, "4999950000")
        print(f"NAT fib22   = {n1:.2f} ms" if n1 else "NAT fib22 = FAIL")
        print(f"NAT sum1e5  = {n2:.2f} ms" if n2 else "NAT sum1e5 = FAIL")
