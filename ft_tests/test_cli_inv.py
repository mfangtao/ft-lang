"""Smoke tests for the `ft_examples/cli/inv.ft` example CLI.

Drives the real script through `ft run` in a scratch cwd and asserts the
observable contract: command stdout, exit codes, and the JSON store shape.
Complements `ft_tests.test_cli_todo` with the map-keyed inventory form:
numeric fields, aggregation commands, and per-item shape validation.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INV = ROOT / "ft_examples" / "cli" / "inv.ft"
PY = sys.executable
_ENV = {**os.environ, "PYTHONPATH": str(ROOT)}


def run_inv(cwd: Path, *args: str) -> tuple[int, str]:
    r = subprocess.run(
        [PY, "-m", "ft", "run", str(INV), *args],
        cwd=str(cwd), env=_ENV, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    return r.returncode, (r.stdout or "")


def test_add_list_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_inv(cwd, "add", "apple", "5", "2.5")
        assert code == 0 and "added:apple qty:5" in out
        code, out = run_inv(cwd, "add", "banana", "2", "1.5")
        assert code == 0 and "added:banana qty:2" in out
        code, out = run_inv(cwd, "list")
        assert code == 0
        assert "apple qty=5 price=2.5" in out
        assert "banana qty=2 price=1.5" in out
        # list is sorted by name
        assert out.index("apple") < out.index("banana")


def test_stock_in_out_persists():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_inv(cwd, "add", "apple", "5", "2.5")
        code, out = run_inv(cwd, "in", "apple", "3")
        assert code == 0 and "in:apple qty:8" in out
        code, out = run_inv(cwd, "out", "apple", "2")
        assert code == 0 and "out:apple qty:6" in out
        code, out = run_inv(cwd, "list")
        assert "apple qty=6 price=2.5" in out
        code, out = run_inv(cwd, "out", "apple", "99")
        assert code == 1 and "insufficient apple" in out


def test_low_value_stats():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_inv(cwd, "add", "apple", "5", "2.5")
        run_inv(cwd, "add", "banana", "2", "1.5")
        run_inv(cwd, "add", "cherry", "9", "1")
        code, out = run_inv(cwd, "low", "3")
        assert code == 0
        assert "low:banana qty:2" in out
        assert "low_count:1" in out
        assert "apple" not in out
        code, out = run_inv(cwd, "low")
        assert code == 0 and "low_count:1" in out
        code, out = run_inv(cwd, "value")
        assert code == 0 and "value:24.5" in out
        code, out = run_inv(cwd, "stats")
        assert code == 0
        assert "items:3" in out
        assert "units:16" in out
        assert "value:24.5" in out


def test_rm_and_empty_list():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_inv(cwd, "list")
        assert code == 0 and "(empty)" in out
        run_inv(cwd, "add", "apple", "5", "2.5")
        run_inv(cwd, "add", "banana", "2", "1.5")
        code, out = run_inv(cwd, "rm", "banana")
        assert code == 0 and "rm:banana" in out
        code, out = run_inv(cwd, "list")
        assert "apple" in out and "banana" not in out
        code, out = run_inv(cwd, "stats")
        assert "items:1" in out


def test_store_json_shape():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_inv(cwd, "add", "apple", "5", "2.5")
        run_inv(cwd, "add", "banana", "2")
        data = json.loads((cwd / "inv.json").read_text(encoding="utf-8"))
        assert data["v"] == 1
        assert set(data["items"].keys()) == {"apple", "banana"}
        assert data["items"]["apple"] == {"qty": 5, "price": 2.5}
        # price defaults to 0 when omitted
        assert data["items"]["banana"]["qty"] == 2
        assert data["items"]["banana"]["price"] == 0


def test_error_paths_and_exit_codes():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_inv(cwd)
        assert code == 0 and "usage" in out
        code, out = run_inv(cwd, "frobnicate")
        assert code == 2 and "unknown command" in out
        code, out = run_inv(cwd, "add")
        assert code == 2 and "needs more arguments" in out
        code, out = run_inv(cwd, "add", "x", "abc")
        assert code == 2 and "bad qty" in out
        code, out = run_inv(cwd, "add", "x", "-2")
        assert code == 2 and "bad qty" in out
        code, out = run_inv(cwd, "add", "x", "1", "zzz")
        assert code == 2 and "bad price" in out
        code, out = run_inv(cwd, "add", "x", "1", "-3")
        assert code == 2 and "bad price" in out
        run_inv(cwd, "add", "apple", "1")
        code, out = run_inv(cwd, "add", "apple", "1")
        assert code == 1 and "exists apple" in out
        code, out = run_inv(cwd, "in", "zz", "1")
        assert code == 1 and "no item zz" in out
        code, out = run_inv(cwd, "out", "zz", "1")
        assert code == 1 and "no item zz" in out
        code, out = run_inv(cwd, "rm", "zz")
        assert code == 1 and "no item zz" in out
        code, out = run_inv(cwd, "rm")
        assert code == 2 and "rm needs <name>" in out
        code, out = run_inv(cwd, "low", "abc")
        assert code == 2 and "bad threshold" in out


def test_corrupt_store_recovers():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        (cwd / "inv.json").write_text("{not json", encoding="utf-8")
        code, out = run_inv(cwd, "list")
        assert code == 0 and "(empty)" in out
        code, out = run_inv(cwd, "add", "recovered", "1", "1")
        assert code == 0 and "added:recovered qty:1" in out
        data = json.loads((cwd / "inv.json").read_text(encoding="utf-8"))
        assert data["items"]["recovered"]["qty"] == 1


def test_bad_item_shape_falls_back():
    """Per-item shape validation: a bad entry blanks the whole store."""
    cases = [
        '{"v":1,"items":"oops"}',
        '{"v":1,"items":{"a":{"qty":"x","price":1}}}',
        '{"v":1,"items":{"a":{"qty":1}}}',
        '{"v":1,"items":{"a":{"price":1}}}',
        '{"v":1,"items":{"a":"not-a-map"}}',
    ]
    for body in cases:
        with tempfile.TemporaryDirectory() as d:
            cwd = Path(d)
            (cwd / "inv.json").write_text(body, encoding="utf-8")
            code, out = run_inv(cwd, "list")
            assert code == 0 and "(empty)" in out, body


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
