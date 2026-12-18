# Medium Generation Report (T5.3)

## Scope

8 medium tasks at ~30–80 line scale (CSV aggregate, markdown word count, expression evaluator, RPN calculator, JSON-ish flat map parse, LRU cache, binary search + lower_bound, template renderer). One-shot FT (`.ft`) + Python reference per task in `ft_bench/med/`. Verified with `python -m ft run` and `ft_bench/run_med.py`.

## First-pass rate (honest)

Protocol: every FT file was written **complete** before the first `python -m ft run`. Failures on that run count against first-pass. Fixes after that run do not restore first-pass credit.

| Lang | First-pass | Total | Rate |
|---|---:|---:|---:|
| FT | 4 | 8 | **50%** |
| Python | 8 | 8 | 100% |

| Task | FT 1st | Failure cause (if any) |
|---|---|---|
| m1_csv_agg | PASS | |
| m2_md_wc | FAIL | `&&` no short-circuit → `line[0]` on empty line |
| m3_expr_eval | FAIL | `&&` no short-circuit → `s[i]` at EOF |
| m4_rpn | PASS | |
| m5_jsonish | FAIL | `1==true` in `fmt` printed `a=true` |
| m6_lru | PASS | |
| m7_bsearch | PASS | |
| m8_template | FAIL | `&&` no short-circuit → `tpl[i+1]` at EOF |

3/4 failures share one root cause: **`&&`/`||` are strict (non-short-circuit)**. The remaining failure is **bool/int equality** (`Y(v)` is the correct dispatch).

Final state after fixes: **8/8 FT green**, **8/8 Python green**, `python -m ft check` clean on all 8.

## Tokens FT vs Python (o200k_base via gpt-tokenizer)

Measured with `node ft_bench/count_med.mjs` over `ft_bench/med_payload.json`.

| Lang | o200k tokens | chars | total_cost* |
|---|---:|---:|---:|
| **FT** | **2736** | 6811 | 3166 |
| Python | 2793 | 9578 | 2793 |

\* `total_cost = tokens × 1.25` on first-pass failures (same repair model as `gen_report.md`). Raw tokens: FT **0.98×** Python. After repair model: FT **1.13×** Python.

Per task (o200k tokens; `*` = first-pass fail):

| Task | FT | Python | FT lines | Py lines |
|---|---:|---:|---:|---:|
| m1_csv_agg | 236 | 310 | 39 | 55 |
| m2_md_wc | 346* | 360 | 56 | 73 |
| m3_expr_eval | 515* | 402 | 88 | 63 |
| m4_rpn | 214 | 175 | 33 | 29 |
| m5_jsonish | 541* | 614 | 87 | 94 |
| m6_lru | 348 | 343 | 63 | 54 |
| m7_bsearch | 221 | 274 | 34 | 41 |
| m8_template | 315 | 315 | 50 | 40 |
| **Total** | **2736** | **2793** | 450 | 449 |

Notes:
- FT wins raw tokens overall (−2%) and chars (−29%).
- FT loses on m3/m4: recursive-descent / stack workarounds (no short-circuit, no `break`, no `pop`) inflate FT.
- `total_cost` flips the ranking because FT failed 4/8 first pass.

Time-to-correct human estimate: **skipped** (per task brief).

## Prompt pack

- `ft_docs/PROMPT.md` — canonical system prompt pack (grammar, builtins, pitfalls, 3 gold examples).
- `ft_bench/prompt_card.txt` — **64-line** self-contained instruction card (limit <150). Gold examples verified: `python -m ft run` prints `5 7`, `a=2 b=1 c=1`, `2`.

Key card contents: grammar cheat sheet, full builtin table, 13 pitfalls (floor div, no return/let, `T` vs `?`, non-short-circuit `&&`, dict iter pairs, `1==true`, quoted dict keys, no `break`, `C` 2-arg, `main` entry, top-level `F` only).

## Remaining blockers for production use

1. **No short-circuit `&&`/`||`** — every natural `i<n&&s[i]==c` is a landmine. Highest-impact language fix (would have saved 3/4 first-pass fails).
2. **No `break`/`continue`/early `return`** — forces flag variables and result-then-return shapes; inflates tokens and error rate.
3. **No list `pop`/`remove`/`sort`/`filter`** — LRU and sorting need local reimplementations (m6, m1, m5).
4. **Bool/int equality footgun** (`1==true`) — needs `Y(v)` discipline in the prompt card; a truthiness-only compare is safer as a default.
5. **Static checker false positives** on vars first assigned inside `T` branches (pre-init `r=0` silence). Not fatal but noisy.
6. **Sample size** N=8 medium, one authoring model that has read the FT implementation — not blind API generation. Short-set (gen_report) first-pass was 95%; medium drops to 50%, so scale is where FT generation risk concentrates.
7. **Token advantage is thin** at this scale (0.98×); chars win is real (0.71×) but o200k is nearly flat. Production case currently rests on compactness/structure, not token savings.

## Reproduce

```bash
python ft_bench/run_med.py      # 8/8 green; med_results.json
node ft_bench/count_med.mjs    # o200k totals; med_tokens.json
python -m ft check ft_bench/med/m3_expr_eval.ft
```

Artifacts: `ft_bench/med_tasks.py`, `ft_bench/med/*.{ft,py}` (16 files), `ft_bench/prompt_card.txt`, `ft_docs/PROMPT.md`, `ft_bench/med_results.json`, `ft_bench/med_results_firstpass.json`, `ft_bench/med_tokens.json`, `ft_bench/med_payload.json`, `ft_bench/run_med.py`, `ft_bench/count_med.mjs`.
