"""examples/gentask is the copyable gen_pipeline task template.

Pins the contract so it cannot rot: gold.ft must print exactly expected.txt,
and the dir must stay a valid single-task layout (prompt.md + expected.txt)
for `scripts/gen_pipeline.py --task-dir`.
"""
from __future__ import annotations

import contextlib
import io
import sys
from pathlib import Path

try:
    import pytest
except ImportError:
    class _Raises:
        def __init__(self, exc):
            self.exc = exc
            self.value = None
        def __enter__(self):
            return self
        def __exit__(self, et, ev, tb):
            if et is None:
                raise AssertionError(f"expected {self.exc}")
            if not issubclass(et, self.exc):
                return False
            self.value = ev
            return True

    class _PytestStub:
        @staticmethod
        def raises(exc):
            return _Raises(exc)

        class mark:
            @staticmethod
            def parametrize(*a, **k):
                def deco(f):
                    return f
                return deco

    pytest = _PytestStub()


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TASK = ROOT / "examples" / "gentask"


def _normalize(s: str) -> str:
    return s.replace("\r\n", "\n").rstrip("\n")


def test_task_layout():
    assert (TASK / "prompt.md").is_file()
    assert (TASK / "expected.txt").is_file()
    assert (TASK / "gold.ft").is_file()
    prompt = (TASK / "prompt.md").read_text(encoding="utf-8")
    assert "## Contract" in prompt
    assert "Expected stdout" in prompt


def test_gold_matches_expected():
    from ft.api import run_file

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run_file(str(TASK / "gold.ft"))
    got = _normalize(buf.getvalue())
    want = _normalize((TASK / "expected.txt").read_text(encoding="utf-8"))
    assert got == want, f"gold.stdout != expected\n--- got ---\n{got}\n--- want ---\n{want}"


def test_gen_pipeline_discovers_task():
    sys.path.insert(0, str(ROOT / "ft_bench" / "multimodel"))
    from pipeline_fix import discover_tasks  # noqa: PLC0415

    tasks = discover_tasks(TASK)
    assert len(tasks) == 1
    assert tasks[0]["id"] == "gentask"
    assert "rev_book:120" in tasks[0]["expected"]


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn) and not fn.__code__.co_argcount:
            fn()
            print("OK", name)
    print("all passed")
