"""Smoke tests for the `ft_examples/cli/logs.ft` example CLI.

Drives the real script through `ft run` in a scratch cwd and asserts the
observable contract: command stdout, exit codes, and the on-disk text files.
Fourth real-app form after todo (list records), inv (map inventory), and
notes (nested tags): plain-text log rotation via Read/App/Lines/Exist —
no JSON store at all.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "ft_examples" / "cli" / "logs.ft"
PY = sys.executable
_ENV = {**os.environ, "PYTHONPATH": str(ROOT)}


def run_logs(cwd: Path, *args: str) -> tuple[int, str]:
    r = subprocess.run(
        [PY, "-m", "ft", "run", str(LOGS), *args],
        cwd=str(cwd), env=_ENV, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    return r.returncode, (r.stdout or "")


def write_raw(cwd: Path, name: str, body: str) -> None:
    # .NET writer: PS 5.1 Set-Content defaults to UTF-16, which is not
    # what these tests mean by "a hand-edited text file".
    (cwd / name).write_text(body, encoding="utf-8", newline="")


def test_log_show_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_logs(cwd, "log", "hello world")
        assert code == 0 and "logged:1" in out
        code, out = run_logs(cwd, "log", "second line")
        assert code == 0 and "logged:2" in out
        code, out = run_logs(cwd, "show")
        assert code == 0
        assert "hello world" in out and "second line" in out
        code, out = run_logs(cwd, "lines")
        assert code == 0 and "lines:2" in out


def test_append_preserves_prior_lines():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_logs(cwd, "log", "first")
        run_logs(cwd, "log", "second")
        run_logs(cwd, "log", "third")
        code, out = run_logs(cwd, "show")
        lines = [ln for ln in out.splitlines() if ln]
        assert lines == ["first", "second", "third"]


def test_append_after_missing_trailing_newline():
    """Hand-edited app.log without a final newline must not glue lines."""
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        write_raw(cwd, "app.log", "solo")
        code, out = run_logs(cwd, "log", "next")
        assert code == 0 and "logged:2" in out
        code, out = run_logs(cwd, "show")
        lines = [ln for ln in out.splitlines() if ln]
        assert lines == ["solo", "next"]


def test_rotate_shifts_and_drops_oldest():
    """Four generations through KEEP=3: gen1 is dropped from app.log.3."""
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        for gen in ("g1", "g2", "g3", "g4"):
            run_logs(cwd, "log", gen)
            code, out = run_logs(cwd, "rotate")
            assert code == 0 and "rotated:1" in out, gen
        code, out = run_logs(cwd, "show")
        assert code == 0 and "(empty)" in out
        for n, expect, absent in (
            (1, "g4", "g3"),
            (2, "g3", "g2"),
            (3, "g2", "g1"),  # oldest (g1) was overwritten
        ):
            code, out = run_logs(cwd, "show", str(n))
            assert code == 0, n
            assert expect in out and absent not in out, (n, out)


def test_rotate_empty_is_noop():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_logs(cwd, "rotate")
        assert code == 0 and "rotated:0" in out
        assert not (cwd / "app.log").exists()
        assert not (cwd / "app.log.1").exists()
        run_logs(cwd, "log", "one")
        write_raw(cwd, "app.log", "")  # exists but zero lines
        code, out = run_logs(cwd, "rotate")
        assert code == 0 and "rotated:0" in out
        assert not (cwd / "app.log.1").exists()


def test_auto_threshold():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_logs(cwd, "auto")
        assert code == 0 and "rotated:0" in out  # 0 lines < default 50
        run_logs(cwd, "log", "one")
        code, out = run_logs(cwd, "auto", "2")
        assert code == 0 and "rotated:0" in out  # 1 < 2
        code, out = run_logs(cwd, "auto", "1")
        assert code == 0 and "rotated:1" in out  # 1 >= 1
        code, out = run_logs(cwd, "show")
        assert "(empty)" in out
        code, out = run_logs(cwd, "show", "1")
        assert "one" in out
        code, out = run_logs(cwd, "auto", "0")
        assert code == 2 and "bad max" in out
        code, out = run_logs(cwd, "auto", "abc")
        assert code == 2 and "bad max" in out
        code, out = run_logs(cwd, "auto", "1", "2")
        assert code == 2 and "takes [max]" in out


def test_show_missing_rotation_and_bad_n():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_logs(cwd, "show", "1")
        assert code == 1 and "no app.log.1" in out
        code, out = run_logs(cwd, "show", "0")
        assert code == 2 and "bad rotation" in out
        code, out = run_logs(cwd, "show", "abc")
        assert code == 2 and "bad rotation" in out
        code, out = run_logs(cwd, "show", "9")
        assert code == 2 and "bad rotation" in out
        code, out = run_logs(cwd, "show", "1", "2")
        assert code == 2 and "takes [n]" in out


def test_stats_counts_lines_bytes_rotations_stored():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_logs(cwd, "log", "aa")
        run_logs(cwd, "log", "bb")
        run_logs(cwd, "rotate")
        run_logs(cwd, "log", "cc")
        code, out = run_logs(cwd, "stats")
        assert code == 0
        assert "lines:1" in out          # current: cc\n
        assert "bytes:3" in out          # len("cc\n")
        assert "rotations:1" in out      # app.log.1 exists, .2 does not
        assert "stored:3" in out         # 1 current + 2 rotated
        # empty store: everything zeroes without creating files
        with tempfile.TemporaryDirectory() as d2:
            code, out = run_logs(Path(d2), "stats")
            assert code == 0
            assert "lines:0" in out and "bytes:0" in out
            assert "rotations:0" in out and "stored:0" in out


def test_error_paths_and_exit_codes():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_logs(cwd)
        assert code == 0 and "usage" in out
        code, out = run_logs(cwd, "frobnicate")
        assert code == 2 and "unknown command" in out
        code, out = run_logs(cwd, "log")
        assert code == 2 and "needs <text>" in out
        code, out = run_logs(cwd, "log", "")
        assert code == 2 and "empty line" in out
        code, out = run_logs(cwd, "lines", "x")
        assert code == 2 and "takes no args" in out
        code, out = run_logs(cwd, "rotate", "x")
        assert code == 2 and "takes no args" in out
        code, out = run_logs(cwd, "stats", "x")
        assert code == 2 and "takes no args" in out
        # current log missing is empty, not an error
        code, out = run_logs(cwd, "show")
        assert code == 0 and "(empty)" in out
        code, out = run_logs(cwd, "lines")
        assert code == 0 and "lines:0" in out


def test_file_layout_after_rotate():
    """Raw bytes: app.log.1 carries the old content; app.log is truncated."""
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_logs(cwd, "log", "alpha")
        run_logs(cwd, "log", "beta")
        run_logs(cwd, "rotate")
        assert (cwd / "app.log.1").read_text(encoding="utf-8") == "alpha\nbeta\n"
        assert (cwd / "app.log").read_text(encoding="utf-8") == ""
        assert not (cwd / "app.log.2").exists()


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
