"""`ft index` tests: summaries, inverted terms, symbol table, search, CLI."""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft.cli import main
from ft.index import build_index, index_source, index_to_json, render_hits, \
    render_summary, search, terms_of


def _write(d: Path, files: dict) -> None:
    for name, src in files.items():
        p = d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(src, encoding="utf-8")


LIB = (
    "// Sort helpers for lists.\n"
    "F sortByKey(xs, k)=xs\n"
    "F quicksort(xs)=sortByKey(xs,0)\n"
    "F _secret()=1\n"
    "R Pt{x:n,y:n}\n"
)
MAIN = (
    'I "lib.ft"\n'
    "// Entry point: prints the answer.\n"
    "F main(){O(quicksort([3,1,2]))}\n"
)
OTHER = (
    "// Unrelated utility.\n"
    "F greet(name)=name\n"
)


class TestFtIndexCore(unittest.TestCase):
    def test_index_source_summary(self):
        e = index_source("lib.ft", LIB)
        self.assertTrue(e["ok"])
        self.assertEqual(e["lines"], 5)
        names = [(s["kind"], s["name"]) for s in e["symbols"]]
        self.assertEqual(names, [("F", "sortByKey"), ("F", "quicksort"),
                                 ("F", "_secret"), ("R", "Pt")])
        sb = e["symbols"][0]
        self.assertEqual(sb["sig"], "F sortByKey(xs,k)")
        self.assertEqual(sb["doc"], "Sort helpers for lists.")
        self.assertEqual(sb["line"], 2)
        self.assertFalse(sb["private"])
        self.assertTrue(e["symbols"][2]["private"])
        self.assertEqual(e["symbols"][3]["sig"], "R Pt{x:n,y:n}")

    def test_imports_recorded(self):
        e = index_source("main.ft", MAIN)
        self.assertEqual(e["imports"], ["lib.ft"])

    def test_terms_split_camel_underscore_and_stopwords(self):
        t = terms_of("F sortByKey{xs} max_len parseCfg loadIniFile return true")
        for want in ("sortbykey", "sort", "key", "max", "len", "max_len",
                     "parse", "cfg", "parseCfg".lower(), "load", "ini",
                     "file", "loadinifile", "xs"):
            self.assertIn(want, t)
        self.assertNotIn("by", t)       # English stop word
        self.assertNotIn("return", t)   # FT keyword
        self.assertNotIn("true", t)     # FT keyword

    def test_postings_inverted(self):
        with tempfile.TemporaryDirectory() as td:
            _write(Path(td), {"lib.ft": LIB, "main.ft": MAIN, "other.ft": OTHER})
            idx = build_index([td])
            paths = [f["path"] for f in idx["files"]]
            self.assertEqual(paths, ["lib.ft", "main.ft", "other.ft"])
            self.assertEqual(idx["postings"]["quicksort"], [0, 1])
            self.assertEqual(idx["postings"]["sortbykey"], [0])
            self.assertEqual(idx["postings"]["greet"], [2])
            self.assertNotIn("return", idx["postings"])
            # postings lists are strictly ascending
            for lst in idx["postings"].values():
                self.assertEqual(lst, sorted(set(lst)))

    def test_symbol_table_sites(self):
        with tempfile.TemporaryDirectory() as td:
            _write(Path(td), {"lib.ft": LIB, "main.ft": MAIN})
            idx = build_index([td])
            self.assertEqual(sorted(idx["symbols"]), ["Pt", "_secret",
                                                      "main", "quicksort",
                                                      "sortByKey"])
            self.assertEqual(idx["symbols"]["quicksort"],
                             [{"file": 0, "line": 3, "kind": "F",
                               "sig": "F quicksort(xs)"}])
            self.assertEqual(sorted(idx["symbols"]["Pt"][0]),
                             ["file", "kind", "line", "sig"])

    def test_parse_error_file_still_indexed(self):
        with tempfile.TemporaryDirectory() as td:
            _write(Path(td), {"good.ft": OTHER, "bad.ft": "F broken( = {"})
            idx = build_index([td])
            bad = [f for f in idx["files"] if f["path"] == "bad.ft"][0]
            self.assertFalse(bad["ok"])
            self.assertIn("error", bad)
            self.assertEqual(bad["symbols"], [])
            self.assertIn(0, idx["postings"]["broken"])
            # still searchable by body term, ranks after nothing weird
            hits = search(idx, "broken")
            self.assertEqual([h["path"] for h in hits], ["bad.ft"])

    def test_deterministic_json(self):
        with tempfile.TemporaryDirectory() as td:
            _write(Path(td), {"lib.ft": LIB, "main.ft": MAIN, "other.ft": OTHER})
            a = index_to_json(build_index([td]))
            b = index_to_json(build_index([td]))
            self.assertEqual(a, b)
            data = json.loads(a)
            self.assertEqual(data["version"], 1)
            self.assertEqual(list(data["postings"]), sorted(data["postings"]))
            self.assertEqual(list(data["symbols"]), sorted(data["symbols"]))

    def test_skips_hidden_and_junk_dirs(self):
        with tempfile.TemporaryDirectory() as td:
            _write(Path(td), {
                "a.ft": OTHER,
                ".hidden/h.ft": "F hide()=1\n",
                "node_modules/m.ft": "F mod()=1\n",
                "__pycache__/c.ft": "F cac()=1\n",
                "sub/b.ft": "F subfn()=1\n",
            })
            idx = build_index([td])
            self.assertEqual([f["path"] for f in idx["files"]],
                             ["a.ft", "sub/b.ft"])


class TestFtIndexSearch(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        d = Path(self._td.name)
        _write(d, {
            "lib.ft": LIB,
            "main.ft": MAIN,
            "other.ft": OTHER,
            "notes.ft": (
                "// This module sorts nothing; it only explains sorting.\n"
                "F explain()=\"sorts lists\"\n"
            ),
        })
        self.idx = build_index([self._td.name])

    def tearDown(self):
        self._td.cleanup()

    def test_exact_symbol_ranks_first(self):
        hits = search(self.idx, "quicksort")
        paths = [h["path"] for h in hits]
        self.assertEqual(paths[0], "lib.ft")   # exact name boost +6
        self.assertEqual(set(paths), {"lib.ft", "main.ft"})
        self.assertGreater(hits[0]["score"], hits[1]["score"])
        self.assertEqual([s["name"] for s in hits[0]["symbols"]],
                         ["quicksort"])

    def test_terms_accumulate_and_order(self):
        hits = search(self.idx, "greet sortByKey")
        # lib matches sortByKey (term+symbol), other matches greet
        self.assertEqual({h["path"] for h in hits}, {"lib.ft", "other.ft"})
        by_path = {h["path"]: h for h in hits}
        self.assertGreater(by_path["lib.ft"]["score"],
                           by_path["other.ft"]["score"])
        scores = [h["score"] for h in hits]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_subword_and_prefix(self):
        # sub-word of sortByKey: `sort` is an exact sub-word (+4)
        hits = search(self.idx, "sort")
        by_path = {h["path"]: h for h in hits}
        self.assertIn("lib.ft", by_path)
        self.assertTrue(any(s["name"] == "sortByKey"
                            for s in by_path["lib.ft"]["symbols"]))
        # prefix: `quick` matches quicksort (+2) and lists it
        hits = search(self.idx, "quick")
        self.assertEqual(hits[0]["path"], "lib.ft")
        self.assertEqual([s["name"] for s in hits[0]["symbols"]],
                         ["quicksort"])

    def test_doc_comment_symbol_listed(self):
        hits = search(self.idx, "explains")
        by_path = {h["path"]: h for h in hits}
        self.assertIn("notes.ft", by_path)
        self.assertEqual([s["name"] for s in by_path["notes.ft"]["symbols"]],
                         ["explain"])

    def test_no_hits_and_empty_query(self):
        self.assertEqual(search(self.idx, "zzzznotfound"), [])
        self.assertEqual(search(self.idx, ""), [])
        self.assertEqual(search(self.idx, "   "), [])
        self.assertEqual(search(self.idx, "greet", limit=0), [])

    def test_limit(self):
        hits = search(self.idx, "sort", limit=1)
        self.assertEqual(len(hits), 1)

    def test_render(self):
        s = render_summary(self.idx, limit=2)
        self.assertIn("indexed 4 files,", s)
        self.assertIn("... and 2 more files", s)
        h = render_hits(search(self.idx, "greet"), "greet")
        self.assertIn("other.ft:2", h)
        self.assertIn("F greet(name)", h)
        self.assertEqual(render_hits([], "zzz"), "no hits for 'zzz'")


class TestFtIndexCli(unittest.TestCase):
    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_cli_summary_and_json(self):
        with tempfile.TemporaryDirectory() as td:
            _write(Path(td), {"lib.ft": LIB, "main.ft": MAIN})
            rc, out, _ = self._run(["index", td, "--limit", "1"])
            self.assertEqual(rc, 0)
            self.assertIn("indexed 2 files,", out)
            self.assertIn("lib.ft", out)
            rc, out, _ = self._run(["index", td, "--json"])
            self.assertEqual(rc, 0)
            data = json.loads(out)
            self.assertEqual(len(data["files"]), 2)
            self.assertIn("quicksort", data["symbols"])

    def test_cli_output_file(self):
        with tempfile.TemporaryDirectory() as td:
            _write(Path(td), {"lib.ft": LIB})
            outp = str(Path(td) / "idx.json")
            rc, out, _ = self._run(["index", td, "-o", outp])
            self.assertEqual(rc, 0)
            self.assertIn("wrote", out)
            data = json.loads(Path(outp).read_text(encoding="utf-8"))
            self.assertEqual(data["files"][0]["path"], "lib.ft")
            self.assertIn("sortbykey", data["postings"])

    def test_cli_find_text_and_json(self):
        with tempfile.TemporaryDirectory() as td:
            _write(Path(td), {"lib.ft": LIB, "main.ft": MAIN})
            rc, out, _ = self._run(["index", td, "--find", "quicksort"])
            self.assertEqual(rc, 0)
            self.assertIn("hit(s) for 'quicksort'", out)
            self.assertIn("lib.ft", out)
            rc, out, _ = self._run(["index", td, "--find", "quicksort",
                                    "--json", "--limit", "1"])
            self.assertEqual(rc, 0)
            data = json.loads(out)
            self.assertEqual(data["query"], "quicksort")
            self.assertEqual(len(data["hits"]), 1)
            self.assertEqual(data["hits"][0]["path"], "lib.ft")
            rc, out, _ = self._run(["index", td, "--find", "zzzznope"])
            self.assertEqual(rc, 0)
            self.assertIn("no hits", out)

    def test_cli_missing_path_errors(self):
        rc, out, err = self._run(["index", "no_such_dir_xyz"])
        self.assertEqual(rc, 1)
        self.assertIn("ft error:", err)
        self.assertIn("index:", err)

    def test_cli_single_file_argument(self):
        with tempfile.TemporaryDirectory() as td:
            _write(Path(td), {"lib.ft": LIB})
            rc, out, _ = self._run(["index", str(Path(td) / "lib.ft"),
                                    "--json"])
            self.assertEqual(rc, 0)
            data = json.loads(out)
            self.assertEqual([f["path"] for f in data["files"]], ["lib.ft"])


if __name__ == "__main__":
    unittest.main()
