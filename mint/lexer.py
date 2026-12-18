"""Mint lexer — BPE-friendly ASCII tokens, no exotic Unicode."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator


KEYWORDS = {
    "f", "fn", "p", "m", "e", "let", "if", "else", "while", "for", "in",
    "case", "true", "false", "null",
}

# Types are ordinary identifiers; parser recognizes them in type position.
# Short names: i f s b u v d o

TWO_CHAR = {"==", "!=", "<=", ">=", "&&", "||", "->", "=>"}
ONE_CHAR = set("()+-*/%<>=!,.:{}[]?")


@dataclass
class Tok:
    kind: str  # num, str, id, kw, op, eof
    value: str
    line: int
    col: int

    def __repr__(self) -> str:
        return f"{self.kind}:{self.value}"


class LexError(SyntaxError):
    pass


def tokenize(src: str) -> list[Tok]:
    toks: list[Tok] = []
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

    while i < n:
        c = src[i]
        # whitespace
        if c in " \t\r\n":
            adv()
            continue
        # comments: # to EOL
        if c == "#":
            while i < n and src[i] != "\n":
                adv()
            continue
        start_line, start_col = line, col
        # strings
        if c == '"':
            adv()
            buf = []
            while i < n and src[i] != '"':
                if src[i] == "\\" and i + 1 < n:
                    nxt = src[i + 1]
                    mapping = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "0": "\0"}
                    if nxt in mapping:
                        buf.append(mapping[nxt])
                        adv(2)
                        continue
                buf.append(src[i])
                adv()
            if i >= n:
                raise LexError(f"unterminated string at {start_line}:{start_col}")
            adv()
            toks.append(Tok("str", "".join(buf), start_line, start_col))
            continue
        # numbers
        if c.isdigit() or (c == "." and i + 1 < n and src[i + 1].isdigit()):
            buf = []
            if c == "0" and i + 1 < n and src[i + 1] in "xX":
                buf.append(src[i])
                buf.append(src[i + 1])
                adv(2)
                while i < n and src[i] in "0123456789abcdefABCDEF":
                    buf.append(src[i])
                    adv()
                toks.append(Tok("num", "".join(buf), start_line, start_col))
                continue
            seen_dot = False
            while i < n and (src[i].isdigit() or (src[i] == "." and not seen_dot)):
                if src[i] == ".":
                    # stop if this is field access like x.0 after number? numbers don't follow ident this way
                    seen_dot = True
                buf.append(src[i])
                adv()
            toks.append(Tok("num", "".join(buf), start_line, start_col))
            continue
        # identifiers / keywords
        if c.isalpha() or c == "_":
            buf = []
            while i < n and (src[i].isalnum() or src[i] == "_"):
                buf.append(src[i])
                adv()
            word = "".join(buf)
            toks.append(Tok("kw" if word in KEYWORDS else "id", word, start_line, start_col))
            continue
        # effects marker !ident (keep ! as op; parser reads ident after)
        two = src[i : i + 2]
        if two in TWO_CHAR:
            toks.append(Tok("op", two, start_line, start_col))
            adv(2)
            continue
        if c in ONE_CHAR:
            toks.append(Tok("op", c, start_line, start_col))
            adv()
            continue
        raise LexError(f"unexpected character {c!r} at {line}:{col}")

    toks.append(Tok("eof", "", line, col))
    return toks
