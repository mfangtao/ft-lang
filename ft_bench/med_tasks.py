"""Medium generation benchmark task set (30-80 line scale).

Each task: id, prompt, checks (whitespace-insensitive substring match against stdout).
Solutions live in ft_bench/med/<id>.{ft,py}.
"""
from __future__ import annotations

TASKS = [
    {
        "id": "m1_csv_agg",
        "prompt": (
            "CSV aggregate. Given rows name,score:\n"
            "alice,10 / bob,5 / alice,3 / carol,7 / bob,2 / alice,0 / dave,4\n"
            "Sum scores by name. Print name:total for each name in sorted (A-Z) order, "
            "then total:grand. Use selection sort or equivalent; no sort builtin required."
        ),
        "checks": [
            "alice:13",
            "bob:7",
            "carol:7",
            "dave:4",
            "total:31",
        ],
    },
    {
        "id": "m2_md_wc",
        "prompt": (
            "Markdown word count. Given a short markdown document with # headings, "
            "*bold*, - list items, and `code` spans. Strip marker chars # * - `, "
            "count alphanumeric words, count heading lines (start with #), "
            "count code spans (pairs of backticks). Print words:N, headings:N, codes:N."
        ),
        "checks": [
            "words:18",
            "headings:2",
            "codes:4",
        ],
    },
    {
        "id": "m3_expr_eval",
        "prompt": (
            "Integer expression evaluator (recursive descent). Support digits, + - * /, "
            "parentheses, spaces. Unary minus on a factor. Int division is floor div. "
            "Evaluate 2+3*(4-1)-6/2 and print the result."
        ),
        "checks": ["8"],
    },
    {
        "id": "m4_rpn",
        "prompt": (
            "Stack-based RPN calculator. Tokens space-separated: integers and + - * /. "
            "Pop b then a, push a op b (floor div). Evaluate '3 4 + 2 * 7 -'. "
            "Print the top of stack and depth:N after."
        ),
        "checks": ["7", "depth:1"],
    },
    {
        "id": "m5_jsonish",
        "prompt": (
            "JSON-ish flat map parser. Input like {\"a\":1,\"b\":\"x\",\"c\":true,\"d\":null,\"e\":-3}. "
            "Values: int (optional -), \"string\", true, false, null. No nesting. "
            "Print k=v for keys in sorted order (v uses true/false/null), then nkeys:N."
        ),
        "checks": [
            "a=1",
            "b=x",
            "c=true",
            "d=null",
            "e=-3",
            "nkeys:5",
        ],
    },
    {
        "id": "m6_lru",
        "prompt": (
            "LRU cache capacity 2. Apply ops: put a 1, put b 2, get a, put c 3, get b, "
            "get c, put a 9, get a, get c. put always sets; get touches recency. "
            "Evict LRU when over capacity. Print each op result line, then keys:c,a style "
            "final order MRU first."
        ),
        "checks": [
            "put a",
            "put b",
            "get a=1",
            "put c",
            "get b=miss",
            "get c=3",
            "get a=9",
            "keys:c,a",
        ],
    },
    {
        "id": "m7_bsearch",
        "prompt": (
            "Binary search + lower_bound on sorted [1,3,5,7,9,11,15,19]. "
            "For targets 7,1,19,6,20,15 print t=T idx=I lb=L where idx is 0-based match "
            "or -1, lb is first index with xs[i]>=t (or len)."
        ),
        "checks": [
            "t=7 idx=3 lb=3",
            "t=1 idx=0 lb=0",
            "t=19 idx=7 lb=7",
            "t=6 idx=-1 lb=3",
            "t=20 idx=-1 lb=8",
            "t=15 idx=6 lb=6",
        ],
    },
    {
        "id": "m8_template",
        "prompt": (
            "Text template renderer. Replace {{key}} in a template from a flat map; "
            "unknown keys keep the original {{key}} text. Template: "
            "Hello {{name}}! You are {{age}}. Unknown={{nope}}. End {{name}}. "
            "Data: name=Ada age=36. Print rendered string and len=N."
        ),
        "checks": [
            "Hello Ada! You are 36. Unknown={{nope}}. End Ada.",
            "len=49",
        ],
    },
]
