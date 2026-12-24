"""Benchmark the `.ftc` bytecode cache: cold vs second run (ROADMAP30_B #33).

Usage:
    python ft_bench/ftc_bench.py

Prints a markdown comparison table (in-process run_file and subprocess
`ft run` wall clock, best-of-3 each). Cold clears the cache dir before
every rep; warm primes once then times cache hits.
"""
from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

REPS = 3


def gen_big(n: int = 2000) -> str:
    lines = [f"F f{i}(a: n) n = a*{(i % 97) + 1}+{i % 13}" for i in range(n)]
    lines.append("F main(){O(1)}")
    return "\n".join(lines) + "\n"


def _clear(d: Path) -> None:
    for f in d.glob("*.ftc"):
        f.unlink()


def _time_inproc(src: Path, cdir: Path, cold: bool) -> float:
    from ft.api import run_file
    best = float("inf")
    for _ in range(REPS):
        if cold:
            _clear(cdir)
        buf = io.StringIO()
        t0 = time.perf_counter()
        with contextlib.redirect_stdout(buf):
            run_file(str(src))
        dt = (time.perf_counter() - t0) * 1000.0
        best = min(best, dt)
    return best


def _time_subproc(src: Path, cdir: Path, cold: bool) -> float:
    env = dict(os.environ, FT_CACHE_DIR=str(cdir))
    env.pop("FT_NOCACHE", None)
    best = float("inf")
    for _ in range(REPS):
        if cold:
            _clear(cdir)
        t0 = time.perf_counter()
        r = subprocess.run(
            [sys.executable, "-m", "ft", "run", str(src)],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
            env=env, timeout=120,
        )
        dt = (time.perf_counter() - t0) * 1000.0
        if r.returncode != 0:
            raise RuntimeError(f"run failed: {r.stderr[:400]}")
        best = min(best, dt)
    return best


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cdir = td / "cache"
        cdir.mkdir()
        proj = td / "proj"
        proj.mkdir()
        big = proj / "big.ft"
        big.write_text(gen_big(2000), encoding="utf-8")
        hello = ROOT / "ft_examples" / "hello.ft"

        # in-process run_file reads the same env var as the subprocess
        saved_dir = os.environ.get("FT_CACHE_DIR")
        saved_nc = os.environ.pop("FT_NOCACHE", None)
        os.environ["FT_CACHE_DIR"] = str(cdir)
        try:
            rows = []
            for label, path in (("合成 2000 函数", big), ("hello.ft", hello)):
                cold_ip = _time_inproc(path, cdir, cold=True)
                warm_ip = _time_inproc(path, cdir, cold=False)
                rows.append((f"{label} · 进程内", cold_ip, warm_ip))
                cold_sp = _time_subproc(path, cdir, cold=True)
                warm_sp = _time_subproc(path, cdir, cold=False)
                rows.append((f"{label} · 子进程墙钟", cold_sp, warm_sp))
        finally:
            if saved_dir is None:
                os.environ.pop("FT_CACHE_DIR", None)
            else:
                os.environ["FT_CACHE_DIR"] = saved_dir
            if saved_nc is not None:
                os.environ["FT_NOCACHE"] = saved_nc

        print("| 场景 | 冷 run（无缓存） | 二次 run（缓存命中） | 加速 |")
        print("|---|---|---|---|")
        for label, cold, warm in rows:
            speedup = cold / warm if warm > 0 else float("inf")
            print(f"| {label} | {cold:.1f} ms | {warm:.1f} ms | {speedup:.2f}× |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
