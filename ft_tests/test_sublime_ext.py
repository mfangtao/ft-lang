"""Sublime Text package contract tests: syntax file, comment preferences."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

EXT = ROOT / "editors" / "sublime"
SYNTAX = EXT / "FT.sublime-syntax"
PREFS = EXT / "Comments.tmPreferences"


class TestSublimeExt(unittest.TestCase):
    def test_files_exist(self):
        for p in (SYNTAX, PREFS, EXT / "README.md"):
            self.assertTrue(p.is_file(), f"missing {p}")

    def test_syntax_header(self):
        text = SYNTAX.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("%YAML"), "must declare %YAML header")
        self.assertIn("name: FT", text)
        self.assertIn("scope: source.ft", text)
        # file_extensions registers *.ft with Sublime's syntax system
        m = re.search(r"file_extensions:\n(\s+-\s+\S+)", text)
        self.assertIsNotNone(m, "file_extensions block missing")
        self.assertIn("ft", m.group(1))
        self.assertIn("contexts:", text)
        self.assertIn("  main:", text)

    def test_syntax_core_patterns(self):
        text = SYNTAX.read_text(encoding="utf-8")
        # single-letter glyphs + word keywords
        self.assertIn("[FRVTI]", text)
        for grp in ("break|continue|return", "true|false|null"):
            self.assertIn(grp, text)
        # both comment styles (// and #) are line comments in the lexer
        self.assertIn("'//.*$'", text)
        self.assertIn("'#.*$'", text)
        # anchors stay code: # glued to a word, alnum follows (lexer rule)
        self.assertIn("(?:#[A-Za-z0-9_]+)?", text)
        # hex + scientific numbers
        self.assertIn("0[xX][0-9a-fA-F]+", text)
        self.assertIn("[eE]", text)
        # escapes in strings
        for e in ("n", "t", "r", '"', "\\\\", "0"):
            self.assertIn(e, text)
        # def capture rules must precede keywords in `main` (same-start
        # tie goes to the earlier rule, or `F name` never binds
        # entity.name.function)
        self.assertLess(text.index("- include: function-defs"),
                        text.index("- include: keywords"))
        self.assertLess(text.index("- include: record-defs"),
                        text.index("- include: keywords"))
        # comments before operators: `//` must not be eaten by single `/`
        self.assertLess(text.index("- include: comments"),
                        text.index("- include: operators"))
        # operator set covers ternary / glue-breaking glyphs
        m = re.search(r"- match: '(==\|[^']+)'", text)
        self.assertIsNotNone(m, "operators match not found")
        ops = m.group(1)
        for o in ("==", "!=", "=>", "&&", ":=", "~", "?", r"\.\.", r"\|\|"):
            self.assertIn(o, ops)

    def test_builtins_in_sync_with_ft_builtins(self):
        from ft.builtins import BUILTINS

        text = SYNTAX.read_text(encoding="utf-8")
        # the builtins rule is the longest `\b(?:a|b|...)\b` alternation
        # (keywords like break|continue|return share the same shape)
        cands = re.findall(r"match: '\\b\(\?:([^)]+)\)\\b'", text)
        self.assertTrue(cands, "builtins alternation not found")
        body = max(cands, key=len)
        names = set(body.split("|"))
        self.assertEqual(names, set(BUILTINS.keys()))

    def test_comment_prefs_toggle_variables(self):
        prefs = PREFS.read_text(encoding="utf-8")
        self.assertIn("<string>source.ft</string>", prefs)
        self.assertIn("<string>TM_COMMENT_START</string>", prefs)
        self.assertIn("<string>TM_COMMENT_START_2</string>", prefs)
        # primary // and secondary # (both lexer comment styles)
        self.assertIn("<string>// </string>", prefs)
        self.assertIn("<string># </string>", prefs)
        # well-formed plist wrapper
        self.assertIn("<plist version=", prefs)
        self.assertIn("</plist>", prefs)


if __name__ == "__main__":
    unittest.main()
