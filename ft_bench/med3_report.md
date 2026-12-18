# Medium Generation Report v3 (Task H2, items 187/193/194 era)

Date: 2026-12-17. Language baseline: **return**, **T-tail**, **Fmt**, **Guard** (post-1.2.1). Sample: 8 NEW medium tasks at 30–70 line scale, one-shot FT then Python reference.

## Protocol (honest)

Every `.ft` and `.py` in `ft_bench/med3/` was written **complete before any execution of the solutions**. The first run of `python ft_bench/run_med3.py` is the measurement; failures count against first-pass. Frozen in `ft_bench/med3_results_firstpass.json`. After freezing, the one bad check string was corrected to ground truth and the suite re-run to green (`med3_results.json`).

Authoring did use small language probes (`Guard` forms, `Sl`/`J`/`Fmt`, bool printing, floor div) **before** writing solutions — those are toolchain research, not task solutions. No solution file was edited between write-complete and the first `run_med3.py` invocation.

## Part 1 — First-pass rates

| Lang | First-pass (vs checks) | Total | Rate | True solution first-pass |
|---|---:|---:|---:|---:|
| FT | 7 | 8 | **87.5%** | **8/8 (100%)** |
| Python | 7 | 8 | **87.5%** | **8/8 (100%)** |

| Task | Lines FT/Py | FT 1st | Py 1st | Cause (if failed) |
|---|---:|---:|---:|---|
| m13_sieve | 35/29 | PASS | PASS | |
| m14_pascal | 37/32 | PASS | PASS | |
| m15_rle | 52/52 | PASS | PASS | |
| m16_brackets | 36/43 | PASS | PASS | |
| m17_matmul | 35/35 | PASS | PASS | |
| m18_lcs | 41/32 | FAIL | FAIL | **Check bug** (not a solution bug): hand-computed `dp:` string used a middle DP row (`0,1,1,2,3,3,4`) instead of the bottom row (`0,1,2,2,3,4,4`). Both programs printed `lcs:4` and the correct last row. |
| m19_roman | 57/71 | PASS | PASS | |
| m20_edits | 54/46 | PASS | PASS | |

**Decomposition.** Against the checks as first written: FT 7/8, Python 7/8. Against solution correctness (the thing first-pass is supposed to measure): FT **8/8**, Python **8/8**. Same class as med2 m9 (solution-correct / check-bug). Check strings are part of the harness and a wrong check is a harness failure rate, not a generation failure rate — we report both numbers and do not launder the 7/8 away.

**Final state:** 8/8 FT green, 8/8 Python green, `python -m ft check` clean on all 8, FT stdout **byte-identical** to Python stdout on all 8.

## Part 2 — Tokens FT vs Python (o200k via gpt-tokenizer)

`node ft_bench/count_med3.mjs` over `ft_bench/med3_payload.json` (ok-flags from the frozen first pass).

| Lang | o200k tokens | chars | lines | total_cost* |
|---|---:|---:|---:|---:|
| **FT** | **2229** | **4706** | 347 | 2291 |
| Python | 2343 | 6831 | 340 | 2404 |

\* `total_cost = tokens × 1.25` on first-pass failures (same repair model as med/med2 reports).

- Raw tokens: FT **0.95×** Python (FT wins).
- Chars: FT **0.69×** Python (FT wins big — sigla keywords pay off).
- Per-task o200k (FT/Py): m13 172/184, m14 193/178, m15 298/320, m16 265/255, m17 218/252, m18 246/243, m19 496/557, m20 341/354. FT wins 5/8; loses on pascal (row scaffolding) and brackets (explicit close-bracket branches).

## Part 3 — Language features exercised

- **`return`** — early exit in `match` (brackets), `val` (roman), `rle` empty-string. Works inside `~`/`V`/`T`.
- **T-tail** — `Z(st)==0` as last stmt of `match` returns the bool; `out+cur+Sv(cnt)` as last expr of `rle`.
- **`Fmt`** — `Fmt("{}={}", s, r)` in m16. Bool prints as `true`/`false` (Python refs must lower-case — a real cross-language trap).
- **`Guard`** — `Guard(1/0,0-1)` in m15; `Guard(1/0,0)` as `val` fallback in m19; `Guard(1/0,"?")` in `from_int`.
- **`&&` short-circuit** — `i+1<Z(s)&&val(s[i+1])>cur` in m19 (safe lookahead).
- **Nested list r/w** — `dp[i][j]=…` in m18/m20; `C[i][t]` in m17.
- **`Sl` pop** — `st=Sl(st,0,Z(st)-1)` as stack pop in m16 (still no `Pop` builtin).

## Part 4 — Comparison with med / med2 first-pass

| Set | N | Toolchain | FT first-pass | Notes |
|---|---:|---|---:|---|
| med (original) | 8 | pre-short-circuit | 4/8 (50%) | 3× `&&`, 1× `1==true` |
| med2 | 4 | post-short-circuit | 3/4 (75%) | 1× T-statement-return |
| **med3** | **8** | **return + T-tail + Fmt + Guard** | **7/8 vs checks, 8/8 vs solutions** | 1× check bug (harness) |

Directionally: with `return` + T-tail + short-circuit, medium one-shot generation at 30–70 lines is **no longer failing on language gaps**. Remaining risk is authoring/harness (check strings, cross-language formatting) and scale (sample still N=8, one authoring model that has read the FT implementation).

## Part 5 — Remaining traps (updated)

1. **Bool printing is `true`/`false` in FT, `True`/`False` in Python** — cross-language reference must normalize (m16).
2. **Hand-computed check strings are a failure class** — DP tables / cipher outputs must be generated from the reference, not from a mental table (m18, and med2 m9).
3. **Leading `(` juxtaposition** — still present; avoided this set by not starting statements with `(`.
4. **No `Pop`/`Remove`** — stack pop is `Sl(st,0,Z(st)-1)`; fine but verbose (m16).
5. **Sample size** — 20 medium tasks total (8+4+8), one authoring model.

## Reproduce

```bash
python ft_bench/run_med3.py      # 8/8 green (first-pass frozen in med3_results_firstpass.json)
node ft_bench/count_med3.mjs     # o200k totals; med3_tokens.json
python -m ft check ft_bench/med3/m13_sieve.ft
```

Artifacts: `ft_bench/med3_tasks.py`, `ft_bench/med3/*.{ft,py}` (16 files), `ft_bench/run_med3.py`, `ft_bench/count_med3.mjs`, `ft_bench/med3_results.json`, `ft_bench/med3_results_firstpass.json`, `ft_bench/med3_tokens.json`, `ft_bench/med3_payload.json`.
