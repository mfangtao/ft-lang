"""Smoke tests for the `ft_examples/cli/notes.ft` example CLI.

Drives the real script through `ft run` in a scratch cwd and asserts the
observable contract: command stdout, exit codes, and the JSON store shape.
Third real-app form after todo.ft (list records) and inv.ft (map inventory):
nested per-note tag lists, membership filter, and tag frequency aggregation.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTES = ROOT / "ft_examples" / "cli" / "notes.ft"
PY = sys.executable
_ENV = {**os.environ, "PYTHONPATH": str(ROOT)}


def run_notes(cwd: Path, *args: str) -> tuple[int, str]:
    r = subprocess.run(
        [PY, "-m", "ft", "run", str(NOTES), *args],
        cwd=str(cwd), env=_ENV, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    return r.returncode, (r.stdout or "")


def test_add_list_roundtrip_with_tags():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_notes(cwd, "add", "write docs", "work,urgent")
        assert code == 0 and "added:1 tags:work,urgent" in out
        code, out = run_notes(cwd, "add", "buy milk", "home")
        assert code == 0 and "added:2 tags:home" in out
        code, out = run_notes(cwd, "add", "no tags here")
        assert code == 0 and "added:3 tags:" in out
        code, out = run_notes(cwd, "list")
        assert code == 0
        assert "1 [work,urgent] write docs" in out
        assert "2 [home] buy milk" in out
        assert "3 [-] no tags here" in out


def test_list_filter_by_tag():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_notes(cwd, "add", "alpha", "work")
        run_notes(cwd, "add", "beta", "home")
        run_notes(cwd, "add", "gamma", "work,home")
        code, out = run_notes(cwd, "list", "work")
        assert code == 0
        assert "alpha" in out and "gamma" in out and "beta" not in out
        assert "work_count" not in out  # plain list lines only
        code, out = run_notes(cwd, "list", "nope")
        assert code == 0 and "(empty)" in out
        code, out = run_notes(cwd, "list", "home")
        assert "beta" in out and "gamma" in out and "alpha" not in out


def test_tag_untag_persists():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_notes(cwd, "add", "hello", "a")
        code, out = run_notes(cwd, "tag", "1", "b")
        assert code == 0 and "tagged:1 b" in out
        code, out = run_notes(cwd, "list", "b")
        assert "hello" in out and "1 [a,b] hello" in out
        code, out = run_notes(cwd, "tag", "1", "b")
        assert code == 1 and "already tagged 1 b" in out
        code, out = run_notes(cwd, "untag", "1", "a")
        assert code == 0 and "untagged:1 a" in out
        code, out = run_notes(cwd, "list")
        assert "1 [b] hello" in out
        code, out = run_notes(cwd, "untag", "1", "zzz")
        assert code == 1 and "no tag 1 zzz" in out
        data = json.loads((cwd / "notes.json").read_text(encoding="utf-8"))
        assert data["notes"][0]["tags"] == ["b"]


def test_rm_and_empty_list():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_notes(cwd, "list")
        assert code == 0 and "(empty)" in out
        run_notes(cwd, "add", "keep", "k")
        run_notes(cwd, "add", "drop", "d")
        code, out = run_notes(cwd, "rm", "2")
        assert code == 0 and "rm:2" in out
        code, out = run_notes(cwd, "list")
        assert "keep" in out and "drop" not in out
        code, out = run_notes(cwd, "stats")
        assert code == 0
        assert "total:1" in out


def test_tags_and_stats_aggregation():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_notes(cwd, "add", "n1", "work,home")
        run_notes(cwd, "add", "n2", "work")
        run_notes(cwd, "add", "n3", "work")
        code, out = run_notes(cwd, "tags")
        assert code == 0
        assert "home:1" in out
        assert "work:3" in out
        # sorted by tag name: home before work
        assert out.index("home:") < out.index("work:")
        code, out = run_notes(cwd, "stats")
        assert "total:3" in out
        assert "tagged:3" in out
        assert "tags:2" in out


def test_store_json_shape():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_notes(cwd, "add", "alpha", "x,y")
        run_notes(cwd, "add", "beta")
        data = json.loads((cwd / "notes.json").read_text(encoding="utf-8"))
        assert data["v"] == 1
        assert data["next"] == 3
        assert [n["id"] for n in data["notes"]] == [1, 2]
        assert data["notes"][0]["text"] == "alpha"
        assert data["notes"][0]["tags"] == ["x", "y"]
        assert data["notes"][1]["tags"] == []


def test_error_paths_and_exit_codes():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_notes(cwd)
        assert code == 0 and "usage" in out
        code, out = run_notes(cwd, "frobnicate")
        assert code == 2 and "unknown command" in out
        code, out = run_notes(cwd, "add")
        assert code == 2 and "needs <text>" in out
        code, out = run_notes(cwd, "rm", "abc")
        assert code == 2 and "bad id" in out
        code, out = run_notes(cwd, "rm")
        assert code == 2 and "rm needs <id>" in out
        code, out = run_notes(cwd, "rm", "99")
        assert code == 1 and "no note 99" in out
        code, out = run_notes(cwd, "tag")
        assert code == 2 and "tag needs <id> <tag>" in out
        code, out = run_notes(cwd, "tag", "1", "t")
        assert code == 1 and "no note 1" in out
        code, out = run_notes(cwd, "untag", "1", "t")
        assert code == 1 and "no note 1" in out
        run_notes(cwd, "add", "x")
        code, out = run_notes(cwd, "tag", "1", "  ")
        assert code == 2 and "empty tag" in out
        code, out = run_notes(cwd, "untag", "1", "  ")
        assert code == 2 and "empty tag" in out


def test_corrupt_store_recovers():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        (cwd / "notes.json").write_text("{not json", encoding="utf-8")
        code, out = run_notes(cwd, "list")
        assert code == 0 and "(empty)" in out
        code, out = run_notes(cwd, "add", "recovered", "r")
        assert code == 0 and "added:1 tags:r" in out
        data = json.loads((cwd / "notes.json").read_text(encoding="utf-8"))
        assert data["notes"][0]["text"] == "recovered"


def test_bad_note_shape_falls_back():
    """Per-note shape validation: a bad entry blanks the whole store."""
    cases = [
        '{"v":1,"next":1,"notes":"oops"}',
        '{"v":1,"next":1,"notes":[{"id":1,"text":"t"}]}',
        '{"v":1,"next":1,"notes":[{"id":"x","text":"t","tags":[]}]}',
        '{"v":1,"next":1,"notes":[{"id":1,"text":1,"tags":[]}]}',
        '{"v":1,"next":1,"notes":[{"id":1,"text":"t","tags":"a"}]}',
        '{"v":1,"next":1,"notes":[{"id":1,"text":"t","tags":[1]}]}',
        '{"v":1,"next":1,"notes":["not-a-map"]}',
    ]
    for body in cases:
        with tempfile.TemporaryDirectory() as d:
            cwd = Path(d)
            (cwd / "notes.json").write_text(body, encoding="utf-8")
            code, out = run_notes(cwd, "list")
            assert code == 0 and "(empty)" in out, body


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
