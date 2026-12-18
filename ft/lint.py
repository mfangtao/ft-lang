"""FT lint --fix: safe automatic rewrites for common authoring mistakes.

Rules (only applied when safe):
  L001  `#` comment -> `//` comment (anchors `name#a1` are left alone)
  L002  `? cond {` at statement start -> `T cond {` (if-statement, not ternary)
  L003  `let name = ...` -> `name = ...` (let is not an FT keyword)

Each rewrite is text-level and conservative: pattern-shape is checked so a
ternary `c ? a : b` or an anchor `fn#a3f2` is never touched.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Tuple


@dataclass
class LintFix:
    line: int  # 1-based
    col: int   # 1-based
    rule: str
    message: str


# Statement-start `?` that opens an if-block: `? ... {` before any `:` on the
# same head. Ternary is `c ? a : b` (has `:` before `{`, or no `{`).
_IF_Q_RE = re.compile(r"^([ \t]*)\?([^{:\n]*\{)")

# `let name = ...` / `let name[i] = ...` / `let a, b = ...` at statement start.
_LET_LINE_RE = re.compile(
    r"^([ \t]*)let[ \t]+"
    r"([A-Za-z_][A-Za-z0-9_]*(?:[ \t]*\[[^\]\n]*\])*[ \t]*"
    r"(?:,[ \t]*[A-Za-z_][A-Za-z0-9_]*)*[ \t]*=)"
)


def _mask_anchors_and_strings(src: str) -> str:
    """Return src with string bodies blanked and anchor `#` marked as \\0."""
    out = list(src)
    i = 0
    n = len(src)
    while i < n:
        c = src[i]
        if c == '"':
            out[i] = " "
            i += 1
            while i < n and src[i] != '"':
                if src[i] == "\\" and i + 1 < n:
                    out[i] = " "
                    out[i + 1] = " "
                    i += 2
                    continue
                out[i] = " "
                i += 1
            if i < n:
                out[i] = " "
                i += 1
            continue
        # anchor: ident#alnum  -> keep this # (mark it)
        if c == "#" and i > 0 and (src[i - 1].isalnum() or src[i - 1] == "_"):
            if i + 1 < n and src[i + 1].isalnum():
                out[i] = "\0"
                i += 1
                continue
        i += 1
    return "".join(out)


def _fix_hash_comments(src: str) -> Tuple[str, List[LintFix]]:
    """Rewrite `#` comments to `//`. Anchors and strings stay untouched."""
    masked = _mask_anchors_and_strings(src)
    fixes: List[LintFix] = []
    out_lines = src.split("\n")
    mask_lines = masked.split("\n")
    for li, (oline, mline) in enumerate(zip(out_lines, mask_lines)):
        chars = list(oline)
        changed = False
        for ci, ch in enumerate(oline):
            if ch == "#" and ci < len(mline) and mline[ci] == "#":
                chars[ci] = "/"
                chars.insert(ci + 1, "/")
                fixes.append(LintFix(li + 1, ci + 1, "L001",
                                     "normalize `#` comment to `//`"))
                changed = True
                break  # one comment start per line
        if changed:
            out_lines[li] = "".join(chars)
    return "\n".join(out_lines), fixes


def _fix_q_if(src: str) -> Tuple[str, List[LintFix]]:
    """`? cond {` at line start -> `T cond {` (if-statement, not ternary)."""
    fixes: List[LintFix] = []
    out_lines = src.split("\n")
    for li, line in enumerate(out_lines):
        m = _IF_Q_RE.match(line)
        if not m:
            continue
        indent = m.group(1)
        out_lines[li] = indent + "T" + line[len(indent) + 1:]
        fixes.append(LintFix(li + 1, len(indent) + 1, "L002",
                             "rewrite `?` if-statement to `T`"))
    return "\n".join(out_lines), fixes


def _fix_let(src: str) -> Tuple[str, List[LintFix]]:
    fixes: List[LintFix] = []
    out_lines = src.split("\n")
    for li, line in enumerate(out_lines):
        m = _LET_LINE_RE.match(line)
        if not m:
            continue
        indent = m.group(1)
        # keep the assignment target and the rest of the line
        out_lines[li] = indent + line[m.start(2):]
        fixes.append(LintFix(li + 1, len(indent) + 1, "L003",
                             "drop `let ` prefix (not FT)"))
    return "\n".join(out_lines), fixes


def lint_source(src: str) -> Tuple[str, List[LintFix]]:
    """Apply all safe fixes. Returns (fixed_src, fixes). Idempotent."""
    fixes: List[LintFix] = []
    cur = src
    for fn in (_fix_hash_comments, _fix_q_if, _fix_let):
        cur, fx = fn(cur)
        fixes.extend(fx)
    return cur, fixes
