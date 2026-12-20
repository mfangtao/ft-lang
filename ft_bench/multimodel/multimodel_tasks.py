"""Multi-model generation eval kit — task index (30 medium tasks).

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
    {
        "id": "t11_csv_sales",
        "title": "CSV sales aggregation by region (revenue/top/avg)",
        "features": ["Sp/Iv/Fv", "maps accumulate", "float money", "Srt(K)", "true div"],
    },
    {
        "id": "t12_todo",
        "title": "todo list status report + nested-index toggle",
        "features": ["list-of-maps", "bool strictness", "x[i][j]=", "ordered output"],
    },
    {
        "id": "t13_roman",
        "title": "Roman numeral encode/decode (subtractive form)",
        "features": ["while", "greedy table walk", "s[i] char read", "right-to-left scan"],
    },
    {
        "id": "t14_wordwrap",
        "title": "greedy word wrap at width 8",
        "features": ["nested T/else", "string build", "Z", "first-max walk"],
    },
    {
        "id": "t15_ledger",
        "title": "running balance + min/max tracking with first-occurrence",
        "features": ["Fv parse", "float balance", "i==1 init branch", "multi-stmt blocks"],
    },
    {
        "id": "t16_rpn",
        "title": "RPN evaluator stack + Guard error path",
        "features": ["list-as-stack", "Sl pop", "Guard", "ternary chain", "Iv"],
    },
    {
        "id": "t17_grid_reach",
        "title": "BFS flood fill over a char grid",
        "features": ["nested lists", "grid[r][c]", "queue via Sl", "H/S visit map", "&& bounds"],
    },
    {
        "id": "t18_template",
        "title": "{{key}} template render + missing-key policy",
        "features": ["Rep", "Cn", "Sp multi-char delim", "Srt(K)", "string scan"],
    },
    {
        "id": "t19_cal",
        "title": "leap years, day-of-week, date arithmetic",
        "features": ["floor div algorithm", "return [..]", "p2 zero-pad", "T-tail bool print"],
    },
    {
        "id": "t20_records",
        "title": "record validation report with multi-error rows",
        "features": ["Cn validation", "J join", "error accumulation", "true div rate"],
    },
    {
        "id": "t21_vigenere",
        "title": "Vigenère cipher encode/decode with key cycling",
        "features": ["Od/Ch", "% wrap", "key index advance on letters only", "case preservation"],
    },
    {
        "id": "t22_ini_parse",
        "title": "INI config parser with section tracking (state machine)",
        "features": ["Sp split", "section state", "key=value parse", "ordered accumulation"],
    },
    {
        "id": "t23_morse",
        "title": "Morse code encode/decode with two maps",
        "features": ["two maps (forward/reverse)", "G default", "Sp/J join", "word separator"],
    },
    {
        "id": "t24_csv_quoted",
        "title": "CSV parser with quoted fields and escaped quotes",
        "features": ["state machine (in_quotes)", "escaped quotes", "comma-in-quote", "while scan"],
    },
    {
        "id": "t25_tokenize",
        "title": "arithmetic expression tokenizer (state machine)",
        "features": ["digit accumulation", "flush on delimiter", "type classify", "while scan"],
    },
    {
        "id": "t26_shopping",
        "title": "merge a shopping list and price it (manifest)",
        "features": ["Sp/Iv", "map accumulate", "first-seen order list", "min/max tie-break", "int line totals"],
    },
    {
        "id": "t27_json_sales",
        "title": "aggregate a JSON sales array (by cat and sku)",
        "features": ["JsonP", "nested map reads", "two-level accumulate", "Srt(K)", "max with alpha tie-break"],
    },
    {
        "id": "t28_ini_merge",
        "title": "merge two INI configs (later file wins)",
        "features": ["section state machine", "map overlay", "H/G presence", "Srt(K)", "override count"],
    },
    {
        "id": "t29_glob",
        "title": "wildcard matcher (* and ?) with star backtracking",
        "features": ["two-pointer scan", "string index chars", "early return", "while + nested T", "greedy backtrack"],
    },
    {
        "id": "t30_rank_stats",
        "title": "competition ranking (1224) + median/mean/bands",
        "features": ["Srt copy", "distinct-desc walk", "parallel lists", "Fv true div", "band counting"],
    },
]
