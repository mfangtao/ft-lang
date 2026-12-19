"""Exec-only VM timing: compile once, then time VM.run_main() repeatedly."""
from __future__ import annotations
import io, contextlib, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from ft.api import compile_source
from ft.vm import VM

FIB22 = "F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(22))}\n"
SUM1E5 = "F main(){s=0 i=0 ~i<100000{s=s+i i=i+1} O(s)}\n"

def exec_best(src, expect, reps=7):
    mod = compile_source(src, base_dir=str(ROOT))
    # warm
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        VM(mod).run_main()
    assert expect in buf.getvalue(), f"{buf.getvalue()!r}"
    best = 1e9
    for _ in range(reps):
        buf = io.StringIO()
        t0 = time.perf_counter()
        with contextlib.redirect_stdout(buf):
            VM(mod).run_main()
        dt = (time.perf_counter() - t0) * 1000.0
        assert expect in buf.getvalue()
        best = min(best, dt)
    return best

if __name__ == "__main__":
    print(f"EXEC fib22   = {exec_best(FIB22, '17711'):.2f} ms")
    print(f"EXEC sum1e5  = {exec_best(SUM1E5, '4999950000'):.2f} ms")
