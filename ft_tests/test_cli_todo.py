"""Smoke tests for the `ft_examples/cli/todo.ft` example CLI.

Drives the real script through `ft run` in a scratch cwd and asserts the
observable contract: command stdout, exit codes, and the JSON store shape.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TODO = ROOT / "ft_examples" / "cli" / "todo.ft"
PY = sys.executable
_ENV = {**os.environ, "PYTHONPATH": str(ROOT)}


def run_todo(cwd: Path, *args: str) -> tuple[int, str]:
    r = subprocess.run(
        [PY, "-m", "ft", "run", str(TODO), *args],
        cwd=str(cwd), env=_ENV, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    return r.returncode, (r.stdout or "")


def test_add_list_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_todo(cwd, "add", "write docs")
        assert code == 0 and "added:1" in out
        code, out = run_todo(cwd, "add", "add tests")
        assert code == 0 and "added:2" in out
        code, out = run_todo(cwd, "list")
        assert code == 0
        assert "[ ] 1 write docs" in out
        assert "[ ] 2 add tests" in out


def test_done_flips_persistently():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_todo(cwd, "add", "alpha")
        run_todo(cwd, "add", "beta")
        code, out = run_todo(cwd, "done", "1")
        assert code == 0 and "done:1" in out
        code, out = run_todo(cwd, "list")
        assert "[x] 1 alpha" in out and "[ ] 2 beta" in out
        code, out = run_todo(cwd, "stats")
        assert "total:2" in out and "done:1" in out and "pending:1" in out


def test_rm_and_clear():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_todo(cwd, "add", "keep")
        run_todo(cwd, "add", "drop")
        code, out = run_todo(cwd, "rm", "2")
        assert code == 0 and "rm:2" in out
        code, out = run_todo(cwd, "list")
        assert "drop" not in out and "keep" in out
        run_todo(cwd, "done", "1")
        code, out = run_todo(cwd, "clear")
        assert code == 0 and "cleared:1" in out
        code, out = run_todo(cwd, "list")
        assert "(empty)" in out


def test_store_json_shape():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_todo(cwd, "add", "one")
        run_todo(cwd, "add", "two")
        data = json.loads((cwd / "todo.json").read_text(encoding="utf-8"))
        assert data["next"] == 3
        assert [it["id"] for it in data["items"]] == [1, 2]
        assert all(it["done"] is False for it in data["items"])


def test_error_paths_and_exit_codes():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_todo(cwd)
        assert code == 0 and "usage" in out
        code, out = run_todo(cwd, "frobnicate")
        assert code == 2 and "unknown command" in out
        code, out = run_todo(cwd, "done")
        assert code == 2 and "needs <id>" in out
        code, out = run_todo(cwd, "done", "abc")
        assert code == 2 and "bad id" in out
        code, out = run_todo(cwd, "done", "99")
        assert code == 1 and "no todo 99" in out
        code, out = run_todo(cwd, "add")
        assert code == 2 and "needs more arguments" in out
        code, out = run_todo(cwd, "rm", "7")
        assert code == 1 and "no todo 7" in out


def test_corrupt_store_recovers():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        (cwd / "todo.json").write_text("{not json", encoding="utf-8")
        code, out = run_todo(cwd, "list")
        assert code == 0 and "(empty)" in out
        code, out = run_todo(cwd, "add", "recovered")
        assert code == 0 and "added:1" in out
        data = json.loads((cwd / "todo.json").read_text(encoding="utf-8"))
        assert data["items"][0]["text"] == "recovered"


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
