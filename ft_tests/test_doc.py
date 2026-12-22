"""`ft doc` tests: public API extraction, doc comments, MD/HTML render, CLI."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft.cli import main
from ft.doc import collect_api, default_entry, generate


def _write(d: Path, files: dict) -> str:
    for name, src in files.items():
        (d / name).write_text(src, encoding="utf-8")
    return str(d / "main.ft")


class TestFtDoc(unittest.TestCase):
    def test_public_signature_and_doc_comment(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {
                "lib.ft": (
                    "// Add two numbers.\n"
                    "// Returns the sum.\n"
                    "F add(a,b)=a+b\n"
                    "F _hidden()=1\n"
                ),
                "main.ft": 'I "lib.ft"\nF main(){O(add(1,2))}\n',
            })
            md = generate(entry)
            self.assertIn("### `F add(a,b)`", md)
            self.assertIn("Add two numbers. Returns the sum.", md)
            self.assertNotIn("_hidden", md)

    def test_private_included_with_all(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {
                "main.ft": "F _helper(x)=x\nF main(){O(_helper(1))}\n",
            })
            md = generate(entry, include_private=True)
            self.assertIn("### `F _helper(x)`", md)

    def test_record_fields_and_typed_params(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {
                "main.ft": (
                    "R Pt{x:n,y:n}\n"
                    "F dist(a:Pt,b:Pt)=0\n"
                    "F main(){O(1)}\n"
                ),
            })
            md = generate(entry)
            self.assertIn("### `R Pt{x:n,y:n}`", md)
            self.assertIn("### `F dist(a:Pt,b:Pt)`", md)

    def test_module_grouping_entry_first(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {
                "lib.ft": "F pub(x)=x\n",
                "main.ft": 'I "lib.ft"\nF main(){O(pub(1))}\n',
            })
            md = generate(entry)
            i_main = md.index("## main.ft")
            i_lib = md.index("## lib.ft")
            self.assertLess(i_main, i_lib)
            self.assertIn("`main.ft:2`", md)
            self.assertIn("`lib.ft:1`", md)

    def test_meta_title_from_ft_json(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            entry = _write(d, {"main.ft": "F main(){O(1)}\n"})
            (d / "ft.json").write_text(json.dumps(
                {"name": "demo", "version": "0.2.0",
                 "description": "A demo package.", "entry": "main.ft"},
                ensure_ascii=False), encoding="utf-8")
            md = generate(entry)
            self.assertIn("# demo 0.2.0", md)
            self.assertIn("A demo package.", md)

    def test_html_format_escapes_and_contains_api(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {
                "main.ft": (
                    "// Uses <tags> & ampersands.\n"
                    "F main(){O(1)}\n"
                ),
            })
            page = generate(entry, fmt="html")
            self.assertTrue(page.startswith("<!DOCTYPE html>"))
            self.assertIn("F main()", page)
            self.assertIn("&lt;tags&gt; &amp; ampersands.", page)
            self.assertNotIn("<tags>", page)

    def test_blank_line_stops_doc_comment(self):
        with tempfile.TemporaryDirectory() as td:
            entry = _write(Path(td), {
                "main.ft": (
                    "// belongs to nothing\n"
                    "\n"
                    "// doc for f\n"
                    "F f()=1\n"
                    "F main(){O(f())}\n"
                ),
            })
            md = generate(entry)
            self.assertIn("doc for f", md)
            self.assertNotIn("belongs to nothing", md)

    def test_default_entry_prefers_ft_json(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "app.ft").write_text("F main(){O(1)}\n", encoding="utf-8")
            (d / "main.ft").write_text("F main(){O(2)}\n", encoding="utf-8")
            (d / "ft.json").write_text(json.dumps(
                {"name": "x", "entry": "app.ft"}), encoding="utf-8")
            self.assertEqual(Path(default_entry(str(d))).name, "app.ft")

    def test_cli_stdout_and_output_file(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            entry = _write(d, {"main.ft": "F main(){O(1)}\n"})
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["doc", entry])
            self.assertEqual(rc, 0)
            self.assertIn("### `F main()`", buf.getvalue())

            out = d / "api.html"
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = main(["doc", entry, "-o", str(out), "--format", "html"])
            self.assertEqual(rc2, 0)
            self.assertTrue(out.is_file())
            self.assertIn("<!DOCTYPE html>", out.read_text(encoding="utf-8"))

    def test_cli_missing_entry_errors(self):
        with tempfile.TemporaryDirectory() as td:
            cwd = Path.cwd()
            try:
                import os
                os.chdir(td)
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = main(["doc"])
            finally:
                os.chdir(cwd)
            self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
