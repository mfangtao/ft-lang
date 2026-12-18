"""CRLF content round-trip + paths with spaces (item 283).

Read/Write/App use newline="" so CRLF is preserved byte-for-byte on every
platform (no universal-newline translation). Lines splits on \\n and strips a
trailing \\r per line.
"""
from __future__ import annotations

import contextlib
import io
import tempfile
from pathlib import Path

from ft.api import run
from ft.errors import FTError


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


def _p(path: Path) -> str:
    """FT string literal for a filesystem path (escape backslashes)."""
    return path.as_posix().replace("\\", "\\\\")


def test_crlf_write_read_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "crlf.txt"
        src = (
            'F main(){'
            'O(Write("%s","a\\r\\nb\\r\\n"))'
            ' O(Read("%s"))'
            '}' % (_p(p), _p(p))
        )
        out = run_capture(src)
        assert "true" in out
        # exact CRLF preserved (no LF folding, no extra CR)
        assert p.read_bytes() == b"a\r\nb\r\n"
        assert "a\r\nb\r\n" in out


def test_lf_stays_lf():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "lf.txt"
        src = 'F main(){O(Write("%s","a\\nb\\n")) O(Read("%s"))}' % (_p(p), _p(p))
        out = run_capture(src)
        assert p.read_bytes() == b"a\nb\n"
        assert "a\nb\n" in out


def test_app_preserves_crlf():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "app.txt"
        src = (
            'F main(){'
            'Write("%s","a\\r\\n")'
            ' O(App("%s","b\\r\\n"))'
            ' O(Read("%s"))'
            '}' % (_p(p), _p(p), _p(p))
        )
        out = run_capture(src)
        assert "true" in out
        assert p.read_bytes() == b"a\r\nb\r\n"


def test_path_with_spaces():
    with tempfile.TemporaryDirectory() as d:
        sub = Path(d) / "my dir"
        sub.mkdir()
        p = sub / "my file name.txt"
        src = (
            'F main(){'
            'O(Exist("%s"))'
            ' O(Write("%s","hello world"))'
            ' O(Exist("%s"))'
            ' O(Read("%s"))'
            ' O(App("%s","!"))'
            ' O(Read("%s"))'
            '}' % (_p(p), _p(p), _p(p), _p(p), _p(p), _p(p))
        )
        out = run_capture(src)
        assert "false" in out
        assert "true" in out
        assert "hello world" in out
        assert "hello world!" in out


def test_path_with_spaces_and_crlf():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "dir with space" / "a b c.txt"
        p.parent.mkdir()
        src = (
            'F main(){'
            'Write("%s","x\\r\\ny\\r\\n")'
            ' O(Read("%s"))'
            '}' % (_p(p), _p(p))
        )
        out = run_capture(src)
        assert p.read_bytes() == b"x\r\ny\r\n"
        assert "x\r\ny\r\n" in out


def test_lines_strips_crlf_cr():
    out = run_capture('F main(){O(Lines("a\\r\\nb\\r\\n")) O(Z(Lines("a\\r\\nb\\r\\n")))}')
    assert "[a,b]" in out
    assert "2" in out


def test_lines_lf_and_empty():
    out = run_capture('F main(){O(Lines("a\\nb\\n")) O(Lines("")) O(Lines("solo"))}')
    assert "[a,b]" in out
    assert "[]" in out
    assert "[solo]" in out


def test_read_missing_returns_null():
    out = run_capture('F main(){O(Read("no such file here.txt"))}')
    assert "null" in out


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
