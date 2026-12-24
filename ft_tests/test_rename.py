"""`ft rename` tests: anchor lookup, scope-aware rename, CLI (ROADMAP30 #25)."""
from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft.cli import main
from ft.rename import (
    RenameError, expand_paths, find_by_anchor, read_ft, rename_symbol,
    write_ft,
)


def _docs(files: dict) -> dict:
    return dict(files)


class TestFindAnchor(unittest.TestCase):
    def test_finds_definition_anchor(self):
        docs = _docs({"lib.ft": "F add#a1(a,b)=a+b\n"})
        path, name = find_by_anchor(docs, "a1")
        self.assertEqual(path, "lib.ft")
        self.assertEqual(name, "add")

    def test_anchor_in_string_or_comment_not_matched(self):
        docs = _docs({"m.ft": '// see add#a1\nO("add#a1")\nF other()=1\n'})
        with self.assertRaises(RenameError):
            find_by_anchor(docs, "a1")

    def test_missing_anchor_errors(self):
        docs = _docs({"m.ft": "F f()=1\n"})
        with self.assertRaises(RenameError):
            find_by_anchor(docs, "zz9")

    def test_ambiguous_anchor_errors(self):
        docs = _docs({
            "a.ft": "F foo#x1()=1\n",
            "b.ft": "F bar#x1()=2\n",
        })
        with self.assertRaises(RenameError):
            find_by_anchor(docs, "x1")


class TestRenameSymbol(unittest.TestCase):
    def test_anchor_rename_preserves_anchor(self):
        docs = _docs({
            "m.ft": "F add#a1(a,b)=a+b\nF main(){O(add(1,2))}\n",
        })
        _p, name = find_by_anchor(docs, "a1")
        changed = rename_symbol(docs, name, "total")
        out = changed["m.ft"]
        self.assertIn("F total#a1(a,b)=a+b", out)
        self.assertIn("O(total(1,2))", out)
        self.assertNotIn("add", out)

    def test_global_rename_across_files(self):
        docs = _docs({
            "lib.ft": "F pub()=1\n",
            "main.ft": 'I "lib.ft"\nF main(){O(pub())}\n',
        })
        changed = rename_symbol(docs, "pub", "fetch")
        self.assertIn("F fetch()=1", changed["lib.ft"])
        self.assertIn("O(fetch())", changed["main.ft"])

    def test_global_rename_keeps_shadowed_local(self):
        docs = _docs({
            "m.ft": (
                "F helper()=add\n"
                "F other(){add=5 return add}\n"
                "F add()=1\n"
                "F main(){O(add())}\n"
            ),
        })
        changed = rename_symbol(docs, "add", "plus")
        out = changed["m.ft"]
        self.assertIn("F plus()=1", out)                # decl renamed
        self.assertIn("O(plus())", out)                 # call renamed
        self.assertIn("F helper()=plus\n", out)         # module-scope use renamed
        self.assertIn("F other(){add=5 return add}", out)  # local shadow stays

    def test_local_rename_single_scope(self):
        docs = _docs({
            "m.ft": "F f(){x=1 O(x)}\nF g()=2\n",
        })
        changed = rename_symbol(docs, "x", "y")
        self.assertIn("F f(){y=1 O(y)}", changed["m.ft"])
        self.assertIn("F g()=2", changed["m.ft"])

    def test_local_ambiguous_two_scopes_errors(self):
        docs = _docs({
            "m.ft": "F f(){x=1 return x}\nF g(){x=2 return x}\n",
        })
        with self.assertRaises(RenameError):
            rename_symbol(docs, "x", "y")

    def test_field_access_and_record_label_untouched(self):
        docs = _docs({
            "m.ft": (
                "R Pt{x:n}\n"
                "F get(p:Pt)=p.x\n"
                "x=1\n"
                "F main(){O(x)}\n"
            ),
        })
        changed = rename_symbol(docs, "x", "v")
        out = changed["m.ft"]
        self.assertIn("R Pt{x:n}", out)          # field label stays
        self.assertIn("p.x", out)                # field access stays
        self.assertIn("v=1", out)                # module var renamed
        self.assertIn("O(v)", out)

    def test_refusals(self):
        docs = _docs({"m.ft": "F f()=1\nF main(){O(f())}\n"})
        for bad_new in ("1bad", "a-b", "", "T", "sum"):
            with self.assertRaises(RenameError):
                rename_symbol(docs, "f", bad_new)
        with self.assertRaises(RenameError):
            rename_symbol(docs, "sum", "total")   # old is builtin
        with self.assertRaises(RenameError):
            rename_symbol(docs, "f", "f")         # unchanged
        with self.assertRaises(RenameError):
            rename_symbol(docs, "missing", "other")  # no occurrences

    def test_free_module_name_renames_uses(self):
        docs = _docs({"m.ft": "F main(){O(undefined_thing())}\n"})
        changed = rename_symbol(docs, "undefined_thing", "defined")
        self.assertIn("O(defined())", changed["m.ft"])


class TestExpandPaths(unittest.TestCase):
    def test_file_and_dir_with_skip(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "a.ft").write_text("F a()=1\n", encoding="utf-8")
            sub = d / "sub"
            sub.mkdir()
            (sub / "b.ft").write_text("F b()=1\n", encoding="utf-8")
            hidden = d / ".git"
            hidden.mkdir()
            (hidden / "c.ft").write_text("F c()=1\n", encoding="utf-8")
            files = expand_paths([str(d)])
            names = sorted(Path(f).name for f in files)
            self.assertEqual(names, ["a.ft", "b.ft"])
            self.assertEqual(expand_paths([str(d / "a.ft")]), [str(d / "a.ft")])
            with self.assertRaises(RenameError):
                expand_paths([str(d / "nope.ft")])

    def test_crlf_roundtrip_preserves_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "crlf.ft"
            write_ft(str(p), "F add()=1\r\nF main(){O(add())}\r\n")
            text = read_ft(str(p))
            changed = rename_symbol({"crlf.ft": text}, "add", "total")
            write_ft(str(p), changed["crlf.ft"])
            raw = p.read_bytes()
            self.assertIn(b"F total()=1\r\n", raw)
            self.assertIn(b"O(total())}\r\n", raw)
            self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))


class TestCliRename(unittest.TestCase):
    def test_cli_dry_then_write(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "m.ft"
            p.write_text("F add()=1\nF main(){O(add())}\n", encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["rename", "--dry", "add", "total", str(p)])
            self.assertEqual(rc, 0)
            self.assertIn("would rename", buf.getvalue())
            self.assertIn("F add()=1", p.read_text(encoding="utf-8"))

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = main(["rename", "add", "total", str(p)])
            self.assertEqual(rc2, 0)
            out = p.read_text(encoding="utf-8")
            self.assertIn("F total()=1", out)
            self.assertIn("O(total())", out)

    def test_cli_anchor_form(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "m.ft"
            p.write_text("F add#a7(a,b)=a+b\nF main(){O(add(1,2))}\n",
                         encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["rename", "--anchor", "a7", "total", str(p)])
            self.assertEqual(rc, 0)
            out = p.read_text(encoding="utf-8")
            self.assertIn("F total#a7(a,b)=a+b", out)
            self.assertIn("O(total(1,2))", out)

    def test_cli_errors(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "m.ft"
            p.write_text("F f()=1\n", encoding="utf-8")
            err = io.StringIO()
            with redirect_stderr(err):
                rc = main(["rename", "only-one", str(p)])
            self.assertEqual(rc, 1)
            self.assertIn("rename", err.getvalue())

            err2 = io.StringIO()
            with redirect_stderr(err2):
                rc2 = main(["rename", "--anchor", "zz", "new", str(p)])
            self.assertEqual(rc2, 1)
            self.assertIn("not found", err2.getvalue())

            err3 = io.StringIO()
            with redirect_stderr(err3):
                rc3 = main(["rename", "--anchor", "a1", "new", str(p)])
            self.assertEqual(rc3, 1)

    def test_cli_no_occurrences_errors(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "m.ft"
            p.write_text("F f()=1\n", encoding="utf-8")
            err = io.StringIO()
            with redirect_stderr(err):
                rc = main(["rename", "ghost", "other", str(p)])
            self.assertEqual(rc, 1)
            self.assertIn("no occurrences", err.getvalue())


if __name__ == "__main__":
    unittest.main()
