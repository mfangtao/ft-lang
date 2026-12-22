"""A/B micro-bench for _exec_tern_s (shapes 2-5) + fib (shape 1) reference.

Usage: python ft_bench/_bench_tern_s.py
Prints best-of-5 in-process ms per workload.
"""
from __future__ import annotations

import contextlib
import io
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft.api import run  # noqa: E402

WORKLOADS = [
    # (label, src)
    ("shape1 fib22", "F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(22))}"),
    # shape 3: base-case heavy (op1+op2 return) — the sunk hot path
    ("shape3 base x40k", "F f(n)=n<2?n:f(n-1)\nF main(){i=0 t=0 ~i<40000{t=t+f(1) i=i+1} O(t)}"),
    # shape 3: recursive case (call block)
    ("shape3 rec x50", "F f(n)=n<2?n:f(n-1)\nF main(){i=0 t=0 ~i<50{t=t+f(150) i=i+1} O(t)}"),
    # shape 5: accumulator — base + call mix
    ("shape5 s200", "F s(n)=n<1?n:n+s(n-1)\nF main(){O(s(200))}"),
    # shape 2: double-call tail (depth-once target)
    ("shape2 g x300", "F e(n)=n<2?n:e(n-1)\nF g(n)=e(n-1)+e(n-2)\nF main(){i=0 t=0 ~i<300{t=t+g(18) i=i+1} O(t)}"),
    # shape 4: tos op call (always call block)
    ("shape4 a x60k", "F h(x)=x+1\nF a(n)=n+h(n)\nF main(){i=0 t=0 ~i<60000{t=t+a(5) i=i+1} O(t)}"),
]


def bench_one(src: str, reps: int = 5) -> float:
    best = 1e18
    for _ in range(reps):
        buf = io.StringIO()
        t0 = time.perf_counter()
        with contextlib.redirect_stdout(buf):
            run(src, base_dir=str(ROOT))
        dt = time.perf_counter() - t0
        out = buf.getvalue().strip()
        if not out:
            raise SystemExit("empty output for: " + src[:60])
        best = min(best, dt)
    return best * 1000.0


def main() -> int:
    for label, src in WORKLOADS:
        ms = bench_one(src)
        print(f"{label:24s} {ms:8.2f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
