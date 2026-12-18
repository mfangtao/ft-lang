# Medium Generation Report v2 (Task E4, items 109–112/114)

Date: 2026-12-17. Post **`&&`/`||` short-circuit fix** (`ft/compiler.py`, `ft/codegen_c.py` now short-circuit; verified live: `false&&O("x")` does not evaluate the right side, `Z(s)>5&&s[5]=="x"` guards the index).

## Part 1 — Re-run of the original 8 medium tasks

`python ft_bench/run_med.py` → **FT 8/8, Python 8/8** (`ft_bench/med_results.json`).

**Retrospective (honest).** The `ft_bench/med/*.ft` files on disk are **post-fix final solutions**, not first-pass artifacts. They must NOT be read as a fresh generation result. The true first-pass measurement of the original set is the one preserved in `ft_bench/med_results_firstpass.json` / `med_report.md`:

| | First-pass (original 8) | After repair |
|---|---:|---:|
| FT | **4/8 (50%)** | 8/8 |
| Python | 8/8 (100%) | 8/8 |

3 of the 4 FT first-pass failures were the strict `&&` landmine (`i<n&&s[i]==c` evaluated both sides); 1 was the `1==true` type-strict equality trap. The short-circuit fix removes the root cause of the largest failure class, but the 50% number stands as the historical first-pass record and as the risk estimate **for a pre-fix toolchain**.

**Risk-class estimate (for FT generation at medium scale).** Sample: N=8 (original) + N=4 (new one-shot below) = 12 medium tasks, one authoring model that has read the FT implementation — not blind API generation. Observed FT first-pass 7/12 = 58% overall; **post-fix 3/4 = 75%** on the new set. Failure modes cluster into *statement-vs-expression confusion* (T-branch value, `&&` strictness, return semantics) rather than random syntax noise. Class risk: **HIGH for 30–80 line one-shot generation without a pitfall card; MEDIUM with card + fixed toolchain** (new-set 75% vs original 50%). Scale is where FT risk concentrates: short-set (gen_report) first-pass was 95%.

## Part 2 — 4 NEW medium tasks, one-shot protocol (preferred path)

Protocol: each `.ft` and `.py` was written **complete before any execution**. The first run of `python ft_bench/run_med2.py` is the measurement; failures count against first-pass. Results frozen in `ft_bench/med2_results_firstpass.json`.

| Task | Lines (FT/Py) | FT 1st | Py 1st | Cause (if failed) |
|---|---:|---:|---:|---|
| m9_caesar | 35/31 | **FAIL** | FAIL\* | FT: `F f(){T c{a}:{b}}` returns **null** (T is a statement, branch value is not the function return) → `encode:nullnullnull…`. \*Py solution was correct against the prompt; the hand-written check strings were wrong (see below). |
| m10_rot | 37/28 | PASS | PASS | |
| m11_merge | 44/41 | PASS | PASS | |
| m12_topk | 40/36 | PASS | PASS | |

**First-pass totals (as measured against checks):** FT **3/4 (75%)**, Python **3/4 (75%)**.
**Decomposed honestly:** m9's Python was a solution-correct / check-bug case (my hand-computed ciphertext `dwwdfn gd zrqz` and `found:3` were wrong; ground truth is `dwwdfn dw gdzq` and `found:23` for the encode-shift of `khoor`→`hello`). m9's FT had a **real** solution bug. True solution first-pass: **FT 3/4 (75%), Python 4/4 (100%)**. Checks in `ft_bench/med2_tasks.py` were corrected to ground truth after the frozen first run; the FT fix was repair round 1 (T-return → local var), then repair round 2 (leading-`(` statement after `n=Od(c)` parsed as a call — juxtaposition trap; moved to `T`-assignment style).

**Final state:** 4/4 FT green, 4/4 Python green, `python -m ft check` clean on all 4, FT stdout **byte-identical** to Python stdout on all 4.

New failure classes discovered (both in m9):
1. **T-statement is not an expression** — `F f(){T c{a}:{b}}` returns `null`; the branch value is discarded. Use trailing expression / local var, or ternary `c?a:b` for values.
2. **Leading `(` on the next statement glues to the previous call** — `n=Od(c)` followed by `(n>=…)?…` parses as `Od(c)(…)` → `undefined name 'n'`. Start statements with a name, or use `T`/assignment form.

## Part 3 — Tokens FT vs Python (new set, o200k via gpt-tokenizer)

`node ft_bench/count_med2.mjs` over `ft_bench/med2_payload.json` (sources as of the post-fix state; ok-flags from the frozen first pass):

| Lang | o200k tokens | chars | lines | total_cost\* |
|---|---:|---:|---:|---:|
| FT | 1005 | 2196 | 156 | 1067 |
| Python | 941 | 2671 | 136 | 996 |

\* `total_cost = tokens × 1.25` on first-pass failures (same repair model as `med_report.md`).

- Raw tokens: FT **1.07×** Python (FT loses slightly — `F`/`T`/`~`/`V` keyword-light but explicit loop scaffolding and `Sv(...)` conversions cost).
- Chars: FT **0.82×** Python (compactness win holds).
- Per-task o200k (FT/Py): m9 247/220, m10 225/188, m11 273/274, m12 260/259. FT only beats Python on the interval-merge task.

## Part 4 — What changed since med_report.md

1. `&&`/`||` **short-circuit now works** (fix landed in `ft/compiler.py` + `ft/codegen_c.py`; parity in C backend). The highest-impact blocker from med_report.md is closed.
2. `break`/`continue` **do work inside `~`/`V` loops** (used successfully in m11/m12 insertion sorts). med_report.md blocker #2 is partially stale — what is still missing is **early `return`** (and `pop`/`remove`).
3. New traps found at the same scale: T-statement return (m9), leading-paren juxtaposition (m9). Both are now in `ft_docs/PITFALLS.md`.
4. `O(["a","b"])` prints `[a,b]` — strings in lists render **unquoted** (debugging hazard).
5. `Srt/SrtK` exist and work on homogeneous number/string lists; pair-keyed sorts still need hand-rolled insertion sort (m12).

## Part 5 — Remaining blockers (updated)

1. **No early `return`** — T-statement-value and last-expr rules conspire: returning from inside control flow needs restructuring or a `Guard`.
2. **Statement juxtaposition ambiguity** — a statement starting with `(` after one ending in `)` can glue into a call. Fragile for generated code.
3. **`1==true` is `false`** — still requires `Y(v)` discipline in any generation card.
4. **List mutation helpers** (`pop`/`remove`/in-place sort) still hand-rolled; inflates FT tokens on container-heavy tasks (m1/m5/m6 original set).
5. **Sample size** still small (12 medium tasks total, one authoring model). Directionally: post-fix one-shot 75% vs pre-fix 50%, consistent with the short-circuit fix being the dominant cause.

## Reproduce

```bash
python ft_bench/run_med.py       # original 8: 8/8 green
python ft_bench/run_med2.py      # new 4: 4/4 green (first-pass frozen in med2_results_firstpass.json)
node ft_bench/count_med2.mjs     # o200k totals; med2_tokens.json
python -m ft check ft_bench/med2/m9_caesar.ft
```

Artifacts: `ft_bench/med2_tasks.py`, `ft_bench/med2/*.{ft,py}` (8 files), `ft_bench/run_med2.py`, `ft_bench/count_med2.mjs`, `ft_bench/med2_results.json`, `ft_bench/med2_results_firstpass.json`, `ft_bench/med2_tokens.json`, `ft_bench/med2_payload.json`.
