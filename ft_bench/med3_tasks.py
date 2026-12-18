"""Medium generation benchmark v3 task set (30–70 line scale).

Protocol: one-shot FT then Python reference, both complete before first run.
Features exercised: return, T-tail, Fmt, Guard (post 1.2.1 language).

Each task: id, prompt, checks (whitespace-insensitive substring match against stdout).
Solutions live in ft_bench/med3/<id>.{ft,py}.
"""
from __future__ import annotations

TASKS = [
    {
        "id": "m13_sieve",
        "prompt": (
            "Sieve of Eratosthenes. Build is[0..n] booleans for n=59, mark composites "
            "from p=2 while p*p<=n starting at p*p, then collect primes. Print "
            "primes:... as comma-joined list, count:N, sum:N. Use return if useful."
        ),
        "checks": [
            "primes:2,3,5,7,11,13,17,19,23,29,31,37,41,43,47,53,59",
            "count:17",
            "sum:440",
        ],
    },
    {
        "id": "m14_pascal",
        "prompt": (
            "Pascal triangle rows 0..7. Each row starts/ends with 1; interior "
            "row[r][c]=row[r-1][c-1]+row[r-1][c]. Print each row as space-separated "
            "numbers, then rows:8 and last:<row 7>. Use T-tail or return."
        ),
        "checks": [
            "1 1",
            "1 2 1",
            "1 7 21 35 35 21 7 1",
            "rows:8",
            "last:1 7 21 35 35 21 7 1",
        ],
    },
    {
        "id": "m15_rle",
        "prompt": (
            "Run-length encode/decode. Encode 'mississippi' as char+count pairs "
            "(e.g. m1i1s2...). Decode back. Print enc:..., dec:..., roundtrip:ok|bad, "
            "enclen:N. Use return for early empty-string exit and Guard on a bad decode."
        ),
        "checks": [
            "enc:m1i1s2i1s2i1p2i1",
            "dec:mississippi",
            "roundtrip:ok",
            "enclen:16",
        ],
    },
    {
        "id": "m16_brackets",
        "prompt": (
            "Bracket matcher for ()[]{}. Stack of opens; on close, top must match. "
            "Empty stack or mismatch or leftover opens => false. Test inputs: "
            "'()[]{}', '([)]', '(]', '{[()]}', '', ']', '((())'. Print each as "
            "input=true|false using Fmt, then ok:N (how many true). Use return early."
        ),
        "checks": [
            "()[]{}=true",
            "([)]=false",
            "(]=false",
            "{[()]}=true",
            "]=false",
            "((())=false",
            "ok:3",
        ],
    },
    {
        "id": "m17_matmul",
        "prompt": (
            "Matrix multiply 2x3 by 3x2. A=[[1,2,3],[4,5,6]], B=[[7,8],[9,10],[11,12]]. "
            "C[i][j]=sum_k A[i][k]*B[k][j]. Print each C row as comma-joined, then "
            "shape:2x2 and trace:N (C[0][0]+C[1][1])."
        ),
        "checks": [
            "58,64",
            "139,154",
            "shape:2x2",
            "trace:212",
        ],
    },
    {
        "id": "m18_lcs",
        "prompt": (
            "Longest common subsequence length via DP table. Strings "
            "'ABCBDAB' and 'BDCABA'. Print lcs:N, and the DP bottom-right row of "
            "lengths as dp:... (comma-joined, the last row of the (n+1)x(m+1) table)."
        ),
        "checks": [
            "lcs:4",
            "dp:0,1,2,2,3,4,4",
        ],
    },
    {
        "id": "m19_roman",
        "prompt": (
            "Roman numerals. to_int('MCMXCIV')==1994, to_int('LVIII')==58, "
            "to_int('IX')==9. from_int(1994)=='MCMXCIV', from_int(58)=='LVIII', "
            "from_int(3)=='III'. Print t1:N t2:N t3:N and f1:.. f2:.. f3:.. plus "
            "check:ok when all match. Use Guard if you probe invalid input."
        ),
        "checks": [
            "t1:1994",
            "t2:58",
            "t3:9",
            "f1:MCMXCIV",
            "f2:LVIII",
            "f3:III",
            "check:ok",
        ],
    },
    {
        "id": "m20_edits",
        "prompt": (
            "Levenshtein edit distance via DP (insert/delete/substitute). Compute "
            "dist('kitten','sitting')==3, dist('flaw','lawn')==2, dist('','abc')==3. "
            "Print d1:N d2:N d3:N and total:N (sum of the three). Return the DP value."
        ),
        "checks": [
            "d1:3",
            "d2:2",
            "d3:3",
            "total:8",
        ],
    },
]
