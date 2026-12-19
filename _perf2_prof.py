"""Profile VM exec of fib22 to find hotspots."""
from __future__ import annotations
import cProfile, pstats, io, contextlib, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from ft.api import compile_source
from ft.vm import VM

FIB22 = "F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(22))}\n"

mod = compile_source(FIB22, base_dir=str(ROOT))
def runit():
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        VM(mod).run_main()
runit()  # warm
pr = cProfile.Profile()
pr.enable()
for _ in range(3):
    runit()
pr.disable()
s = io.StringIO()
ps = pstats.Stats(pr, stream=s).sort_stats("cumulative")
ps.print_stats(30)
print(s.getvalue())
