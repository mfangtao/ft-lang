"""`ft debug` tests: breakpoints, stepping, backtrace, commands, CLI wiring."""
from __future__ import annotations

import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft.debug import debug_run
import ft.vm as vm_mod

PY = sys.executable

FIB = (
    "F fib(n)=n<2?n:fib(n-1)+fib(n-2)\n"
    "F main(){\n"
    "y=fib(3)\n"
    "O(y)\n"
    "}\n"
)


def _write(td: str, src: str, name: str = "m.ft") -> str:
    p = Path(td) / name
    p.write_text(src, encoding="utf-8")
    return str(p)


def _debug(path: str, cmds, breaks=(), argv=None):
    """Run debug_run with scripted commands; returns (exit_code, stdout)."""
    buf = io.StringIO()
    it = iter(list(cmds))

    def input_fn(_prompt=""):
        try:
            return next(it)
        except StopIteration:
            raise EOFError

    with redirect_stdout(buf):
        code = debug_run(path, breaks=list(breaks), argv=list(argv or ()),
                         input_fn=input_fn, out=buf)
    return code, buf.getvalue()


def _stops(out: str) -> list:
    """Every `-- path:line` stop marker (scripted input echoes no newline,
    so markers may share a line with the preceding prompt)."""
    import re
    return re.findall(r"-- .*?\.ft:\d+", out)


class TestFtDebug(unittest.TestCase):
    def test_entry_stop_then_continue(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(td, "F main(){x=1\nO(x)}\n")
            code, out = _debug(path, ["c"])
            self.assertEqual(code, 0)
            self.assertEqual(len(_stops(out)), 1)
            self.assertIn(":1", _stops(out)[0])   # first statement line
            self.assertIn("1", out)

    def test_step_over_skips_callee(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(td, FIB)
            code, out = _debug(path, ["n", "n"])
            self.assertEqual(code, 0)
            stops = _stops(out)
            self.assertEqual(len(stops), 2)
            self.assertIn(":3", stops[0])   # entry at y=fib(3)
            self.assertIn(":4", stops[1])   # next main line, fib not entered
            self.assertIn("2", out)         # program output intact

    def test_step_into_enters_callee(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(td, FIB)
            code, out = _debug(path, ["s", "c"])
            self.assertEqual(code, 0)
            stops = _stops(out)
            self.assertEqual(len(stops), 2)
            self.assertIn(":3", stops[0])
            self.assertIn(":1", stops[1])   # inside fib
            self.assertIn("fib", out)

    def test_breakpoint_backtrace_and_print(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(td, FIB)
            # stop1 = entry in main (c); stop2 = fib breakpoint → bt/p there
            code, out = _debug(path, ["c", "bt", "p n", "c"], breaks=[1])
            self.assertEqual(code, 0)
            stops = _stops(out)
            self.assertEqual(len(stops), 2)
            self.assertIn(":1", stops[1])   # breakpoint in fib
            self.assertIn("-> fib", out)
            self.assertIn("main at line 3", out)
            self.assertIn("n = 3", out)

    def test_quit_returns_130(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(td, FIB)
            code, out = _debug(path, ["q"])
            self.assertEqual(code, 130)
            self.assertIn("quit", out)
            self.assertNotIn("\n2\n", out)  # program never finished

    def test_eof_quits(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(td, FIB)
            code, _ = _debug(path, [])     # no commands → EOF at entry stop
            self.assertEqual(code, 130)

    def test_runtime_breakpoint_add_delete(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(td, FIB)
            # entry stop: add bp@1, run into fib, delete bp, run to end
            code, out = _debug(path, ["b 1", "c", "d 1", "c"])
            self.assertEqual(code, 0)
            self.assertIn("breakpoint at line 1", out)
            self.assertIn("deleted breakpoint at line 1", out)
            self.assertEqual(len(_stops(out)), 2)
            self.assertIn("2", out)

    def test_list_source_and_help_and_unknown(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(td, FIB)
            code, out = _debug(path, ["l", "h", "zzz", "c"])
            self.assertEqual(code, 0)
            self.assertIn("*   3 | y=fib(3)", out)
            self.assertIn("commands:", out)
            self.assertIn("unknown command 'zzz'", out)

    def test_empty_input_repeats_last_command(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(td, FIB)
            # stop1 entry → s; stop2 in fib → "" repeats s (into) → stop3
            # back in main at line 4 → c finishes. Empty input must resume,
            # not hang or fall through to unknown-command.
            code, out = _debug(path, ["s", "", "c"])
            self.assertEqual(code, 0)
            self.assertEqual(len(_stops(out)), 3)
            self.assertNotIn("unknown command", out)

    def test_print_undefined_name_reports_error(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(td, FIB)
            code, out = _debug(path, ["p nope", "c"])
            self.assertEqual(code, 0)
            self.assertIn("undefined name", out)

    def test_debug_flag_reset_and_normal_run_unaffected(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(td, FIB)
            _debug(path, ["c"])
            self.assertFalse(vm_mod._DBG)
            from ft.api import run
            buf = io.StringIO()
            with redirect_stdout(buf):
                run(FIB, base_dir=td)
            self.assertEqual(buf.getvalue().strip(), "2")

    def test_argv_reaches_program(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(td, "F main(){O(Argv())}\n")
            code, out = _debug(path, ["c"], argv=["hello", "world"])
            self.assertEqual(code, 0)
            self.assertIn("hello", out)
            self.assertIn("world", out)

    def test_missing_file_errors(self):
        code, out = _debug(str(Path(tempfile.gettempdir()) / "no_such_ft_dbg.ft"),
                           ["c"])
        self.assertEqual(code, 1)
        self.assertIn("error:", out)

    def test_runtime_error_reports_and_exits_1(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(td, "F main(){x=1\nO(nope)}\n")
            code, out = _debug(path, ["c"])
            self.assertEqual(code, 1)
            self.assertIn("error:", out)
            self.assertIn("nope", out)


class TestFtDebugCLI(unittest.TestCase):
    def _run(self, argv, stdin=""):
        return subprocess.run(
            [PY, "-m", "ft", *argv], cwd=str(ROOT),
            input=stdin, capture_output=True, text=True,
            encoding="utf-8", timeout=60,
        )

    def test_cli_break_before_file(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(td, FIB)
            r = self._run(["debug", "-b", "3", path], stdin="c\nc\nc\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(":3", r.stdout)
            self.assertIn("2", r.stdout)

    def test_cli_break_after_file(self):
        # argparse REMAINDER swallows options after the file; cmd_debug
        # re-extracts `-b` from the remainder by hand.
        with tempfile.TemporaryDirectory() as td:
            path = _write(td, FIB)
            r = self._run(["debug", path, "-b", "3"], stdin="c\nc\nc\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(":3", r.stdout)

    def test_cli_program_args_passthrough(self):
        # argparse strips `--`; positional program args after the file reach
        # Argv() while `-b`-looking tokens are still extracted as breakpoints.
        with tempfile.TemporaryDirectory() as td:
            path = _write(td, "F main(){O(Argv())}\n")
            r = self._run(["debug", path, "--", "hello"], stdin="c\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("hello", r.stdout)


if __name__ == "__main__":
    unittest.main()
