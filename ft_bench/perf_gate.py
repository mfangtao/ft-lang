"""Performance regression gate for the FT VM (ACCEPTANCE X3 #420).

Times an in-process fib(22) run (compile + execute) and fails when the
best-of-N wall time exceeds a limit. Limits are deliberately loose
(local 200 ms / CI 400 ms vs ~85 ms measured baseline) so the gate only
trips on real regressions (e.g. losing superop/shape fusion), never on
runner noise. Override with ``FT_PERF_GATE_MS``.

Usage:
    python ft_bench/perf_gate.py
    FT_PERF_GATE_MS=50 python ft_bench/perf_gate.py   # stricter limit

Exit codes: 0 pass, 1 regression (or wrong output).
"""
from __future__ import annotations

import contextlib
import io
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FIB22 = "F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(22))}\n"
EXPECTED = "17711"

LIMIT_LOCAL_MS = 200.0
LIMIT_CI_MS = 400.0


def gate_limit(env: dict | None = None) -> float:
    """Gate limit in ms: FT_PERF_GATE_MS override, else CI 400 / local 200."""
    env = os.environ if env is None else env
    raw = str(env.get("FT_PERF_GATE_MS", "")).strip()
    if raw:
        return float(raw)
    if env.get("GITHUB_ACTIONS") or env.get("CI"):
        return LIMIT_CI_MS
    return LIMIT_LOCAL_MS


def fib22_ms(reps: int = 5, warmup: int = 1) -> float:
    """Best-of-reps in-process fib(22) wall time in ms; validates output."""
    from ft.api import run

    def once() -> float:
        buf = io.StringIO()
        t0 = time.perf_counter()
        with contextlib.redirect_stdout(buf):
            run(FIB22, base_dir=str(ROOT))
        elapsed = (time.perf_counter() - t0) * 1000.0
        out = buf.getvalue().strip()
        if out != EXPECTED:
            raise RuntimeError(f"fib22 wrong output: {out!r} (want {EXPECTED})")
        return elapsed

    for _ in range(warmup):
        once()
    return min(once() for _ in range(reps))


def run_gate(reps: int = 5, env: dict | None = None) -> tuple[bool, float, float]:
    """Returns (passed, best_ms, limit_ms)."""
    limit = gate_limit(env)
    best = fib22_ms(reps=reps)
    return best < limit, best, limit


def main(argv: list[str] | None = None) -> int:
    try:
        passed, best, limit = run_gate()
    except RuntimeError as e:
        print(f"FAIL perf_gate {e}")
        return 1
    status = "PASS" if passed else "FAIL"
    print(f"{status} perf_gate fib22 best={best:.1f} ms limit={limit:.1f} ms")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
