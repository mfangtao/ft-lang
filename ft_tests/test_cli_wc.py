"""Smoke tests for the `ft_examples/cli/wc.ft` example CLI.

Drives the real script through `ft run` in a scratch cwd and asserts the
observable contract: command stdout, exit codes, and the on-disk corpus.
Fifth real-app form after todo (list records), inv (map inventory), notes
(nested tags), and logs (plain-text rotation): a derived frequency map —
tokenize + fold + SrtK top-N ranking over an append-only corpus.txt.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WC = ROOT / "ft_examples" / "cli" / "wc.ft"
PY = sys.executable
_ENV = {**os.environ, "PYTHONPATH": str(ROOT)}


def run_wc(cwd: Path, *args: str) -> tuple[int, str]:
    r = subprocess.run(
        [PY, "-m", "ft", "run", str(WC), *args],
        cwd=str(cwd), env=_ENV, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    return r.returncode, (r.stdout or "")


def write_raw(cwd: Path, name: str, body: str) -> None:
    # .NET writer: PS 5.1 Set-Content defaults to UTF-16, which is not
    # what these tests mean by "a hand-edited text file".
    (cwd / name).write_text(body, encoding="utf-8", newline="")


def test_add_stats_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_wc(cwd, "add", "the cat sat")
        assert code == 0 and "added:1" in out
        code, out = run_wc(cwd, "add", "the dog sat")
        assert code == 0 and "added:2" in out
        code, out = run_wc(cwd, "stats")
        assert code == 0
        assert "lines:2" in out
        assert "words:6" in out
        assert "uniq:4" in out  # the, cat, sat, dog
        assert (cwd / "corpus.txt").exists()


def test_count_case_insensitive():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_wc(cwd, "add", "The cat and the Cat")
        code, out = run_wc(cwd, "count", "THE")
        assert code == 0 and "the:2" in out
        code, out = run_wc(cwd, "count", "Cat")
        assert code == 0 and "cat:2" in out
        code, out = run_wc(cwd, "count", "missing")
        assert code == 1 and "missing:0" in out


def test_punctuation_and_case_stripping():
    """Tokenizer blanks punctuation: hello, world! hello. → hello:2 world:1."""
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_wc(cwd, "add", "Hello, world! hello.")
        code, out = run_wc(cwd, "count", "hello")
        assert code == 0 and "hello:2" in out
        code, out = run_wc(cwd, "count", "world")
        assert code == 0 and "world:1" in out
        code, out = run_wc(cwd, "count", "hello.")
        assert code == 0 and "hello:2" in out  # query is tokenized too
        code, out = run_wc(cwd, "stats")
        assert "words:3" in out and "uniq:2" in out


def test_top_orders_by_count_then_word():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_wc(cwd, "add", "b a c a b a")
        code, out = run_wc(cwd, "top", "3")
        assert code == 0
        lines = [ln for ln in out.splitlines() if ln]
        assert lines == ["a:3", "b:2", "c:1"]
        # equal counts tie-break alphabetically: b < cat < the
        run_wc(cwd, "add", "the cat and the Cat")
        code, out = run_wc(cwd, "top")
        lines = [ln for ln in out.splitlines() if ln]
        assert lines == ["a:3", "b:2", "cat:2", "the:2", "and:1", "c:1"]


def test_top_clamps_to_unique_count():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_wc(cwd, "add", "x y")
        code, out = run_wc(cwd, "top", "99")
        assert code == 0
        lines = [ln for ln in out.splitlines() if ln]
        assert lines == ["x:1", "y:1"]  # only 2 unique words exist


def test_top_bad_number_and_arity():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_wc(cwd, "top", "0")
        assert code == 2 and "bad n" in out
        code, out = run_wc(cwd, "top", "abc")
        assert code == 2 and "bad n" in out
        code, out = run_wc(cwd, "top", "1", "2")
        assert code == 2 and "takes [n]" in out


def test_empty_corpus_paths():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_wc(cwd, "stats")
        assert code == 0
        assert "lines:0" in out and "words:0" in out and "uniq:0" in out
        code, out = run_wc(cwd, "top")
        assert code == 0 and "(empty)" in out
        code, out = run_wc(cwd, "uniq")
        assert code == 0 and "uniq:0" in out
        code, out = run_wc(cwd, "count", "anything")
        assert code == 1 and "anything:0" in out


def test_hand_edited_corpus_without_trailing_newline():
    """A hand-edited corpus.txt without a final newline must not glue lines."""
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        write_raw(cwd, "corpus.txt", "solo words here")
        code, out = run_wc(cwd, "add", "next line")
        assert code == 0 and "added:2" in out
        code, out = run_wc(cwd, "stats")
        assert "lines:2" in out
        code, out = run_wc(cwd, "count", "solo")
        assert code == 0 and "solo:1" in out
        code, out = run_wc(cwd, "count", "next")
        assert code == 0 and "next:1" in out
        raw = (cwd / "corpus.txt").read_text(encoding="utf-8")
        assert raw == "solo words here\nnext line\n"


def test_uniq_tracks_distinct_words():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_wc(cwd, "add", "a a a")
        code, out = run_wc(cwd, "uniq")
        assert code == 0 and "uniq:1" in out
        run_wc(cwd, "add", "b a")
        code, out = run_wc(cwd, "uniq")
        assert code == 0 and "uniq:2" in out
        code, out = run_wc(cwd, "uniq", "x")
        assert code == 2 and "takes no args" in out


def test_error_paths_and_exit_codes():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        code, out = run_wc(cwd)
        assert code == 0 and "usage" in out
        code, out = run_wc(cwd, "frobnicate")
        assert code == 2 and "unknown command" in out
        code, out = run_wc(cwd, "add")
        assert code == 2 and "needs <text>" in out
        code, out = run_wc(cwd, "add", "")
        assert code == 2 and "empty text" in out
        code, out = run_wc(cwd, "count")
        assert code == 2 and "takes <word>" in out
        code, out = run_wc(cwd, "count", "...")
        assert code == 2 and "empty word" in out
        code, out = run_wc(cwd, "stats", "x")
        assert code == 2 and "takes no args" in out


def test_file_layout_after_adds():
    """Raw bytes: each add appends one newline-terminated line."""
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        run_wc(cwd, "add", "alpha beta")
        run_wc(cwd, "add", "beta gamma")
        raw = (cwd / "corpus.txt").read_text(encoding="utf-8")
        assert raw == "alpha beta\nbeta gamma\n"
        code, out = run_wc(cwd, "count", "beta")
        assert code == 0 and "beta:2" in out


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
