"""Neovim/Vim plugin contract tests: ftdetect, syntax, ftplugin."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

EXT = ROOT / "editors" / "nvim"
FTDETECT = EXT / "ftdetect" / "ft.vim"
SYNTAX = EXT / "syntax" / "ft.vim"
FTPLUGIN = EXT / "ftplugin" / "ft.vim"


class TestNvimExt(unittest.TestCase):
    def test_files_exist(self):
        for p in (FTDETECT, SYNTAX, FTPLUGIN, EXT / "README.md"):
            self.assertTrue(p.is_file(), f"missing {p}")

    def test_ftdetect_maps_ft(self):
        text = FTDETECT.read_text(encoding="utf-8")
        self.assertIn("*.ft", text)
        # force set: stock Vim's `*.ft setf forth` registers first and wins
        # against a plain setfiletype (see test_syntax_hl.py)
        self.assertIn("set filetype=ft", text)

    def test_syntax_core_patterns(self):
        text = SYNTAX.read_text(encoding="utf-8")
        # single-letter glyphs + word keywords
        for w in ("syn keyword ftKeyword F R V T I",
                  "break continue return true false null"):
            self.assertIn(w, text)
        # both comment styles (// and #) are line comments in the lexer
        self.assertIn('"//.*$"', text)
        self.assertIn('"#.*$"', text)
        # anchors stay code: # glued to a word, alnum follows (lexer rule)
        self.assertIn(r'\w\+#\w\+', text)
        # hex + scientific numbers
        self.assertIn(r"0[xX][0-9a-fA-F]+", text)
        self.assertIn("[eE]", text)
        # escapes in strings
        for e in ("n", "t", "r", '"', "\\\\", "0"):
            self.assertIn(e, text)
        # def capture rule binds the name after F/R (lookbehind, not \zs:
        # \zs items start at F/R, the keyword wins and the match dies)
        self.assertIn(r"\%(\<F\s\+\)\@<=\w\+", text)
        self.assertIn(r"\%(\<R\s\+\)\@<=\w\+", text)
        # operator set covers ternary / glue-breaking glyphs
        ops = re.search(r'syn match ftOperator "(.+)"', text).group(1)
        for o in ("&&", ":=", "=>", "~", "?"):
            self.assertIn(o, ops)
        # `..` range: `.` in the single-char class (never folds into float)
        self.assertIn(".", ops)

    def test_syntax_guard_and_case(self):
        text = SYNTAX.read_text(encoding="utf-8")
        self.assertIn('if exists("b:current_syntax")', text)
        self.assertIn('let b:current_syntax = "ft"', text)
        # Abs/abs etc. differ only by case — syntax must be case sensitive
        self.assertIn("syn case match", text)

    def test_builtins_in_sync_with_ft_builtins(self):
        from ft.builtins import BUILTINS

        text = SYNTAX.read_text(encoding="utf-8")
        names: set[str] = set()
        for line in text.splitlines():
            if line.startswith("syn keyword ftBuiltin "):
                names.update(line.split()[3:])
        self.assertEqual(names, set(BUILTINS.keys()))

    def test_ftplugin_comment_settings(self):
        text = FTPLUGIN.read_text(encoding="utf-8")
        self.assertIn("b:did_ftplugin", text)
        self.assertIn("setlocal comments=://,#", text)
        self.assertIn("setlocal commentstring=//\\ %s", text)
        self.assertIn("setlocal suffixesadd=.ft", text)


if __name__ == "__main__":
    unittest.main()
