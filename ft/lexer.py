"""FT token definitions and lexer. From-scratch, no shared code with other langs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List

from .errors import FTLexError

# Abstract keyword glyphs (AI-oriented surface; each is BPE-cheap)
KW = {
    "F": "F",    # define function
    "R": "R",    # define record
    "V": "V",    # for-each
    "T": "T",    # if-statement
    "I": "I",    # import module
    "break": "BREAK",
    "continue": "CONTINUE",
    "return": "RETURN",
    "true": "TRUE",
    "false": "FALSE",
    "null": "NULL",
}

# multi-char operators first
OPS2 = {"==", "!=", "<=", ">=", "=>", "->", "&&", "||", ":=", "+=", "-=", "*=", "/=", ".."}
OPS1 = set("()+-*/%<>=!,.:{}[]?&|~;#@")


@dataclass
class Tok:
    kind: str   # num str id kw op eof
    val: str
    line: int
    col: int
    ws: bool = False  # whitespace/comment precedes this token (breaks call glue)

    def __repr__(self) -> str:
        return f"{self.kind}:{self.val}"


def lex(src: str) -> List[Tok]:
    toks: List[Tok] = []
    i = 0
    n = len(src)
    line = 1
    col = 1

    def adv(k: int = 1) -> None:
        nonlocal i, line, col
        for _ in range(k):
            if i < n and src[i] == "\n":
                line += 1
                col = 1
            else:
                col += 1
            i += 1

    def emit(kind: str, val: str, ln: int, cl: int) -> None:
        nonlocal pending_ws
        toks.append(Tok(kind, val, ln, cl, pending_ws))
        pending_ws = False

    pending_ws = False
    while i < n:
        c = src[i]
        if c in " \t\r\n":
            adv()
            pending_ws = True
            continue
        # FT comment: // or # to EOL (rarely used).
        # A '#' glued to a preceding identifier is an anchor (name#a1), consumed above.
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            while i < n and src[i] != "\n":
                adv()
            pending_ws = True
            continue
        if c == "#":
            while i < n and src[i] != "\n":
                adv()
            pending_ws = True
            continue
        sl, sc = line, col
        # string
        if c == '"':
            adv()
            buf = []
            while i < n and src[i] != '"':
                if src[i] == "\\" and i + 1 < n:
                    nxt = src[i + 1]
                    mp = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "0": "\0", "r": "\r"}
                    if nxt in mp:
                        buf.append(mp[nxt])
                        adv(2)
                        continue
                buf.append(src[i])
                adv()
            if i >= n:
                raise FTLexError("unterminated string", line=sl, col=sc)
            adv()
            emit("str", "".join(buf), sl, sc)
            continue
        # number
        if c.isdigit():
            buf = []
            if c == "0" and i + 1 < n and src[i + 1] in "xX":
                buf.append(src[i])
                buf.append(src[i + 1])
                adv(2)
                while i < n and src[i] in "0123456789abcdefABCDEF":
                    buf.append(src[i])
                    adv()
                emit("num", "".join(buf), sl, sc)
                continue
            seen_dot = False
            while i < n and (src[i].isdigit() or (src[i] == "." and not seen_dot)):
                # `..` is the range operator — never fold it into a float
                if src[i] == "." and i + 1 < n and src[i + 1] == ".":
                    break
                if src[i] == ".":
                    seen_dot = True
                buf.append(src[i])
                adv()
            # scientific notation: 1e-3  2.5E2  1e+4 (exponent digits required)
            if i < n and src[i] in "eE":
                j = i + 1
                if j < n and src[j] in "+-":
                    j += 1
                if j < n and src[j].isdigit():
                    buf.append(src[i])
                    adv()
                    if i < n and src[i] in "+-":
                        buf.append(src[i])
                        adv()
                    while i < n and src[i].isdigit():
                        buf.append(src[i])
                        adv()
            emit("num", "".join(buf), sl, sc)
            continue
        # identifier / keyword  (F R V true false null and names)
        if c.isalpha() or c == "_":
            buf = []
            while i < n and (src[i].isalnum() or src[i] == "_"):
                buf.append(src[i])
                adv()
            # optional stable anchor: name#a3f2
            if i < n and src[i] == "#" and i + 1 < n and src[i + 1].isalnum():
                adv()
                while i < n and (src[i].isalnum() or src[i] == "_"):
                    adv()
            word = "".join(buf)
            kind = "kw" if word in KW else "id"
            emit(kind, word if kind == "id" else KW[word], sl, sc)
            continue
        two = src[i : i + 2]
        if two in OPS2:
            emit("op", two, sl, sc)
            adv(2)
            continue
        if c in OPS1:
            emit("op", c, sl, sc)
            adv()
            continue
        raise FTLexError(f"bad char {c!r}", line=line, col=col)
    emit("eof", "", line, col)
    return toks
