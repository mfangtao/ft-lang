"""FT Sigla — AI-oriented symbol orthography (只有 AI 使用的符号文).

Maps dense concepts to short ASCII glyphs that are cheap in BPE and
intentionally unreadable as human prose. Used for:
  1. FT language surface (already glyph-based: F R V T ~ ? :)
  2. Interleaved AI notes / reasoning traces (`§`)
  3. Compact structured messages between agents

This module encodes/decodes Sigla text blocks.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

# Core glyph lexicon — each symbol is a 1-token (or cheap) BPE piece.
# Meaning is conventional for FT agents; humans are not the audience.

GLYPH: Dict[str, str] = {
    # structural
    "§": "NOTE",      # start of a sigla block
    "¶": "END",       # end
    "→": "MAP",       # maps to / leads to
    "∵": "WHY",       # because
    "∴": "SO",        # therefore
    "≡": "DEF",       # defined as
    "≠": "NEQ",
    "≤": "LE",
    "≥": "GE",
    "×": "FAIL",
    "√": "OK",
    "⊙": "SELF",      # self-reference / this agent
    "◎": "OTHER",     # other agent
    "□": "TASK",
    "◇": "IDEA",
    "★": "GOAL",
    "⚠": "RISK",
    "⏱": "TIME",
    "⚡": "FAST",
    "♻": "LOOP",
    "✉": "MSG",
    "⌘": "CMD",
    "⌥": "ALT",
    "⇧": "MORE",
    "⌀": "NULL",
}

# Dense code phrases for common agent verbs
PHRASE: Dict[str, str] = {
    "§do": "execute command",
    "§chk": "verify",
    "§fail": "on error",
    "§rep": "repeat until",
    "§ask": "request input",
    "§got": "received",
    "§emit": "output result",
    "§hold": "keep in context",
    "§drop": "discard",
    "§link": "attach reference",
    "§tok": "token budget",
    "§trd": "tradeoff",
}

# Reverse maps
GLYPH_REV = {v: k for k, v in GLYPH.items()}
PHRASE_REV = {v: k for k, v in PHRASE.items()}


def encode_note(key: str, value: str) -> str:
    """Encode a short structured note line in Sigla."""
    g = GLYPH_REV.get(key.upper(), key)
    return f"§{g}≡{value}¶"


def decode_note(line: str) -> Tuple[str, str]:
    s = line.strip()
    if s.startswith("§"):
        s = s[1:]
    if s.endswith("¶"):
        s = s[:-1]
    if "≡" in s:
        k, v = s.split("≡", 1)
        return GLYPH.get(k, k), v
    return s, ""


def pack(msg: str) -> str:
    """Light compression of English/Chinese agent notes into Sigla markers.
    Replaces known phrases; wraps in §...¶. Not cryptographic — just dense."""
    out = msg
    for human, code in PHRASE_REV.items():
        out = out.replace(human, code)
    for human, g in GLYPH_REV.items():
        out = out.replace(human, g)
    return f"§{out}¶"


def unpack(msg: str) -> str:
    s = msg.strip()
    if s.startswith("§"):
        s = s[1:]
    if s.endswith("¶"):
        s = s[:-1]
    for code, human in PHRASE.items():
        s = s.replace(code, human)
    for g, human in GLYPH.items():
        s = s.replace(g, human)
    return s


def spec_table() -> List[Tuple[str, str, str]]:
    rows = [(k, v, "glyph") for k, v in GLYPH.items()]
    rows += [(k, v, "phrase") for k, v in PHRASE.items()]
    return rows
