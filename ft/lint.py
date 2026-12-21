"""FT lint --fix: safe automatic rewrites for common authoring mistakes.

Rules (only applied when safe):
  L001  `#` comment -> `//` comment (anchors `name#a1` are left alone)
  L002  `? cond {` at statement start -> `T cond {` (if-statement, not ternary)
  L003  `let name = ...` -> `name = ...` (let is not an FT keyword)
  L004  strip a markdown fence line at file start/end (vendor wrappers)
  L005  `V x in xs` -> `V x xs`; `V x in a..b` -> `V x Rg(a,b)` (`in` is not
        for-each syntax; a bare `V x a..b` would be illegal)
  L006  `while cond {` / `While cond {` -> `~ cond {` (body brace required)
  L007  `Print(` -> `O(`
  L008  `Len(` -> `Z(`
  L009  `RETURN` -> `return`
  L010  `F f(p)=c?x:{ ... }` -> `F f(p){T c{x}:{ ... }}` (block-else, parse-oracle)
  L011  `W cond {` / `W(cond) {` -> `~ cond {` (pseudo-keyword while, parse-oracle)
  L012  `If cond {` / `if cond {` (+ else / else-if) -> `T ...` (parse-oracle)
  L013  `W(a, b)` -> `Write(a, b)` (2-arg call only; no `{` follows)
  L014  bare map key `{qty:...}` -> `{"qty":...}` when the same name is read
        as a string index (`m["qty"]`) and never as a dynamic index (`m[qty]`);
        record literals `Name{f:1}` are not MapLit so they are never touched
  L015  expression-position `T` (after `=` `(` `,` `[`) -> dropped — `T` is a
        statement keyword, so `med=T c?a:b` never parses (error-class gated:
        the parse error must be `unexpected keyword T` at a matched `T`)
  L016  a stray `)` / `]` / `}` the parser flagged after a valid prefix ->
        removed (error-class gated: `got ')'` / `unexpected token '}'` at the
        exact reported position, and the source char must be that closer)
  L017  `C(a,b,c)` / `concat(a,b,c)` -> left-nested `C(C(a,b),c)` — both are
        strictly binary builtins (arity 2), so 3+ args always crash at runtime;
        skipped when the user redefines `F C(` / `C=`
  L018  a `~` loop whose matching `}` is immediately followed by an
        assignment to a loop-condition variable (`} i=i+1` — the increment
        escaped the loop) -> remove that `}` (whole-file parse-oracle: the
        file must fail to parse before and parse after, so a healthy program
        whose increment legitimately follows the loop is never touched)

Each rewrite is text-level and conservative: pattern-shape is checked so a
ternary `c ? a : b`, an anchor `fn#a3f2`, or a string/comment body is never
touched. L010-L012 additionally require the parse-oracle: the original span
must fail to parse and the rewritten span must parse — so map-else
(`F f()=c?1:{a:2}`), juxtaposition (`W x {a:1}`), and 2-arg calls
(`If(a, b) {`) are left alone. L015/L016 only act when the parse error class
itself proves the token is illegal at that spot (the prefix before the error
position already parsed), so they compose across files with several errors.
L018 uses the same whole-file parse-oracle as L010-L012 and runs before
L016, so the real extra `}` is removed instead of the parser-flagged
trailing one.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, List, Match, Optional, Set, Tuple

from . import ast as A
from .errors import FTError
from .parser import parse as _parse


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

# L010: `F name(params) [ret] = <ternary with block-else>`
_F_HEAD_RE = re.compile(
    r"\bF[ \t]+([A-Za-z_][A-Za-z0-9_]*)[ \t]*\(([^()]*)\)"
    r"(?:[ \t]+([A-Za-z_][A-Za-z0-9_<>]*))?[ \t]*=[ \t]*"
)

# L011: statement-start `W cond {` / `W(cond) {` (pseudo-keyword while).
_W_WHILE_RE = re.compile(
    r"^([ \t]*)(W)(?![A-Za-z0-9_])([^{\n]*\{)",
    re.M,
)

# L012: statement-start `If cond {` / `if cond {`.
_IF_KW_RE = re.compile(
    r"^([ \t]*)(If|if)(?![A-Za-z0-9_])([^{\n]*\{)",
    re.M,
)

# L013: `W(` call (renamed to `Write(` when it has exactly 2 args).
_W_CALL_RE = re.compile(r"(?<![A-Za-z0-9_.])W[ \t]*\(")

# A user-defined `W` / `If` disables the pseudo-keyword rewrites for that name.
_USER_W_RE = re.compile(r"\bF[ \t]+W[ \t]*\(|\bW[ \t]*(?:\[[^\]]*\])*[ \t]*=[^=]")
_USER_IF_RE = re.compile(r"\bF[ \t]+(?:If|if)[ \t]*\(")

# After a rewritten function body, these chars would continue the expression.
_CONT_CHARS = set("+-*/%&|<>^=!?.[,(")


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


def _parses(src: str) -> bool:
    try:
        _parse(src)
        return True
    except FTError:
        return False
    except Exception:
        return False


def _match_brace(masked: str, open_pos: int) -> int:
    """Index of the `}` matching `{` at `open_pos`, or -1. `masked` is `_mask_code`."""
    depth = 0
    for i in range(open_pos, len(masked)):
        c = masked[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
    return -1


def _skip_ws(masked: str, i: int) -> int:
    n = len(masked)
    while i < n and masked[i] in " \t\r\n":
        i += 1
    return i


def _word_at(masked: str, i: int) -> str:
    n = len(masked)
    j = i
    while j < n and (masked[j].isalnum() or masked[j] == "_"):
        j += 1
    return masked[i:j]


def _scan_ternary_else_brace(masked: str, start: int) -> Tuple[int, int, int]:
    """Find top-level `?` … `:` `{` in an expression body.

    Returns (qmark, colon, brace) offsets, or (-1, -1, -1). The `:` matched is
    the one belonging to the first top-level `?` (ternary is right-associative).
    """
    depth = 0
    q = -1
    i = start
    n = len(masked)
    while i < n:
        c = masked[i]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if depth < 0:
                return -1, -1, -1
        elif depth == 0 and c == "?" and q < 0:
            q = i
        elif depth == 0 and c == ":" and q >= 0:
            j = _skip_ws(masked, i + 1)
            if j < n and masked[j] == "{":
                return q, i, j
            return -1, -1, -1
        i += 1
    return -1, -1, -1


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


def _scan_v_in_range(masked: str, start: int) -> Tuple[int, int, int]:
    """Locate a top-level `a..b` range in the iterable after `V name in`.

    `start` is the first iterable offset (just past the `in` token). Returns
    ``(range_start, dot_pos, range_end)`` covering the range span and the
    `..` operator, or ``(-1, -1, -1)`` when there is no range. The span
    stops before the body `:`/`{`/`;`/newline and excludes trailing
    whitespace and blanked comments. Ternary `a ? b : c` in the end operand
    is kept inside the range (it binds tighter than the `:` separator).
    """
    n = len(masked)
    i = start
    while i < n and masked[i] in " \t":
        i += 1
    r0 = i
    depth = 0
    dot = -1
    j = i
    while j < n:
        c = masked[j]
        if depth == 0:
            # `{` at depth 0 is the body brace (no `Name{` rec in loop
            # headers) — it ends the iterable before any range appears
            if c == "." and j + 1 < n and masked[j + 1] == ".":
                dot = j
                break
            if c in "{;}\n:":
                return -1, -1, -1
            if c in "([{":
                depth = 1
            elif c in ")]}":
                return -1, -1, -1
        else:
            if c in "([{":
                depth += 1
            elif c in ")]}":
                depth -= 1
        j += 1
    if dot < 0:
        return -1, -1, -1
    j = dot + 2
    depth = 0
    ternary = 0
    while j < n:
        c = masked[j]
        if depth == 0:
            if c == "?":
                ternary += 1
            elif c == ":":
                if ternary:
                    ternary -= 1
                else:
                    break
            elif c in "{;\n}":
                break
            elif c in "([{":
                depth = 1
            elif c in ")]}":
                break
        else:
            if c in "([{":
                depth += 1
            elif c in ")]}":
                depth -= 1
        j += 1
    end = j
    while end > dot + 2 and masked[end - 1] in " \t":
        end -= 1
    if end <= dot + 2:
        return -1, -1, -1
    return r0, dot, end


def _fix_v_in(src: str) -> Tuple[str, List[LintFix]]:
    """`V x in xs` -> `V x xs`; `V x in a..b` -> `V x Rg(a,b)` (L005).

    `in` is not FT for-each syntax. A range iterable is rewritten to the
    `Rg(...)` call that the `for name in a..b` sugar produces (`0..b` becomes
    `Rg(b)`), because a bare `V x a..b` is illegal. Both rewrites are
    parse-oracle gated: the range text must mean what `for _ in a..b` means.
    """
    masked = _mask_code(src)
    fixes: List[LintFix] = []
    reps: List[Tuple[int, int, str]] = []
    for m in _V_IN_RE.finditer(masked):
        if not masked[m.start():m.end()].strip():
            continue
        r0, dot, r1 = _scan_v_in_range(masked, m.end())
        if r0 >= 0:
            start_txt = src[r0:dot].strip()
            end_txt = src[dot + 2:r1].strip()
            if start_txt and end_txt:
                zero = start_txt.isdigit() and int(start_txt) == 0
                rg = f"Rg({end_txt})" if zero else f"Rg({start_txt},{end_txt})"
                if (_parses(f"F _t(){{for _ in {start_txt}..{end_txt} {{}}}}")
                        and _parses(f"F _t(){{V _ {rg} {{}}}}")):
                    # replace `in` + spaces + range with the `Rg(...)` call
                    reps.append((m.start(5), r1, rg))
                    line, col = _line_col(src, m.start())
                    fixes.append(LintFix(
                        line, col, "L005",
                        f"rewrite range iterable to `{rg}`"))
                    continue
        # plain form: drop ` in` (the space before `in` and the token itself)
        new = src[m.start():m.start(4)] + src[m.end(5):m.end()]
        reps.append((m.start(), m.end(), new))
        line, col = _line_col(src, m.start())
        fixes.append(LintFix(line, col, "L005",
                             "drop `in` from for-each (`V x xs`)"))
    if not reps:
        return src, fixes
    out = src
    for s, e, new in sorted(reps, key=lambda r: -r[0]):
        out = out[:s] + new + out[e:]
    return out, fixes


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


def _fix_f_ternary_block(src: str) -> Tuple[str, List[LintFix]]:
    """L010: `F f(p)=c?x:{ ... }` -> `F f(p){T c{x}:{ ... }}` (block-else only).

    The else `{` must be a statement block, not a map literal. The parse-oracle
    decides: rewrite only when the original function fails to parse and the
    rewrite parses.
    """
    masked = _mask_code(src)
    fixes: List[LintFix] = []
    reps: List[Tuple[int, int, str]] = []
    for m in _F_HEAD_RE.finditer(masked):
        if not masked[m.start():m.end()].strip():
            continue
        q, colon, brace = _scan_ternary_else_brace(masked, m.end())
        if q < 0:
            continue
        close = _match_brace(masked, brace)
        if close < 0:
            continue
        nxt = _skip_ws(masked, close + 1)
        if nxt < len(masked) and masked[nxt] in _CONT_CHARS:
            continue  # expression continues past the block — leave it alone
        head_start = m.start()
        span_end = close
        original = src[head_start:span_end + 1]
        params = src[m.start(2):m.end(2)]
        ret = ""
        if m.group(3):
            ret = " " + src[m.start(3):m.end(3)]
        cond = src[m.end():q]
        then = src[q + 1:colon]
        else_body = src[brace:close + 1]
        name = src[m.start(1):m.end(1)]
        rewritten = (
            f"F {name}({params}){ret} {{T {cond}{{{then}}}:{else_body}}}"
        )
        if _parses(original):
            continue  # map-else or already-valid — never touch
        if not _parses(rewritten):
            continue
        reps.append((head_start, span_end + 1, rewritten))
        line, col = _line_col(src, head_start)
        fixes.append(LintFix(line, col, "L010",
                             "rewrite `F f()=c?x:{}` block-else to `T` body"))
    if not reps:
        return src, fixes
    out = src
    for start, end, new in sorted(reps, key=lambda r: -r[0]):
        out = out[:start] + new + out[end:]
    return out, fixes


def _fix_w_while(src: str) -> Tuple[str, List[LintFix]]:
    """L011: `W cond {` / `W(cond) {` -> `~ cond {` (pseudo-keyword while)."""
    masked = _mask_code(src)
    if _USER_W_RE.search(masked):
        return src, []
    fixes: List[LintFix] = []
    reps: List[Tuple[int, int, str]] = []
    for m in _W_WHILE_RE.finditer(masked):
        if not masked[m.start():m.end()].strip():
            continue
        head = m.group(3)[:-1]  # drop the trailing `{`
        if _WHILE_ASSIGN_RE.search(head):
            continue  # `W x = {` — record literal, not a loop body
        brace = m.end() - 1
        close = _match_brace(masked, brace)
        if close < 0:
            continue
        w_pos = m.start(2)
        original = src[w_pos:close + 1]
        rewritten = "~" + original[1:]
        if _parses(original):
            continue  # juxtaposition `W x {a:1}` parses — leave it
        if not _parses(rewritten):
            continue
        reps.append((w_pos, w_pos + 1, "~"))
        line, col = _line_col(src, w_pos)
        fixes.append(LintFix(line, col, "L011",
                             "rewrite pseudo-keyword `W` loop to `~`"))
    if not reps:
        return src, fixes
    out = src
    for start, end, new in sorted(reps, key=lambda r: -r[0]):
        out = out[:start] + new + out[end:]
    return out, fixes


def _fix_if_kw(src: str) -> Tuple[str, List[LintFix]]:
    """L012: `If cond {` / `if cond {` (+ `else` / `else if`) -> `T` form.

    `else` becomes `:` and `else if` becomes `:T`. The whole if/else chain is
    one span; the parse-oracle must fail on the original and pass on the
    rewrite (wrapped in a dummy loop so `break`/`continue` stay legal).
    """
    masked = _mask_code(src)
    if _USER_IF_RE.search(masked):
        return src, []
    fixes: List[LintFix] = []
    reps: List[Tuple[int, int, str]] = []
    for m in _IF_KW_RE.finditer(masked):
        if not masked[m.start():m.end()].strip():
            continue
        if _WHILE_ASSIGN_RE.search(m.group(3)[:-1]):
            continue  # `If x = {` — record literal, not an if body
        chain_reps: List[Tuple[int, int, str]] = []
        # If/if -> T
        chain_reps.append((m.start(2), m.end(2), "T"))
        brace = m.end() - 1
        close = _match_brace(masked, brace)
        if close < 0:
            continue
        span_end = close
        # else / else-if chain
        ok = True
        while True:
            j = _skip_ws(masked, span_end + 1)
            if _word_at(masked, j) != "else":
                break
            else_start = j
            else_end = j + 4
            k = _skip_ws(masked, else_end)
            w = _word_at(masked, k)
            if w in ("if", "If"):
                chain_reps.append((else_start, k + len(w), ":T"))
                brace2 = _skip_ws(masked, k + len(w))
                # cond then `{` on the same head line
                line_end = masked.find("\n", brace2)
                if line_end < 0:
                    line_end = len(masked)
                brace_pos = masked.find("{", brace2, line_end)
                if brace_pos < 0:
                    ok = False
                    break
                close2 = _match_brace(masked, brace_pos)
                if close2 < 0:
                    ok = False
                    break
                span_end = close2
                continue
            if w == "" and k < len(masked) and masked[k] == "{":
                chain_reps.append((else_start, else_end, ":"))
                close2 = _match_brace(masked, k)
                if close2 < 0:
                    ok = False
                    break
                span_end = close2
                break
            ok = False  # `else` not followed by `{` or `if` — bail out
            break
        if not ok:
            continue
        start = m.start(2)
        original = src[start:span_end + 1]
        pieces: List[str] = []
        cursor = start
        for a, b, new in sorted(chain_reps, key=lambda r: r[0]):
            pieces.append(src[cursor:a])
            pieces.append(new)
            cursor = b
        pieces.append(src[cursor:span_end + 1])
        rewritten = "".join(pieces)
        wrapped_o = "~ 1 {\n" + original + "\n}"
        wrapped_r = "~ 1 {\n" + rewritten + "\n}"
        if _parses(wrapped_o):
            continue
        if not _parses(wrapped_r):
            continue
        reps.append((start, span_end + 1, rewritten))
        line, col = _line_col(src, start)
        fixes.append(LintFix(line, col, "L012",
                             "rewrite pseudo-keyword `If`/`if` to `T`"))
    if not reps:
        return src, fixes
    out = src
    for s, e, new in sorted(reps, key=lambda r: -r[0]):
        out = out[:s] + new + out[e:]
    return out, fixes


def _fix_w_write(src: str) -> Tuple[str, List[LintFix]]:
    """L013: `W(a, b)` -> `Write(a, b)` when it is a 2-arg call and no `{` follows."""
    masked = _mask_code(src)
    if _USER_W_RE.search(masked):
        return src, []
    fixes: List[LintFix] = []
    reps: List[Tuple[int, int, str]] = []
    for m in _W_CALL_RE.finditer(masked):
        if not masked[m.start():m.end()].strip():
            continue
        open_p = m.end() - 1  # the `(`
        depth = 0
        commas = 0
        close_p = -1
        i = open_p
        n = len(masked)
        while i < n:
            c = masked[i]
            if c in "([{":
                depth += 1
            elif c in ")]}":
                depth -= 1
                if depth == 0:
                    close_p = i
                    break
                if depth < 0:
                    break
            elif c == "," and depth == 1:
                commas += 1
            i += 1
        if close_p < 0 or commas != 1:
            continue  # not exactly 2 args — not `Write`
        rest = close_p + 1
        while rest < n and masked[rest] in " \t":
            rest += 1
        if rest < n and masked[rest] == "{":
            continue  # `W(a, b) {` — leave for the while rule / oracle
        w_pos = m.start()
        reps.append((w_pos, w_pos + 1, "Write"))
        line, col = _line_col(src, w_pos)
        fixes.append(LintFix(line, col, "L013",
                             "rename 2-arg `W(` call to `Write(`"))
    if not reps:
        return src, fixes
    out = src
    for s, e, new in sorted(reps, key=lambda r: -r[0]):
        out = out[:s] + new + out[e:]
    return out, fixes


def _offset_at(src: str, line: int, col: int) -> int:
    """Byte offset of 1-based (line, col) in src, or -1 when out of range."""
    if line < 1 or col < 1:
        return -1
    lines = src.split("\n")
    if line > len(lines):
        return -1
    return sum(len(l) + 1 for l in lines[: line - 1]) + (col - 1)


def _walk_ast(n: A.Node, fn: Callable[[A.Node], None]) -> None:
    """Depth-first walk over every Node reachable from `n` (dataclass fields)."""
    fn(n)
    for f in n.__dataclass_fields__:
        if f in ("line", "col"):
            continue
        v = getattr(n, f)
        if isinstance(v, A.Node):
            _walk_ast(v, fn)
        elif isinstance(v, list):
            for x in v:
                if isinstance(x, A.Node):
                    _walk_ast(x, fn)
                elif isinstance(x, tuple):
                    for y in x:
                        if isinstance(y, A.Node):
                            _walk_ast(y, fn)


def _fix_bare_map_keys(src: str) -> Tuple[str, List[LintFix]]:
    """L014: `{qty:...}` -> `{"qty":...}` with string-index evidence.

    Fires only when the same name is read as a string index (`m["qty"]`,
    `m["qty"]=v`) and never as a dynamic index (`m[qty]`) — so JSON-style
    authoring is repaired while genuine dynamic keys (`{k:1}` read back via
    `m[k]`) and record literals (`Name{f:1}` is RecLit, never a MapLit key)
    stay untouched. Requires a parseable file; the fixpoint loop retries
    after L015/L016 repair the syntax.
    """
    try:
        tree = _parse(src)
    except Exception:
        return src, []
    str_idx: Set[str] = set()
    bare_idx: Set[str] = set()
    keys: List[Tuple[str, int, int]] = []

    def visit(n: A.Node) -> None:
        if isinstance(n, A.Index):
            if isinstance(n.index, A.Str):
                str_idx.add(n.index.value)
            elif isinstance(n.index, A.Name):
                bare_idx.add(n.index.id)
        elif isinstance(n, A.Assign):
            for ix in n.indices:
                if isinstance(ix, A.Str):
                    str_idx.add(ix.value)
                elif isinstance(ix, A.Name):
                    bare_idx.add(ix.id)
        elif isinstance(n, A.MapLit):
            for k, _v in n.pairs:
                if isinstance(k, A.Name):
                    keys.append((k.id, k.line, k.col))

    _walk_ast(tree, visit)
    reps: List[Tuple[int, int, str]] = []
    fixes: List[LintFix] = []
    for name, line, col in keys:
        if name not in str_idx or name in bare_idx:
            continue
        off = _offset_at(src, line, col)
        if off < 0 or src[off:off + len(name)] != name:
            continue
        reps.append((off, off + len(name), f'"{name}"'))
        fixes.append(LintFix(line, col, "L014",
                             f"quote bare map key `{name}` (string-index evidence)"))
    if not reps:
        return src, []
    out = src
    for s, e, new in sorted(reps, key=lambda r: -r[0]):
        out = out[:s] + new + out[e:]
    return out, fixes


def _fix_expr_T(src: str) -> Tuple[str, List[LintFix]]:
    """L015: drop the `T` the parser rejected in expression position.

    `T` is a statement keyword, so `med=T c?a:b` always fails with
    `unexpected keyword T` at that token — the error class itself proves the
    prefix before it parsed and the token is illegal there, so the rewrite
    commits even when other errors remain (the fixpoint loop finishes them).
    """
    try:
        _parse(src)
        return src, []  # parses — no illegal T
    except FTError as e:
        if getattr(e, "message", None) != "unexpected keyword T":
            return src, []
        if not e.line or not e.col:
            return src, []
        lines = src.split("\n")
        if not (1 <= e.line <= len(lines)):
            return src, []
        ln = lines[e.line - 1]
        if not (1 <= e.col <= len(ln)) or ln[e.col - 1] != "T":
            return src, []
        new_ln = ln[: e.col - 1] + ln[e.col:]
        out = "\n".join(lines[: e.line - 1] + [new_ln] + lines[e.line:])
        return out, [LintFix(e.line, e.col, "L015",
                             "drop expression-position `T` (statement keyword)")]
    except Exception:
        return src, []


_CLOSER_GOT_RE = re.compile(r"got '([)\]}])'")
_CLOSER_UNEXP_RE = re.compile(r"unexpected token '([)\]}])'")

# L018: a `~` loop head on one line (`~i<n{`). `~` never appears outside
# loop heads in FT (strings/comments are masked before matching).
_LOOP_HEAD_RE = re.compile(r"(?<![A-Za-z0-9_])~[^{\n]*\{")
# assignment right after a closer: `i=i+1` / `i = i + 1` (not `==`)
_LOOP_INCR_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*=(?!=)")


def _fix_stray_closer(src: str) -> Tuple[str, List[LintFix]]:
    """L016: remove the `)` / `]` / `}` the parser explicitly rejected.

    Gated on the error class and the source char at the reported position
    matching the closer: the prefix before a parse error already parsed, so
    an unexpected closer there is extraneous. A string token whose *content*
    is `)` reports the same message but points at the opening `"`, so the
    char check keeps string bodies safe.
    """
    try:
        _parse(src)
        return src, []
    except FTError as e:
        msg = getattr(e, "message", "") or ""
        m = _CLOSER_GOT_RE.search(msg) or _CLOSER_UNEXP_RE.search(msg)
        if not m or not e.line or not e.col:
            return src, []
        closer = m.group(1)
        lines = src.split("\n")
        if not (1 <= e.line <= len(lines)):
            return src, []
        ln = lines[e.line - 1]
        if not (1 <= e.col <= len(ln)) or ln[e.col - 1] != closer:
            return src, []
        new_ln = ln[: e.col - 1] + ln[e.col:]
        out = "\n".join(lines[: e.line - 1] + [new_ln] + lines[e.line:])
        return out, [LintFix(e.line, e.col, "L016",
                             f"remove stray `{closer}` the parser rejected")]
    except Exception:
        return src, []


def _fix_loop_incr(src: str) -> Tuple[str, List[LintFix]]:
    """L018: a `~` loop closed before its own increment — remove that `}`.

    Vendor shape (t25_tokenize): an extra `}` sits between the loop's
    matching closer and the loop-variable increment (`~i<n{...}` `}`
    `i=i+1`), so the increment escapes the loop and the next `}` closes
    `F main` early — the parser then reports a stray trailing `}` /
    top-level statements, and L016 would delete the *legitimate* main
    closer instead of the real extra one. Gates: the file must fail to
    parse, the statement right after the loop's `}` must be `var=...`
    with `var` named in the loop condition, that assignment must be
    immediately followed by `}`, and deleting the loop's `}` must make
    the whole file parse (parse-oracle, like L010-L012). A healthy
    program parses, so it is never touched.
    """
    if _parses(src):
        return src, []
    masked = _mask_code(src)
    n = len(masked)
    for m in _LOOP_HEAD_RE.finditer(masked):
        open_pos = m.end() - 1  # the `{` that opens the loop body
        close_pos = _match_brace(masked, open_pos)
        if close_pos < 0:
            continue
        j = _skip_ws(masked, close_pos + 1)
        am = _LOOP_INCR_RE.match(masked, j)
        if not am:
            continue  # next statement is not an assignment
        var = am.group(1)
        cond = masked[m.start():open_pos]  # `~i<n`
        if not re.search(r"\b" + re.escape(var) + r"\b", cond):
            continue  # assignment target is not in the loop condition
        # the assignment statement must be immediately followed by `}`
        # (so removing the loop closer swallows only the increment)
        i2, depth = j, 0
        while i2 < n:
            c = masked[i2]
            if c in "([{":
                depth += 1
            elif c == "}" and depth == 0:
                break
            elif c in ")]" and depth > 0:
                depth -= 1
            elif c == "\n" and depth == 0:
                break
            i2 += 1
        if i2 >= n:
            continue
        if masked[i2] != "}":
            k = _skip_ws(masked, i2)  # i2 is the statement-ending newline
            if k >= n or masked[k] != "}":
                continue  # other statements sit between increment and `}`
        out = src[:close_pos] + src[close_pos + 1:]
        if not _parses(out):
            continue  # removing this `}` does not repair the file
        line, col = _line_col(src, close_pos)
        return out, [LintFix(line, col, "L018",
                             f"remove `}}` that closed `~{var}` before its "
                             f"increment (loop increment escaped)")]
    return src, []


_C_CALL_RE = re.compile(r"(?<![A-Za-z0-9_.])(C|concat)\(")
_USER_C_RE = re.compile(r"\bF\s+C\s*\(|\bC\s*=[^=]")
_USER_CONCAT_RE = re.compile(r"\bF\s+concat\s*\(|\bconcat\s*=[^=]")


def _fix_cat_arity(src: str) -> Tuple[str, List[LintFix]]:
    """L017: `C(a,b,c)` -> `C(C(a,b),c)` (both `C` and `concat` are arity 2).

    A 3+ arg call always crashes at runtime (`_cat() takes 2 positional
    arguments`), so left-nesting — the natural `a+b+c` reading — can only
    help. User redefinitions (`F C(`, `C=`) disable the rule, the same way
    L011/L013 guard `W`. Only outermost calls are rewritten per pass; any
    nested 3+ arg call left inside is picked up by the fixpoint loop.
    """
    masked = _mask_code(src)
    user_c = bool(_USER_C_RE.search(masked))
    user_concat = bool(_USER_CONCAT_RE.search(masked))
    if user_c and user_concat:
        return src, []
    if not _parses(src):
        return src, []  # offsets untrustworthy until the parse is repaired
    reps: List[Tuple[int, int, str]] = []
    last_end = -1
    for m in _C_CALL_RE.finditer(masked):
        if m.start() < last_end:
            continue  # inside an already-accepted call; fixpoint re-scans
        name = m.group(1)
        if name == "C" and user_c:
            continue
        if name == "concat" and user_concat:
            continue
        open_p = m.end() - 1
        depth = 0
        close = -1
        commas: List[int] = []
        i = open_p
        n = len(masked)
        while i < n:
            c = masked[i]
            if c in "([{":
                depth += 1
            elif c in ")]}":
                depth -= 1
                if depth == 0:
                    close = i
                    break
            elif c == "," and depth == 1:
                commas.append(i)
            i += 1
        if close < 0 or len(commas) < 2:
            continue  # fewer than 3 args — binary call is fine
        bounds = [open_p + 1] + [c + 1 for c in commas]
        ends = commas + [close]
        pieces = [src[b:e] for b, e in zip(bounds, ends)]
        acc = pieces[0]
        for p in pieces[1:]:
            acc = f"{name}({acc},{p})"
        reps.append((m.start(), close + 1, acc))
        last_end = close + 1
    if not reps:
        return src, []
    out = src
    fixes: List[LintFix] = []
    for s, e, new in sorted(reps, key=lambda r: -r[0]):
        line, col = _line_col(src, s)
        out = out[:s] + new + out[e:]
        fixes.append(LintFix(line, col, "L017",
                             "left-nest 3+ arg `C(`/`concat(` (binary builtin)"))
    if not _parses(out):
        return src, []
    return out, fixes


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
    """Apply all safe fixes. Returns (fixed_src, fixes). Idempotent.

    Body rules run in a small fixpoint loop so nested vendor errors (an `If`
    inside a `W` body inside a `F ...?...:{ }` else-block) each see the others
    already fixed when their parse-oracle runs. Markdown fences stay last so
    the other rules report original line numbers.
    """
    fixes: List[LintFix] = []
    cur = src
    body_fns = (
        _fix_hash_comments, _fix_q_if, _fix_let,
        _fix_v_in, _fix_while, _fix_print, _fix_len, _fix_return_kw,
        _fix_if_kw, _fix_w_while, _fix_w_write, _fix_f_ternary_block,
        # parse-repair first so the AST-based L014 sees a parseable file;
        # L018 before L016: remove the real extra `}` (escaped loop
        # increment) before L016 touches the parser-flagged trailing one
        _fix_expr_T, _fix_loop_incr, _fix_stray_closer,
        _fix_bare_map_keys, _fix_cat_arity,
    )
    for _ in range(6):
        round_fixes: List[LintFix] = []
        for fn in body_fns:
            cur, fx = fn(cur)
            round_fixes.extend(fx)
        fixes.extend(round_fixes)
        if not round_fixes:
            break
    cur, fx = _fix_md_fences(cur)
    fixes.extend(fx)
    return cur, fixes
