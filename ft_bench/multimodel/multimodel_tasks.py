"""Multi-model generation eval kit — task index (10 medium tasks).

Each task lives in `ft_bench/multimodel/<id>/` with:
  prompt.md    — the prompt handed to the model (task contract)
  gold.ft      — gold / self-eval one-shot FT solution
  expected.txt — exact expected stdout (the oracle)

Grading is exact normalized stdout match against expected.txt
(CRLF->LF, strip one trailing newline). See README.md for the
multi-vendor protocol.
"""
from __future__ import annotations

TASKS = [
    {
        "id": "t01_wordstats",
        "title": "word frequency, longest/shortest, avg length",
        "features": ["maps", "Sp/Z", "Srt(K)", "float div", "string concat"],
    },
    {
        "id": "t02_inventory",
        "title": "stock restock report (CSV qty rows)",
        "features": ["Sp/Iv", "Guard(Iv,..)", "maps", "Srt(K)", "min/max walk"],
    },
    {
        "id": "t03_caesar",
        "title": "Caesar encode/decode + brute-force shift",
        "features": ["Od/Ch", "%", "T-tail", "return", "char loop"],
    },
    {
        "id": "t04_matrix",
        "title": "2D row/col sums, diagonals, transpose",
        "features": ["nested lists", "index", "nested V", "J", "P"],
    },
    {
        "id": "t05_runlen",
        "title": "run-length encode/decode + multi-digit counts",
        "features": ["char loop", "string build", "digit accumulate", "while"],
    },
    {
        "id": "t06_stats",
        "title": "mean/median/mode/variance/std + Round half-away",
        "features": ["float list", "Srt", "Sqrt", "Round/Floor/Ceil", "P"],
    },
    {
        "id": "t07_logfile",
        "title": "file round-trip log parse + per-level counts",
        "features": ["Write/Read/Lines", "Sp/Sl/J", "maps", "ordered output"],
    },
    {
        "id": "t08_brackets",
        "title": "bracket matcher with a stack",
        "features": ["list-as-stack (P/Sl)", "map lookup", "early return"],
    },
    {
        "id": "t09_gradebook",
        "title": "student averages, T-tail letter grades, honor roll",
        "features": ["list-of-lists", "true div", "T-tail chain", "Srt", "max walk"],
    },
    {
        "id": "t10_json_roundtrip",
        "title": "JsonS/JsonP + file round-trip field verification",
        "features": ["JsonS/JsonP", "Write/Read", "nested maps/lists", "type checks"],
    },
]
