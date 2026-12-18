"""Pipeline: check -> fmt -> run for an FT draft (thin wrapper over the ft CLI).

Usage:
    python ft_bench/gen_pipeline.py path/to/prog.ft
    python ft_bench/gen_pipeline.py path/to/prog.py   # pseudo/reference: run only

Prints a step-by-step report. Exit code 0 iff every applicable step passed.
"""
from __future__ import annotations

import contextlib
import io
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def run_step(name: str, fn) -> tuple[bool, str]:
    try:
        out = fn()
        return True, out
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def ft_check(path: Path) -> str:
    r = subprocess.run(
        [sys.executable, "-m", "ft", "check", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(ROOT),
    )
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip())
    return (r.stdout or "").strip() or "ok"


def ft_fmt(path: Path) -> str:
    r = subprocess.run(
        [sys.executable, "-m", "ft", "fmt", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(ROOT),
    )
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip())
    return r.stdout


def ft_run(path: Path) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        from ft.api import run_file

        run_file(str(path))
    return buf.getvalue()


def py_run(path: Path) -> str:
    r = subprocess.run(
        [sys.executable, str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(ROOT),
    )
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip())
    return r.stdout


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    path = Path(sys.argv[1]).resolve()
    if not path.exists():
        print(f"report: MISSING {path}")
        return 2

    steps: list[tuple[str, bool, str]] = []
    if path.suffix == ".ft":
        steps.append(("check", *run_step("check", lambda: ft_check(path))))
        steps.append(("fmt", *run_step("fmt", lambda: ft_fmt(path))))
        steps.append(("run", *run_step("run", lambda: ft_run(path))))
    elif path.suffix == ".py":
        steps.append(("run-pseudo", *run_step("run-pseudo", lambda: py_run(path))))
    else:
        print(f"report: unsupported extension {path.suffix} (want .ft or .py)")
        return 2

    print(f"== pipeline report: {path.name} ==")
    for name, ok, out in steps:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")
        for line in (out if ok else out).splitlines() or [""]:
            print(f"    {line}")
    all_ok = all(ok for _, ok, _ in steps)
    print(f"== overall: {'PASS' if all_ok else 'FAIL'} ==")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
