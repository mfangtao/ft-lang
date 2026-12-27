"""stdin (`-` path) support tests: run / fmt / check / lint read UTF-8 source.

Covers the four source-reading commands, mode combos (`--check`/`--diff`/
`--fix`), rejection paths (mixing `-` with files, `-w`), import resolution
against the cwd, error labels (`<stdin>`), and invalid UTF-8 input.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _ft(args: list, inp: bytes, cwd: str | None = None
        ) -> tuple[int, str, str]:
    """Run `python -m ft ARGS` feeding `inp` on stdin; decode UTF-8.

    Newlines are normalized: Windows text-mode stdout maps ``\\n`` to
    ``\\r\\n`` even on pipes.
    """
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    env["PYTHONIOENCODING"] = "utf-8"  # child stdout must decode as UTF-8
    r = subprocess.run(
        [sys.executable, "-m", "ft", *args],
        input=inp, capture_output=True, env=env,
        cwd=cwd or str(ROOT), timeout=60,
    )

    def fix(b: bytes) -> str:
        return b.decode("utf-8", "replace").replace("\r\n", "\n")

    return r.returncode, fix(r.stdout), fix(r.stderr)


class TestRunStdin(unittest.TestCase):
    def test_run_stdin_outputs(self):
        rc, out, err = _ft(["run", "-"], b"F main(){O(42)}")
        self.assertEqual(rc, 0, err)
        self.assertEqual(out.strip(), "42")

    def test_run_stdin_program_args(self):
        rc, out, err = _ft(["run", "-", "hi"], b"F main(){O(Argv()[0])}")
        self.assertEqual(rc, 0, err)
        self.assertEqual(out.strip(), "hi")

    def test_run_stdin_runtime_error_label(self):
        rc, out, err = _ft(["run", "-"], b"F main(){O(nope)}")
        self.assertEqual(rc, 1)
        self.assertIn("ft error:", err)
        self.assertIn("<stdin>:1:12", err)

    def test_run_stdin_empty_reports_no_main(self):
        rc, out, err = _ft(["run", "-"], b"")
        self.assertEqual(rc, 1)
        self.assertIn("<stdin>", err)
        self.assertIn("no main()", err)

    def test_run_stdin_import_resolves_against_cwd(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "lib.ft").write_text("F helper() = 1\n", encoding="utf-8")
            rc, out, err = _ft(["run", "-"],
                               'I "lib.ft"\nF main(){O(helper())}\n'.encode(),
                               cwd=d)
            self.assertEqual(rc, 0, err)
            self.assertEqual(out.strip(), "1")


class TestFmtStdin(unittest.TestCase):
    DIRTY = b"F main(){O(1)}"
    CLEAN = b"F main() = O(1)\n"

    def test_fmt_stdin_writes_formatted_source(self):
        rc, out, err = _ft(["fmt", "-"], self.DIRTY)
        self.assertEqual(rc, 0, err)
        self.assertEqual(out, "F main() = O(1)\n")

    def test_fmt_check_stdin_clean_and_dirty(self):
        rc, out, err = _ft(["fmt", "--check", "-"], self.CLEAN)
        self.assertEqual(rc, 0, err)
        self.assertEqual(err, "")
        rc, out, err = _ft(["fmt", "--check", "-"], self.DIRTY)
        self.assertEqual(rc, 1)
        self.assertIn("would reformat <stdin>", err)

    def test_fmt_diff_stdin_labels(self):
        rc, out, err = _ft(["fmt", "--diff", "-"], self.DIRTY)
        self.assertEqual(rc, 1)
        self.assertIn("--- <stdin>", out)
        self.assertIn("+++ <stdin> (formatted)", out)
        self.assertIn("+F main() = O(1)", out)

    def test_fmt_stdin_write_rejected(self):
        rc, out, err = _ft(["fmt", "-w", "-"], self.DIRTY)
        self.assertEqual(rc, 2)
        self.assertIn("-w cannot be used with stdin", err)

    def test_fmt_stdin_mixed_with_file_rejected(self):
        rc, out, err = _ft(["fmt", "-", "ft_examples/hello.ft"], self.DIRTY)
        self.assertEqual(rc, 2)
        self.assertIn("cannot be combined", err)

    def test_fmt_stdin_syntax_error(self):
        rc, out, err = _ft(["fmt", "-"], b"F main(=")
        self.assertEqual(rc, 1)
        self.assertIn("ft error:", err)


class TestCheckStdin(unittest.TestCase):
    def test_check_stdin_clean(self):
        rc, out, err = _ft(["check", "-"], b"F main(){O(1)}")
        self.assertEqual(rc, 0, err)
        self.assertIn("ok", out)

    def test_check_stdin_error_labeled(self):
        rc, out, err = _ft(["check", "-"], b"F main(){O(nope)}")
        self.assertEqual(rc, 1)
        self.assertIn("<stdin>:1:12", out)
        self.assertIn("undefined name 'nope'", out)

    def test_check_stdin_json_has_file_field(self):
        rc, out, err = _ft(["check", "--json", "-"], b"F main(){O(nope)}")
        self.assertEqual(rc, 1)
        self.assertIn('"file": "<stdin>"', out)

    def test_check_stdin_import_error_attribution(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "lib.ft").write_text("F broken() = nope\n",
                                         encoding="utf-8")
            rc, out, err = _ft(["check", "-"],
                               'I "lib.ft"\nF main(){O(1)}\n'.encode(), cwd=d)
            self.assertEqual(rc, 1)
            self.assertIn("lib.ft:1:", out)
            self.assertIn("undefined name 'nope'", out)

    def test_check_stdin_mixed_with_file_rejected(self):
        rc, out, err = _ft(["check", "-", "ft_examples/hello.ft"],
                           b"F main(){O(1)}")
        self.assertEqual(rc, 2)
        self.assertIn("cannot be combined", err)


class TestLintStdin(unittest.TestCase):
    DIRTY = b"V x in 0..3 {O(x)}"

    def test_lint_stdin_report(self):
        rc, out, err = _ft(["lint", "-"], self.DIRTY)
        self.assertEqual(rc, 0, err)
        self.assertIn("<stdin>:1:1: L005", out)

    def test_lint_stdin_report_clean(self):
        rc, out, err = _ft(["lint", "-"], b"F main(){O(1)}")
        self.assertEqual(rc, 0, err)
        self.assertIn("ok", out)

    def test_lint_stdin_fix_prints_result(self):
        rc, out, err = _ft(["lint", "--fix", "-"], self.DIRTY)
        self.assertEqual(rc, 0, err)
        self.assertEqual(out, "V x Rg(3) {O(x)}")

    def test_lint_stdin_fix_write_rejected(self):
        rc, out, err = _ft(["lint", "--fix", "-w", "-"], self.DIRTY)
        self.assertEqual(rc, 2)
        self.assertIn("-w cannot be used with stdin", err)


class TestStdinEncoding(unittest.TestCase):
    def test_invalid_utf8_rejected(self):
        rc, out, err = _ft(["fmt", "-"], b"\xff\xfe\x00")
        self.assertEqual(rc, 1)
        self.assertIn("not valid UTF-8", err)

    def test_utf8_source_roundtrip(self):
        # Chinese string literal must survive the UTF-8 pipe on every platform.
        rc, out, err = _ft(["run", "-"], 'F main(){O("你好")}'.encode())
        self.assertEqual(rc, 0, err)
        self.assertEqual(out.strip(), "你好")


class TestDocsContract(unittest.TestCase):
    def test_toolchain_command_rows_mention_stdin(self):
        doc = (ROOT / "ft_docs" / "TOOLCHAIN.md").read_text(encoding="utf-8")
        for cmd in ("ft run", "ft check", "ft fmt", "ft lint"):
            rows = [ln for ln in doc.splitlines()
                    if ln.startswith(f"python -m {cmd}")]
            self.assertTrue(rows, f"no command row for {cmd}")
            self.assertTrue(any("stdin" in ln for ln in rows),
                            f"{cmd} row does not mention stdin")


if __name__ == "__main__":
    unittest.main()
