"""Headless syntax-highlight verification for editors/ (real tokenization).

The structural editor tests (test_vscode_ext / test_nvim_ext) only check
grammar file shape and builtin sync — a broken match rule would still pass.
This suite runs both highlighters for real on one shared sample and asserts
the group/scope at known positions:

- Vim/Neovim: headless ``vim -es`` with ``editors/nvim`` on rtp, ``synID``
  queries per probe.
- VS Code: TextMate tokenization via node + vscode-textmate
  (``editors/vscode/syntax-tests``; npm deps installed on demand).

Skips when the toolchain is unavailable (no vim / no node+npm / npm install
fails), matching the repo's toolchain-missing-skip convention.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

NVIM_EXT = ROOT / "editors" / "nvim"
TM_DIR = ROOT / "editors" / "vscode" / "syntax-tests"
TOKENIZE_JS = TM_DIR / "tokenize.js"

# Shared sample — ASCII, one construct per line, kept in sync with PROBES.
SAMPLE_LINES = [
    "// slash comment",
    "# hash comment",
    "F fib(n)",
    "R Point",
    "return true",
    "x = name#anchor + len(s) + 0x1F + 1e5",
    'O("str \\n end")',
    "plain_id",
]

# (line 1-based, substring first occurrence, vim group, textmate scope)
PROBES: list[tuple[int, str, str, str]] = [
    (1, "//", "ftComment", "comment.line.double-slash.ft"),
    (2, "#", "ftComment", "comment.line.number-sign.ft"),
    (3, "F", "ftKeyword", "keyword.ft"),
    (3, "fib", "ftFuncDef", "entity.name.function.ft"),
    (4, "R", "ftKeyword", "keyword.ft"),
    (4, "Point", "ftTypeDef", "entity.name.type.ft"),
    (5, "return", "ftKeyword", "keyword.control.ft"),
    (5, "true", "ftKeyword", "constant.language.ft"),
    (6, "name", "ftAnchor", "variable.other.ft"),
    (6, "=", "ftOperator", "keyword.operator.ft"),
    (6, "len", "ftBuiltin", "support.function.builtin.ft"),
    (6, "0x1F", "ftNumber", "constant.numeric.hex.ft"),
    (6, "1e5", "ftNumber", "constant.numeric.ft"),
    (7, '"', "ftString", "string.quoted.double.ft"),
    (7, "\\n", "ftEscape", "constant.character.escape.ft"),
    (8, "plain_id", "", "variable.other.ft"),
]

# probe index groups for per-category test methods
I_COMMENTS = (0, 1, 8)
I_DEFS_KW = (2, 3, 4, 5, 6, 7)
I_LITERALS = (11, 12, 13, 14)
I_OPS_BUILTIN_PLAIN = (9, 10, 15)


def _probe_index(line_no: int, substr: str) -> int:
    """0-based column of the first occurrence of substr on that sample line."""
    return SAMPLE_LINES[line_no - 1].index(substr)


def _write_sample(directory: Path) -> Path:
    p = directory / "sample.ft"
    p.write_text("\n".join(SAMPLE_LINES) + "\n", encoding="ascii")
    return p


def _find_vim() -> str | None:
    """vim first, nvim fallback; include Git for Windows' bundled vim."""
    for name in ("vim", "vim.exe", "nvim", "nvim.exe"):
        p = shutil.which(name)
        if p:
            return p
    candidates = [
        r"C:\Program Files\Git\usr\bin\vim.exe",
        r"C:\Program Files (x86)\Git\usr\bin\vim.exe",
    ]
    git = shutil.which("git")
    if git:
        git_path = Path(git).resolve()
        # <root>/cmd/git.exe or <root>/bin/git → <root>/usr/bin/vim.exe
        for parent in git_path.parents:
            cand = parent / "usr" / "bin" / "vim.exe"
            if cand.is_file():
                candidates.append(str(cand))
                break
    for c in candidates:
        if Path(c).is_file():
            return c
    return None


def _find_node() -> str | None:
    bundled = (
        r"C:\Users\fangtao\AppData\Roaming\Xiaomi MiMo\resources\runtimes"
        r"\win32-x64\node\node.exe"
    )
    for cand in (bundled, "node", "node.exe"):
        try:
            r = subprocess.run(
                [cand, "--version"], capture_output=True, timeout=10
            )
            if r.returncode == 0:
                return cand if Path(cand).is_file() else (shutil.which(cand) or cand)
        except Exception:
            continue
    return None


def _find_npm() -> str | None:
    return shutil.which("npm") or shutil.which("npm.cmd")


def _ensure_tm_deps(node: str, npm: str) -> str | None:
    """Install syntax-tests npm deps on demand; None → caller skips."""
    marker = TM_DIR / "node_modules" / "vscode-textmate" / "package.json"
    if marker.is_file():
        return None
    try:
        r = subprocess.run(
            [npm, "install", "--no-audit", "--no-fund"],
            cwd=str(TM_DIR), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=240,
        )
    except Exception:
        return "npm install failed to run"
    if r.returncode != 0:
        return f"npm install rc={r.returncode}: {(r.stderr or r.stdout or '')[:200]}"
    if not marker.is_file():
        return "npm install did not produce vscode-textmate"
    return None


def _run_vim(vim: str, probes: list[tuple[int, str, str, str]]) -> list[str] | None:
    """Headless synID queries; returns group per probe, or None if the vim
    build has no +syntax (skip)."""
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        sample = _write_sample(tmp)
        out = tmp / "out.txt"
        guard = tmp / "guard.txt"
        cmds = [
            "set encoding=utf-8",
            "set nocompatible",
            "set rtp^=editors/nvim",
            f"if has('syntax') | call writefile(['ok'], '{guard.as_posix()}') | endif",
            "filetype plugin on",
            "syntax on",
            f"edit! {sample.as_posix()}",
            "let out = []",
            "call add(out, 'syn=' . get(b:, 'current_syntax', 'NONE'))",
        ]
        for i, (ln, _sub, _vg, _tg) in enumerate(probes):
            col = _probe_index(ln, _sub) + 1  # synID is 1-based
            cmds.append(
                f"call add(out, 'p{i}=' . synIDattr(synID({ln},{col},0), 'name'))"
            )
        cmds.append(f"call writefile(out, '{out.as_posix()}')")
        cmds.append("qa!")
        # Single chained -c: this vim build silently ignores -S in -es mode,
        # and vim caps -c at 10 commands, so everything is pipe-joined.
        # cwd=ROOT keeps the relative `editors/nvim` rtp entry portable.
        chain = " | ".join(cmds)
        try:
            r = subprocess.run(
                [vim, "-Nu", "NONE", "-n", "-es", "-c", chain],
                cwd=str(ROOT), capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=60,
            )
        except subprocess.TimeoutExpired:
            raise AssertionError(f"vim timed out: {vim}")
        if not guard.is_file():
            return None  # vim without +syntax → skip
        if not out.is_file():
            raise AssertionError(
                f"vim produced no output (rc={r.returncode}): "
                f"{(r.stdout or '') + (r.stderr or '')[:400]}"
            )
        values: dict[str, str] = {}
        for line in out.read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                values[k] = v
        if not values.get("syn", "").startswith("ft"):
            raise AssertionError(
                f"editors/nvim syntax not loaded: {values.get('syn', 'missing')!r}"
            )
        groups = []
        for i in range(len(probes)):
            if f"p{i}" not in values:
                raise AssertionError(f"missing vim result for probe {i}")
            groups.append(values[f"p{i}"])
        return groups


def _run_tm(node: str, probes: list[tuple[int, str, str, str]]) -> list[list[str]]:
    """TextMate tokenization via tokenize.js; returns scope stacks per probe."""
    with tempfile.TemporaryDirectory() as d:
        sample = _write_sample(Path(d))
        try:
            r = subprocess.run(
                [node, str(TOKENIZE_JS), str(sample)],
                cwd=str(TM_DIR), capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=60,
            )
        except subprocess.TimeoutExpired:
            raise AssertionError("tokenize.js timed out")
        if r.returncode != 0:
            raise AssertionError(
                f"tokenize.js rc={r.returncode}: "
                f"{(r.stderr or r.stdout or '')[:400]}"
            )
        lines = json.loads(r.stdout)
    results: list[list[str]] = []
    for ln, sub, _vg, _tg in probes:
        idx = _probe_index(ln, sub)
        tokens = lines[ln - 1]["tokens"]
        hit = next(
            (t for t in tokens if t["start"] <= idx < t["end"]), None
        )
        if hit is None:
            raise AssertionError(f"no token for probe {ln}:{idx} in line {lines[ln - 1]!r}")
        results.append(hit["scopes"])
    return results


class TestVimHeadlessHl(unittest.TestCase):
    """editors/nvim syntax verified through real vim synID queries."""

    groups: list[str] = []

    @classmethod
    def setUpClass(cls):
        vim = _find_vim()
        if not vim:
            raise unittest.SkipTest("no vim/nvim found for headless highlight check")
        cls.groups = _run_vim(vim, PROBES)
        if cls.groups is None:
            raise unittest.SkipTest("vim build lacks +syntax")

    def _expect(self, idxs: tuple[int, ...]) -> None:
        for i in idxs:
            ln, sub, want, _ = PROBES[i]
            got = self.groups[i]
            self.assertEqual(
                got, want,
                f"probe {i} line {ln} {sub!r}: group {got!r} != {want!r}",
            )

    def test_comments_and_anchor(self):
        # `name#anchor` stays code (anchor match starts before the # comment)
        self._expect(I_COMMENTS)

    def test_definitions_and_keywords(self):
        self._expect(I_DEFS_KW)

    def test_numbers_and_string_escape(self):
        self._expect(I_LITERALS)

    def test_operator_builtin_plain(self):
        # plain identifier has no syntax group in vim
        self._expect(I_OPS_BUILTIN_PLAIN)


class TestTextMateHeadlessHl(unittest.TestCase):
    """VS Code grammar verified through real vscode-textmate tokenization."""

    scopes: list[list[str]] = []

    @classmethod
    def setUpClass(cls):
        node = _find_node()
        if not node:
            raise unittest.SkipTest("no node found for TextMate highlight check")
        npm = _find_npm()
        if not npm:
            raise unittest.SkipTest("no npm found for TextMate highlight check")
        err = _ensure_tm_deps(node, npm)
        if err:
            raise unittest.SkipTest(err)
        cls.scopes = _run_tm(node, PROBES)

    def _expect(self, idxs: tuple[int, ...]) -> None:
        for i in idxs:
            ln, sub, _vg, want = PROBES[i]
            got = self.scopes[i]
            self.assertIn(
                want, got,
                f"probe {i} line {ln} {sub!r}: scope {got!r} missing {want!r}",
            )

    def test_comments_and_anchor(self):
        self._expect(I_COMMENTS)

    def test_definitions_and_keywords(self):
        self._expect(I_DEFS_KW)

    def test_numbers_and_string_escape(self):
        self._expect(I_LITERALS)

    def test_operator_builtin_plain(self):
        self._expect(I_OPS_BUILTIN_PLAIN)


if __name__ == "__main__":
    unittest.main()
