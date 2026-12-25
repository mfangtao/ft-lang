"""`ft docs --card` tests: one-page agent card, live tables, budget, CLI."""
from __future__ import annotations

import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft import card as C
from ft.api import run as ft_run
from ft.builtins import BUILTINS, BUILTIN_ARITY
from ft.cli import main
from ft.errors import FTError
from ft.version import __version__


def _examples(text: str):
    """Yield (program, expected_lines) for each runnable line of the examples block."""
    sec = text[text.index("## Examples"):text.index("## Tooling")]
    for line in sec.splitlines()[1:]:
        if not line.strip():
            continue
        code, exp = line.rsplit("  # => ", 1)
        yield code, exp.split(" then ")


class TestDocsCard(unittest.TestCase):
    def test_card_under_8000_char_budget(self):
        self.assertEqual(C.CARD_MAX_CHARS, 8000)
        text = C.build_card()
        self.assertLessEqual(len(text), 8000)
        # not trivially small: the card carries real content
        self.assertGreater(len(text), 4000)

    def test_deterministic(self):
        self.assertEqual(C.build_card(), C.build_card())

    def test_header_version_and_builtin_count(self):
        text = C.build_card()
        first = text.splitlines()[0]
        self.assertIn(f"v{__version__}", first)
        self.assertIn(f"{len(BUILTINS)} builtins", first)
        self.assertIn("ft docs --card", first)

    def test_all_sections_present(self):
        text = C.build_card()
        for marker in ("## Grammar", "## Rules that bite", "## Builtins",
                       "## Builtin notes", "## Diagnostics", "## Examples",
                       "## Tooling"):
            self.assertIn(marker, text)

    def test_builtin_groups_partition_registry(self):
        groups = C.builtin_groups()
        seen = [n for names, _, _ in groups for n in names]
        self.assertEqual(len(seen), len(set(seen)))  # no name twice
        self.assertEqual(set(seen), set(BUILTINS))  # every builtin listed
        # aliases really share one implementation
        for names, lo, hi in groups:
            impls = {id(BUILTINS[n]) for n in names}
            self.assertEqual(len(impls), 1)
            ar = BUILTIN_ARITY.get(names[0]) or BUILTIN_ARITY.get(names[-1])
            if ar is not None:
                self.assertEqual((lo, hi), ar)

    def test_builtins_block_lists_every_name_with_arity(self):
        block = C.builtins_block()
        self.assertIn(f"{len(BUILTINS)} names", block)
        for names, lo, hi in C.builtin_groups():
            token = f"{','.join(names)}:{C._arity_tag(lo, hi)}"
            self.assertIn(token, block)
        # spot checks of the tag shapes: fixed / optional / variadic
        self.assertIn("Z,len:1", block)
        self.assertIn("G,get:2-3", block)
        self.assertIn("Fmt:1+", block)

    def test_arity_tag_shapes(self):
        self.assertEqual(C._arity_tag(2, 2), "2")
        self.assertEqual(C._arity_tag(1, 2), "1-2")
        self.assertEqual(C._arity_tag(1, None), "1+")

    def test_live_codes_detected(self):
        live = C.live_codes()
        for code in ("E001", "E201", "E203", "E204", "E205", "E206",
                     "W101", "W201", "E202", "L001", "L014", "L018"):
            self.assertIn(code, live)
        # sorted + no duplicates
        self.assertEqual(live, sorted(set(live)))

    def test_codes_block_covers_every_live_code(self):
        block = C.codes_block()
        for code in C.live_codes():
            self.assertIn(f"{code} {C.CODE_MEANINGS[code]}", block)

    def test_missing_code_meaning_raises(self):
        saved = dict(C.CODE_MEANINGS)
        try:
            del C.CODE_MEANINGS["E001"]
            with self.assertRaises(FTError) as cm:
                C.build_card()
            self.assertIn("E001", str(cm.exception))
        finally:
            C.CODE_MEANINGS.clear()
            C.CODE_MEANINGS.update(saved)

    def test_over_budget_raises(self):
        with self.assertRaises(FTError) as cm:
            C.build_card(max_chars=100)
        self.assertIn("over the 100-char budget", str(cm.exception))

    def test_examples_run_and_match_documented_stdout(self):
        text = C.build_card()
        n = 0
        for code, expected in _examples(text):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                ft_run(code)
            got = [ln for ln in buf.getvalue().splitlines()]
            self.assertEqual(got, expected, f"example output drifted: {code}")
            n += 1
        self.assertGreaterEqual(n, 5)

    def test_cli_card_stdout(self):
        buf = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            rc = main(["docs", "--card"])
        self.assertEqual(rc, 0)
        self.assertEqual(buf.getvalue(), C.build_card())
        self.assertEqual(err.getvalue(), "")

    def test_cli_card_output_file(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "card.md"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["docs", "--card", "-o", str(out)])
            self.assertEqual(rc, 0)
            self.assertIn(f"wrote {out}", buf.getvalue())
            self.assertEqual(out.read_text(encoding="utf-8"), C.build_card())

    def test_cli_without_card_errors(self):
        buf = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            rc = main(["docs"])
        self.assertEqual(rc, 2)
        self.assertEqual(buf.getvalue(), "")
        self.assertIn("--card", err.getvalue())
        self.assertIn("ft doc", err.getvalue())

    def test_cli_subprocess_is_utf8_and_fits_page(self):
        # both the ambient encoding and a legacy Windows codepage (cp1252 can
        # encode · and —, so a plain sys.stdout.write would leak cp1252 bytes)
        import os
        for ioenc in (None, "cp1252"):
            env = dict(os.environ)
            if ioenc is None:
                env.pop("PYTHONIOENCODING", None)
            else:
                env["PYTHONIOENCODING"] = ioenc
            r = subprocess.run(
                [sys.executable, "-m", "ft", "docs", "--card"],
                cwd=str(ROOT), capture_output=True, env=env,
            )
            self.assertEqual(r.returncode, 0,
                             f"[{ioenc}] {r.stderr.decode('utf-8', 'replace')}")
            out = r.stdout.decode("utf-8")
            self.assertEqual(out, C.build_card(), f"[{ioenc}] bytes drifted")
            self.assertLessEqual(len(out), 8000)
            self.assertIn(f"v{__version__}", out)
            self.assertIn("Guard(expr, fallback)", out)


if __name__ == "__main__":
    unittest.main()
