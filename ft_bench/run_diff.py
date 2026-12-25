"""VM-only runner for the 50 differential programs (no pytest required)."""
from __future__ import annotations

import contextlib
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# load PROGRAMS without importing pytest
src = (ROOT / "ft_tests" / "test_diff_backend.py").read_text(encoding="utf-8")
# drop pytest import and decorators so we can load PROGRAMS
lines = []
for line in src.splitlines(True):
    if line.startswith("import pytest") or line.startswith("@pytest"):
        continue
    if line.strip().startswith("pytest."):
        continue
    lines.append(line)
text = "".join(lines)
cut = text.find("def test_")
ns: dict = {"__name__": "x", "__file__": str(ROOT / "ft_tests" / "test_diff_backend.py")}
exec(compile(text[:cut] if cut >= 0 else text, "test_diff_backend.py", "exec"), ns)
PROGRAMS = ns["PROGRAMS"]

from ft.api import run


def run_ft(code: str) -> str:
    b = io.StringIO()
    with contextlib.redirect_stdout(b):
        run(code)
    return b.getvalue()


def main() -> int:
    ok = fail = 0
    for name, code in PROGRAMS:
        try:
            out = run_ft(code)
            # self-consistency: run twice
            if run_ft(code) != out:
                print("FAIL", name, "nondeterministic")
                fail += 1
            else:
                print("OK", name, repr(out[:60]))
                ok += 1
        except Exception as e:
            print("FAIL", name, e)
            fail += 1
    print(f"{ok} ok, {fail} fail, {len(PROGRAMS)} total")
    return 1 if fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
