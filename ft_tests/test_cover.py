"""`ft cover` tests: report, uncovered lines, imports, --min, CLI, errors."""
from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft.cli import main
from ft.cover import cover_file


def _write(d: Path, files: dict) -> str:
    for name, src in files.items():
        (d / name).write_text(src, encoding="utf-8")
    return str(d / "main.ft")


def _cover(path: str, min_pct=None):
    buf = io.StringIO()
    rc = cover_file(path, out=buf, min_pct=min_pct)
    return rc, buf.getvalue()


class TestFtCover(unittest.TestCase):
    def test_full_coverage(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {
                "main.ft": "F main(){\nx=1\nO(x)\n}\n",
            })
            rc, out = _cover(entry)
            self.assertEqual(rc, 0)
            self.assertIn("100.0%", out)
            self.assertNotIn("uncovered", out)

    def test_uncovered_branch(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {
                "main.ft": ("F main(){\n"
                            "T 1==2 {\n"
                            "O(1)\n"
                            "} : {\n"
                            "O(2)\n"
                            "}\n"
                            "}\n"),
            })
            rc, out = _cover(entry)
            self.assertEqual(rc, 0)
            self.assertIn("66.7%", out)
            self.assertIn("uncovered: 3", out)

    def test_bare_expr_line_seen(self):
        # `x` alone compiles to LOAD_NAME+POP — neither syncs a line in
        # normal runs; the _COV all-sync mask must still record line 4.
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {
                "main.ft": "F main(){\nx=1\nx\nO(x)\n}\n",
            })
            rc, out = _cover(entry)
            self.assertEqual(rc, 0)
            self.assertIn("100.0%", out)
            self.assertNotIn("uncovered", out)

    def test_dead_function_uncovered(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {
                "main.ft": ("F dead(n)=n+1\n"
                            "F main(){\n"
                            "O(1)\n"
                            "}\n"),
            })
            rc, out = _cover(entry)
            self.assertEqual(rc, 0)
            self.assertIn("50.0%", out)
            self.assertIn("uncovered: 1", out)

    def test_min_threshold(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {
                "main.ft": ("F main(){\n"
                            "T 1==2 {\n"
                            "O(1)\n"
                            "} : {\n"
                            "O(2)\n"
                            "}\n"
                            "}\n"),
            })
            rc, _ = _cover(entry, min_pct=90.0)
            self.assertEqual(rc, 1)
            rc, out = _cover(entry, min_pct=50.0)
            self.assertEqual(rc, 0)
            self.assertNotIn("below --min", out)

    def test_import_line_map(self):
        # lib.ft is inlined at main's line 1; reported lib line numbers
        # must be the file's own lines, not expanded coordinates.
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {
                "lib.ft": "F add(a,b)=a+b\nF dead(a,b)=a-b\n",
                "main.ft": ('I "lib.ft"\n'
                            "F main(){\n"
                            "O(add(1,2))\n"
                            "}\n"),
            })
            rc, out = _cover(entry)
            self.assertEqual(rc, 0)
            self.assertIn("lib.ft: 50.0% (1/2 lines)", out)
            self.assertIn("uncovered lib.ft: 2", out)
            self.assertIn("total: 66.7% (2/3 lines)", out)

    def test_run_error_still_reports(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {
                "main.ft": "F main(){\nO(1)\nO(1/0)\n}\n",
            })
            rc, out = _cover(entry)
            self.assertEqual(rc, 1)
            self.assertIn("div0", out)
            self.assertIn("100.0%", out)

    def test_missing_file(self):
        rc, out = _cover(str(Path(tempfile.gettempdir()) / "ft_cover_no_such.ft"))
        self.assertEqual(rc, 1)
        self.assertIn("error:", out)

    def test_program_output_discarded(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {
                "main.ft": 'F main(){\nO("side effect")\n}\n',
            })
            rc, out = _cover(entry)
            self.assertEqual(rc, 0)
            self.assertNotIn("side effect", out)

    def test_cli_main(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {
                "main.ft": "F main(){\nO(1)\n}\n",
            })
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["cover", entry])
            self.assertEqual(rc, 0)
            self.assertIn("100.0%", buf.getvalue())

    def test_cli_min_flag(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {
                "main.ft": ("F main(){\n"
                            "T 1==2 {\n"
                            "O(1)\n"
                            "} : {\n"
                            "O(2)\n"
                            "}\n"
                            "}\n"),
            })
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["cover", entry, "--min", "99"])
            self.assertEqual(rc, 1)
            self.assertIn("below --min", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
