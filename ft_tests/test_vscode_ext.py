"""VS Code extension contract tests: manifest, language config, TextMate grammar."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

EXT = ROOT / "editors" / "vscode"
PKG = EXT / "package.json"
LANG_CFG = EXT / "language-configuration.json"
GRAMMAR = EXT / "syntaxes" / "ft.tmLanguage.json"


def _load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


class TestVscodeExt(unittest.TestCase):
    def test_files_exist_and_json_valid(self):
        for p in (PKG, LANG_CFG, GRAMMAR, EXT / "README.md"):
            self.assertTrue(p.is_file(), f"missing {p}")
        for p in (PKG, LANG_CFG, GRAMMAR):
            data = _load(p)
            self.assertIsInstance(data, dict)

    def test_package_contributes_language_and_grammar(self):
        pkg = _load(PKG)
        langs = pkg["contributes"]["languages"]
        self.assertEqual(len(langs), 1)
        self.assertEqual(langs[0]["id"], "ft")
        self.assertIn(".ft", langs[0]["extensions"])
        cfg = EXT / langs[0]["configuration"].lstrip("./")
        self.assertTrue(cfg.is_file(), "language-configuration missing")
        grs = pkg["contributes"]["grammars"]
        self.assertEqual(len(grs), 1)
        self.assertEqual(grs[0]["language"], "ft")
        self.assertEqual(grs[0]["scopeName"], "source.ft")
        gpath = EXT / grs[0]["path"].lstrip("./")
        self.assertTrue(gpath.is_file(), "grammar file missing")
        self.assertIn("vscode", pkg.get("engines", {}))

    def test_language_configuration_pairs(self):
        cfg = _load(LANG_CFG)
        self.assertEqual(cfg["comments"]["lineComment"], "//")
        brackets = {tuple(b) for b in cfg["brackets"]}
        self.assertEqual(brackets, {("(", ")"), ("[", "]"), ("{", "}")})
        closing = {p["close"] for p in cfg["autoClosingPairs"]}
        self.assertTrue({")", "]", "}", '"'} <= closing)
        # every autoClosing pair must be balanced
        for p in cfg["autoClosingPairs"]:
            self.assertEqual(len(p["open"]), 1)
            self.assertEqual(len(p["close"]), 1)

    def test_grammar_includes_resolve(self):
        gram = _load(GRAMMAR)
        self.assertEqual(gram["scopeName"], "source.ft")
        repo = gram["repository"]
        for pat in gram["patterns"]:
            inc = pat.get("include", "")
            self.assertTrue(inc.startswith("#"), pat)
            self.assertIn(inc[1:], repo, f"unresolved include {inc}")

    def test_grammar_core_patterns(self):
        gram = _load(GRAMMAR)
        repo = gram["repository"]
        # keywords: single-letter glyphs + word keywords
        kw_matches = " ".join(p["match"] for p in repo["keywords"]["patterns"])
        for w in ("break", "continue", "return", "true", "false", "null", "FRVTI"):
            self.assertIn(w, kw_matches)
        # both comment styles (// and #) are line comments in the lexer
        cmts = " ".join(p["match"] for p in repo["comments"]["patterns"])
        self.assertIn("//", cmts)
        self.assertIn("#", cmts)
        # anchors: name#a1 stays code (identifier rule), escapes in strings
        self.assertIn("#", repo["identifiers"]["patterns"][0]["match"])
        esc = repo["strings"]["patterns"][0]["patterns"][0]["match"]
        for e in ("n", "t", "r", '"', "\\\\", "0"):
            self.assertIn(e, esc)
        # hex + plain numbers
        nums = " ".join(p["match"] for p in repo["numbers"]["patterns"])
        self.assertIn("0[xX]", nums)
        # def capture rules must precede keywords (same-start tie goes to
        # the earlier pattern, or `F name` never binds entity.name.function)
        order = [p["include"] for p in gram["patterns"]]
        self.assertLess(order.index("#function-defs"), order.index("#keywords"))
        self.assertLess(order.index("#record-defs"), order.index("#keywords"))
        # operator set covers ternary / glue-breaking glyphs
        ops = repo["operators"]["patterns"][0]["match"]
        for o in ("==", "!=", "=>", "&&", ":=", "~", "?", r"\.\.", r"\|\|"):
            self.assertIn(o, ops)

    def test_builtins_in_sync_with_ft_builtins(self):
        from ft.builtins import BUILTINS

        gram = _load(GRAMMAR)
        match = gram["repository"]["builtins"]["patterns"][0]["match"]
        # `\b(?:a|b|...)\b` — names are identifier-shaped, no regex escapes
        body = match.replace(r"\b(?:", "", 1)
        body = body[: -len(r")\b")]
        grammar_names = set(body.split("|"))
        self.assertEqual(grammar_names, set(BUILTINS.keys()))


if __name__ == "__main__":
    unittest.main()
