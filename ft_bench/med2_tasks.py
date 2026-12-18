"""Medium generation benchmark v2 task set (30-60 line scale, post short-circuit fix).

Each task: id, prompt, checks (whitespace-insensitive substring match against stdout).
Solutions live in ft_bench/med2/<id>.{ft,py}.
"""
from __future__ import annotations

TASKS = [
    {
        "id": "m9_caesar",
        "prompt": (
            "Caesar cipher. Implement shift-char (letters only, case preserved) and "
            "encode(s,sh). Print encode of 'attack at dawn' with shift 3, decode of that "
            "ciphertext with shift 23 (must round-trip), and brute-force the encode-shift "
            "k in 0..25 of 'khoor' that yields 'hello'. Print encode:..., decode:..., "
            "roundtrip:ok, found:N."
        ),
        "checks": [
            "encode:dwwdfn dw gdzq",
            "decode:attack at dawn",
            "roundtrip:ok",
            "found:23",
        ],
    },
    {
        "id": "m10_rot",
        "prompt": (
            "Rotate an NxN matrix. Build rot90 (clockwise) from index math, apply it "
            "1/2/3 times to [[1,2,3],[4,5,6],[7,8,9]], print each result as rows joined "
            "by ',' and rows joined by ' ' under labels 90:, 180:, 270:."
        ),
        "checks": [
            "90:7,4,1 8,5,2 9,6,3",
            "180:9,8,7 6,5,4 3,2,1",
            "270:3,6,9 2,5,8 1,4,7",
        ],
    },
    {
        "id": "m11_merge",
        "prompt": (
            "Merge overlapping intervals. Insertion-sort [[1,3],[2,6],[8,10],[15,18],"
            "[18,20]] by start, merge when next.start <= cur.end (extend end). Print "
            "each merged interval as 'a-b' on its own line, then n:N."
        ),
        "checks": [
            "1-6",
            "8-10",
            "15-20",
            "n:3",
        ],
    },
    {
        "id": "m12_topk",
        "prompt": (
            "Word frequency top-K. Count words of 'the cat sat on the mat the cat the "
            "dog' into a map, build (word,count) pairs, insertion-sort by count desc "
            "then word asc, print top 3 as 'i:word=count' (1-based) and nwords:N."
        ),
        "checks": [
            "1:the=4",
            "2:cat=2",
            "3:dog=1",
            "nwords:6",
        ],
    },
]
