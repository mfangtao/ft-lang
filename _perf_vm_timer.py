"""Quick VM-only timer for fib(24) / sum 1e6 / str build (no subprocess)."""
import io, contextlib, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

FIB = "F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(24))}\n"
SUM = "F main(){s=0 i=0 ~i<1000000{s=s+i i=i+1} O(s)}\n"
STR = (
    "F main(){\n"
    "  s=\"\"\n"
    "  i=0\n"
    "  ~i<20000{ s=s+\"ab\" i=i+1 }\n"
    "  O(Z(s))\n"
    "}\n"
)

def run_once(src, expect):
    from ft.api import run
    t0 = time.perf_counter()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src, base_dir=str(ROOT))
    dt = (time.perf_counter() - t0) * 1000.0
    out = buf.getvalue().strip()
    assert out == expect, (out, expect)
    return dt

def best_of(src, expect, reps=3):
    best = None
    for _ in range(reps):
        dt = run_once(src, expect)
        if best is None or dt < best:
            best = dt
    return best

if __name__ == "__main__":
    fib = best_of(FIB, "46368")
    print(f"fib(24)   {fib:8.1f} ms")
    s = best_of(SUM, "499999500000")
    print(f"sum 1e6   {s:8.1f} ms")
    st = best_of(STR, "40000")
    print(f"str 2e4   {st:8.1f} ms")
