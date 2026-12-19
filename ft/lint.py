"""FT lint --fix: safe automatic rewrites for common authoring mistakes.

Rules (only applied when safe):
  L001  `#` comment -> `//` comment (anchors `name#a1` are left alone)
  L002  `? cond {` at statement start -> `T cond {` (if-statement, not ternary)
  L003  `let name = ...` -> `name = ...` (let is not an FT keyword)
  L004  strip a markdown fence line at file start/end (vendor wrappers)
  L005  `V x in xs` -> `V x xs` (`in` is not part of for-each syntax)
  L006  `while cond {` / `While cond {` -> `~ cond {` (body brace required)
  L007  `Print(` -> `O(`
  L008  `Len(` -> `Z(`
  L009  `RETURN` -> `return`

Each rewrite is text-level and conservative: pattern-shape is checked so a
ternary `c ? a : b`, an anchor `fn#a3f2`, or a string/comment body is never
touched.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, List, Match, Optional, Tuple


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

# A markdown code fence on a line of its own (``` or ```ft / ```FT ...).
_FENCE_LINE_RE = re.compile(r"^[ \t]*```[A-Za-z0-9_+-]*[ \t]*$")

# `V name in iterable {` — drop the bogus `in`. The token after `in` must not
# start with `{` (that would make `in` the iterable, e.g. `V x in { ... }`).
_V_IN_RE = re.compile(
    r"^([ \t]*)V([ \t]+)([A-Za-z_][A-Za-z0-9_]*)([ \t]+)(in)([ \t]+)(?=[^{\s])",
    re.M,
)

# `while cond {` / `While cond {` at statement start. The body brace must
# follow on the same line (`[^{\n]*\{`); an assignment before it means the
# brace is a record literal, not a loop body.
_WHILE_RE = re.compile(
    r"^([ \t]*)(while|While)(?![A-Za-z0-9_])([^{\n]*\{)",
    re.M,
)
_WHILE_ASSIGN_RE = re.compile(r"[^=!<>]=[^=]")

# Token renames. Lookbehind/lookahead keep `MyPrint(` / `PRINT` / `x.Print(`
# out of the way; the body is only matched outside strings and comments.
_PRINT_RE = re.compile(r"(?<![A-Za-z0-9_.])Print(?=\()")
_LEN_RE = re.compile(r"(?<![A-Za-z0-9_.])Len(?=\()")
_RETURN_RE = re.compile(r"(?<![A-Za-z0-9_])RETURN(?![A-Za-z0-9_])")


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


def _mask_code(src: str) -> str:
    """Blank string bodies and `//` / `#` comments; keep code tokens in place.

    Output has the same length as `src`, so match offsets apply to both.
    """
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
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            while i < n and src[i] != "\n":
                out[i] = " "
                i += 1
            continue
        if c == "#":
            # anchor `ident#alnum` is code; a plain `#` starts a comment
            if i > 0 and (src[i - 1].isalnum() or src[i - 1] == "_"):
                if i + 1 < n and src[i + 1].isalnum():
                    i += 1
                    continue
            while i < n and src[i] != "\n":
                out[i] = " "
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


def _line_col(src: str, pos: int) -> Tuple[int, int]:
    line = src.count("\n", 0, pos) + 1
    nl = src.rfind("\n", 0, pos)
    col = pos + 1 if nl < 0 else pos - nl
    return line, col


def _fix_on_code(
    src: str,
    pattern: re.Pattern,
    rewrite: Callable[[str, Match], Optional[str]],
    rule: str,
    message: str,
) -> Tuple[str, List[LintFix]]:
    """Apply `rewrite` to every match of `pattern` outside strings/comments.

    `rewrite` may return None to leave a match alone.
    """
    masked = _mask_code(src)
    fixes: List[LintFix] = []
    out: List[str] = []
    last = 0
    for m in pattern.finditer(masked):
        if not masked[m.start():m.end()].strip():
            continue  # match landed inside a string or comment
        new = rewrite(src, m)
        if new is None:
            continue
        out.append(src[last:m.start()])
        out.append(new)
        line, col = _line_col(src, m.start())
        fixes.append(LintFix(line, col, rule, message))
        last = m.end()
    out.append(src[last:])
    return "".join(out), fixes


def _fix_v_in(src: str) -> Tuple[str, List[LintFix]]:
    """`V x in xs {` -> `V x xs {` (`in` is not FT for-each syntax)."""
    def rewrite(s: str, m: Match) -> Optional[str]:
        # drop ` in` (the space before `in` and the token itself); the
        # replacement must cover exactly the match span, not the file tail
        return s[m.start():m.start(4)] + s[m.end(5):m.end()]

    return _fix_on_code(src, _V_IN_RE, rewrite, "L005",
                        "drop `in` from for-each (`V x xs`)")


def _fix_while(src: str) -> Tuple[str, List[LintFix]]:
    """`while cond {` -> `~ cond {` when a body brace follows on the line."""
    def rewrite(s: str, m: Match) -> Optional[str]:
        head = s[m.start(3):m.end(3)]
        if _WHILE_ASSIGN_RE.search(head[:-1]):
            # `while name = {` — the brace opens a record, not a loop body
            return None
        return s[m.start():m.start(2)] + "~" + s[m.end(2):m.end()]

    return _fix_on_code(src, _WHILE_RE, rewrite, "L006",
                        "rewrite `while`/`While` loop to `~`")


def _fix_print(src: str) -> Tuple[str, List[LintFix]]:
    return _fix_on_code(src, _PRINT_RE, lambda s, m: "O", "L007",
                        "rename `Print(` to `O(`")


def _fix_len(src: str) -> Tuple[str, List[LintFix]]:
    return _fix_on_code(src, _LEN_RE, lambda s, m: "Z", "L008",
                        "rename `Len(` to `Z(`")


def _fix_return_kw(src: str) -> Tuple[str, List[LintFix]]:
    return _fix_on_code(src, _RETURN_RE, lambda s, m: "return", "L009",
                        "normalize `RETURN` to `return`")


def _fix_md_fences(src: str) -> Tuple[str, List[LintFix]]:
    """Strip a markdown fence line at the very start and/or end of the file."""
    fixes: List[LintFix] = []
    lines = src.split("\n")
    idxs = [i for i, ln in enumerate(lines) if ln.strip()]
    drop = set()
    if idxs:
        first, last = idxs[0], idxs[-1]
        if _FENCE_LINE_RE.match(lines[first]):
            drop.add(first)
            fixes.append(LintFix(first + 1, 1, "L004",
                                 "strip markdown fence at file start"))
        if last != first and _FENCE_LINE_RE.match(lines[last]):
            drop.add(last)
            fixes.append(LintFix(last + 1, 1, "L004",
                                 "strip markdown fence at file end"))
    if not drop:
        return src, fixes
    out_lines = [ln for i, ln in enumerate(lines) if i not in drop]
    return "\n".join(out_lines), fixes


def lint_source(src: str) -> Tuple[str, List[LintFix]]:
    """Apply all safe fixes. Returns (fixed_src, fixes). Idempotent."""
    fixes: List[LintFix] = []
    cur = src
    for fn in (_fix_hash_comments, _fix_q_if, _fix_let,
               _fix_v_in, _fix_while, _fix_print, _fix_len, _fix_return_kw,
               _fix_md_fences):
        cur, fx = fn(cur)
        fixes.extend(fx)
    return cur, fixes
