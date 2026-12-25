"""`ft watch` tests: snapshot, watch set, loop re-run, CLI wiring."""
from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft.cli import main
from ft.watch import run_program, snapshot, watch_files, watch_loop


def _write(d: Path, files: dict) -> str:
    for name, src in files.items():
        (d / name).write_text(src, encoding="utf-8")
    return str(d / "main.ft")


def _touch_change(p: Path, src: str) -> None:
    """Rewrite `p` and force mtime to advance.

    Windows (and some network FS) timestamp quanta can swallow a same-size
    rewrite that lands in the same tick as the previous write — the
    (mtime_ns, size) snapshot then looks unchanged. Bump mtime_ns so the
    change is always visible to the poller.
    """
    p.write_text(src, encoding="utf-8")
    st = p.stat()
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000))


class TestSnapshot(unittest.TestCase):
    def test_detects_mtime_and_size_change(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a.ft"
            p.write_text("O(1)\n", encoding="utf-8")
            s1 = snapshot([str(p)])
            p.write_text("O(22)\n", encoding="utf-8")
            s2 = snapshot([str(p)])
            self.assertNotEqual(s1, s2)
            # identical content re-stat stays equal (same mtime_ns/size)
            self.assertEqual(snapshot([str(p)]), s2)

    def test_missing_file_is_none(self):
        with tempfile.TemporaryDirectory() as td:
            s = snapshot([str(Path(td) / "nope.ft")])
            self.assertIsNone(next(iter(s.values())))


class TestWatchFiles(unittest.TestCase):
    def test_entry_plus_transitive_imports(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            entry = _write(d, {
                "main.ft": 'I "mid.ft"\nO(help2())\n',
                "mid.ft": 'I "deep.ft"\nF help2() n = deep()\n',
                "deep.ft": "F deep() n = 7\n",
            })
            files = watch_files(entry)
            self.assertEqual(len(files), 3)
            self.assertIn(str(Path(entry).resolve()), files)
            self.assertTrue(any(f.endswith("mid.ft") for f in files))
            self.assertTrue(any(f.endswith("deep.ft") for f in files))

    def test_missing_entry_still_watches_path(self):
        with tempfile.TemporaryDirectory() as td:
            files = watch_files(str(Path(td) / "ghost.ft"))
            self.assertEqual(len(files), 1)
            self.assertTrue(files[0].endswith("ghost.ft"))


class TestWatchLoop(unittest.TestCase):
    def test_initial_run_then_rerun_on_change(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {"main.ft": "O(1)\n"})
            runs = []
            ticks = {"n": 0}

            def fake_sleep(_sec):
                ticks["n"] += 1
                if ticks["n"] == 2:
                    # same size as O(1)\n — must force mtime (see _touch_change)
                    _touch_change(Path(entry), "O(2)\n")

            rc = watch_loop(entry, [], interval=0.01, sleep=fake_sleep,
                            max_ticks=5, run=lambda: runs.append(1) or 0)
            self.assertEqual(rc, 0)
            self.assertEqual(len(runs), 2)  # initial + one change

    def test_no_change_no_rerun(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {"main.ft": "O(1)\n"})
            runs = []
            rc = watch_loop(entry, [], interval=0.01, sleep=lambda _s: None,
                            max_ticks=3, run=lambda: runs.append(1) or 0)
            self.assertEqual(rc, 0)
            self.assertEqual(len(runs), 1)  # initial only

    def test_new_import_joins_watch_set(self):
        # tick 1: entry edited to add `I "lib.ft"` (lib created too);
        # tick 2: lib edited — must be detected because the watch set is
        # re-resolved after each change.
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            entry = _write(d, {"main.ft": "O(1)\n"})
            runs = []
            ticks = {"n": 0}

            def fake_sleep(_sec):
                ticks["n"] += 1
                if ticks["n"] == 1:
                    (d / "lib.ft").write_text("F f() n = 1\n",
                                              encoding="utf-8")
                    _touch_change(Path(entry),
                                  'I "lib.ft"\nO(f())\n')
                elif ticks["n"] == 3:
                    # same size as F f() n = 1\n — force mtime
                    _touch_change(d / "lib.ft", "F f() n = 2\n")

            rc = watch_loop(entry, [], interval=0.01, sleep=fake_sleep,
                            max_ticks=5, run=lambda: runs.append(1) or 0)
            self.assertEqual(rc, 0)
            # initial + entry change + lib change
            self.assertEqual(len(runs), 3)

    def test_program_error_does_not_stop_loop(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {"main.ft": "F main(){\nO(1/0)\n}\n"})
            ticks = {"n": 0}

            def fake_sleep(_sec):
                ticks["n"] += 1

            err = io.StringIO()
            with redirect_stderr(err):
                rc = watch_loop(entry, [], interval=0.01, sleep=fake_sleep,
                                max_ticks=2)  # default run = run_program
            self.assertEqual(rc, 0)
            self.assertIn("ft error:", err.getvalue())


class TestRunProgram(unittest.TestCase):
    def test_success_returns_0(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {"main.ft": "O(40+2)\n"})
            out = io.StringIO()
            with redirect_stdout(out):
                rc = run_program(entry)
            self.assertEqual(rc, 0)
            self.assertIn("42", out.getvalue())

    def test_parse_error_returns_1(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {"main.ft": "F main(){\n"})
            err = io.StringIO()
            with redirect_stderr(err):
                rc = run_program(entry)
            self.assertEqual(rc, 1)
            self.assertIn("ft error:", err.getvalue())

    def test_missing_file_returns_1(self):
        err = io.StringIO()
        with redirect_stderr(err):
            rc = run_program(str(Path(tempfile.gettempdir()) / "ghost.ft"))
        self.assertEqual(rc, 1)
        self.assertIn("ft error:", err.getvalue())

    def test_argv_forwarded(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {"main.ft": "O(Argv()[0])\n"})
            out = io.StringIO()
            with redirect_stdout(out):
                rc = run_program(entry, ["hello"])
            self.assertEqual(rc, 0)
            self.assertIn("hello", out.getvalue())


class TestCliWatch(unittest.TestCase):
    def test_missing_entry_exits_1(self):
        err = io.StringIO()
        with redirect_stderr(err):
            rc = main(["watch", str(Path(tempfile.gettempdir()) / "ghost.ft")])
        self.assertEqual(rc, 1)
        self.assertIn("entry not found", err.getvalue())

    def test_bad_interval_in_remainder_exits_1(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {"main.ft": "O(1)\n"})
            err = io.StringIO()
            with redirect_stderr(err):
                rc = main(["watch", entry, "-i", "abc"])
            self.assertEqual(rc, 1)
            self.assertIn("bad --interval", err.getvalue())

    def test_nonpositive_interval_exits_1(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {"main.ft": "O(1)\n"})
            err = io.StringIO()
            with redirect_stderr(err):
                rc = main(["watch", "-i", "0", entry])
            self.assertEqual(rc, 1)
            self.assertIn("must be > 0", err.getvalue())

    def test_wires_interval_and_argv_before_file(self):
        import ft.watch as W
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {"main.ft": "O(1)\n"})
            seen = {}

            def fake(entry_arg, argv, **kw):
                seen["entry"] = entry_arg
                seen["argv"] = argv
                seen.update(kw)
                return 0

            orig = W.watch_loop
            W.watch_loop = fake
            try:
                rc = main(["watch", "-i", "0.5", entry, "a", "b"])
            finally:
                W.watch_loop = orig
            self.assertEqual(rc, 0)
            self.assertEqual(seen["entry"], entry)
            self.assertEqual(seen["argv"], ["a", "b"])
            self.assertEqual(seen["interval"], 0.5)

    def test_wires_interval_after_file(self):
        import ft.watch as W
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {"main.ft": "O(1)\n"})
            seen = {}

            def fake(entry_arg, argv, **kw):
                seen["argv"] = argv
                seen.update(kw)
                return 0

            orig = W.watch_loop
            W.watch_loop = fake
            try:
                rc = main(["watch", entry, "--interval=0.2", "x"])
            finally:
                W.watch_loop = orig
            self.assertEqual(rc, 0)
            self.assertEqual(seen["interval"], 0.2)
            self.assertEqual(seen["argv"], ["x"])

    def test_help_lists_watch(self):
        from contextlib import redirect_stdout as ro
        buf = io.StringIO()
        with ro(buf), self.assertRaises(SystemExit) as cm:
            main(["watch", "--help"])
        self.assertEqual(cm.exception.code, 0)
        self.assertIn("poll", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
