# Medium Generation Report v6 (return / T-tail / Guard)

Date: 2026-12-18. Language baseline: **return early-exit, T-tail as function tail,
Guard special form** (post-med5 surface). Sample: 3 medium tasks at ~40–55-line FT
scale, one-shot FT then Python reference.

## Protocol (honest)

Every `.ft` and `.py` in `ft_bench/med6/` was written **complete before any execution
of the solutions**. The first run of `python ft_bench/run_med6.py` is the measurement;
failures count against first-pass. Frozen in `ft_bench/med6_results_firstpass.json`
(summary: **ft 2/3, python 2/3**). After freezing, the suite was re-run green
(`med6_results.json`); FT stdout is **byte-identical** to Python stdout on all 3
(re-verified after freeze).

Authoring used small language probes (return-in-loop exits the whole function, T-tail
propagates from the innermost taken branch, `Guard` is a special form with eager
fallback) **before** writing solutions — toolchain research, not task solutions.
Expected outputs were computed from the task contract and a scratch calculation, not
by running the suite.

**Disclosure (check bug + post-freeze scale).**
1. **First-pass failure on `m27_opsafe` is a harness check bug, not a solution bug.**
   Checks as frozen expected `ok:6` / `err:2`; both FT and Python solutions correctly
   printed `ok:5` / `err:3` (jobs `[+,10,3] [-,10,3] [*,7,2] [/,7,2] [/,10,0]
   [%,-3,2] [%,7,0] [#,4,5]` → 5 non-null, 3 null). FT and Python outputs were already
   byte-identical at freeze. Checks were then corrected to the true `ok:5` / `err:3`.
2. After freeze the `m27_opsafe` solutions were **additively scaled** (extra demo
   lines `cmp:` / `abs:` / `parse:` / `mix:` that are not in the acceptance checks) to
   better exercise return/T-tail/Guard. FT source grew 742→1176 chars. This is scale
   only — the one-shot correctness result is unchanged. Frozen first-pass file records
   the genuine first execution (742/1521 chars).

## Part 1 — First-pass rates

| Lang | First-pass (vs checks) | Total | Rate | True solution first-pass |
|---|---:|---:|---:|---:|
| FT | 2 | 3 | **67%** | **3/3 (100%)** |
| Python | 2 | 3 | **67%** | **3/3 (100%)** |

| Task | Lines FT/Py | FT 1st | Py 1st | Features exercised |
|---|---:|---:|---:|---|
| m27_opsafe | 39/116 | FAIL (check) | FAIL (check) | return early-exit, T-tail kind/cmp/abs, Guard(a%b,null), nested T-tail |
| m28_rpn | 46/102 | PASS | PASS | stack + Guard(Iv), return on underflow/bad token/leftover, T-tail classify |
| m29_rowgate | 55/100 | PASS | PASS | row-status early-return, nested T-tail letter grade, Guard(Iv) parse |

**Decomposition.** Against checks as written: FT 2/3, Python 2/3. Against solution
correctness: FT 3/3, Python 3/3. **1 check bug (harness), 0 solution bugs.**
FT↔Python stdout is byte-identical on all 3 (verified after freeze).

**Final state:** 3/3 FT green, 3/3 Python green, FT stdout byte-identical to Python.

## Part 2 — Tokens FT vs Python (o200k via gpt-tokenizer)

`node ft_bench/count_med6.mjs` over `ft_bench/med6_payload.json` (ok-flags from the
frozen first pass — so `m27_opsafe` is charged the 1.25 repair multiplier even though
the failure was a check bug).

| Lang | o200k tokens | chars | lines | total_cost* |
|---|---:|---:|---:|---:|
| **FT** | **1493** | 3437 | 143 | 1622 |
| Python | 2094 | 6354 | 321 | 2287 |

\* `total_cost = tokens × 1.25` on first-pass failures (same repair model as med…med5).

- Raw tokens: FT **0.71×** Python (FT wins).
- Chars: FT **0.54×** Python (FT wins).
- Per-task o200k (FT/Py): m27 517/773, m28 463/626, m29 513/695. **FT wins 3/3.**
- If the m27 check bug is discounted (treat as first-pass pass), FT total_cost drops
  to **1493** and Python to **2094** — ratio unchanged.

## Part 3 — Language features exercised (return / T-tail / Guard)

- **`return` early-exit** — `T b==0{return null} a/b`; `return` inside `T`/loops exits
  the whole function (not just the branch). Value must share the `return` line.
- **T-tail as function tail** — `F kind(n){T n<0{"neg"}:{T n==0{"zero"}:{"pos"}}}`
  returns the taken branch's last expression. Nested `:{T …}` chains propagate from
  the innermost taken branch. Mid-body `T` discards; only the function-tail `T` returns.
- **`Guard` is a special form** — `Guard(a%b,null)` catches `mod0`; `Guard(Iv(s),null)`
  catches parse errors. Fallback is evaluated eagerly and outside the catch.
- **Null as error sentinel** — `null` from return/`Guard` is checked with `==null`;
  truthiness of `null` is falsy but `T r` on `0` is also falsy — use `==null` when 0 is
  a legal value (as `safe_div(0,n)` would be).
- **Type-strict kind** — `kind(r)` classifies by `n<0` / `n==0` so floats and ints both
  land in `neg`/`zero`/`pos`; `%` follows Python remainder sign (`(-3)%2==1`).

## Part 4 — Comparison with med / med2 / med3 / med4 / med5 first-pass

| Set | N | Toolchain | FT first-pass | Notes |
|---|---:|---|---:|---|
| med (original) | 8 | pre-short-circuit | 4/8 (50%) | 3× `&&`, 1× `1==true` |
| med2 | 4 | post-short-circuit | 3/4 (75%) | 1× T-statement-return |
| med3 | 8 | return + T-tail + Fmt + Guard | 7/8 vs checks, 8/8 vs solutions | 1× check bug (harness) |
| med4 | 3 | + file IO + JSON + time | 3/3 (100%) | 0 check bugs |
| med5 | 3 | + float box + typed keys + files | 3/3 (100%) | 0 check bugs; FT↔Py byte-identical |
| **med6** | **3** | **+ return / T-tail / Guard** | **2/3 vs checks, 3/3 vs solutions** | 1× check bug (harness); FT↔Py byte-identical |

Directionally clean on the post-242 surface. Caveat: N=3, one authoring model that
has read the FT implementation — not a population-level claim. med6 and med3 share
the same failure mode: harness checks that disagree with an already-correct paired
solution.

## Part 5 — Remaining traps (return / T-tail / Guard)

1. **`return` value must share its line** — `return` alone then `e` on the next line
   is bare `return` (→ `null`) plus a discarded expression (PITFALLS #41).
2. **No `return` inside a lambda** — `(x)=>e` is one expression; need early exit → `F`.
3. **T-tail only when the `T` IS the function tail** — `F f(){T c{1} 0}` returns `0`;
   the `T` branch values are discarded (PITFALLS #43).
4. **T-tail with no else returns `null` on false** — write `:{default}` when you need
   a non-null default (PITFALLS #44).
5. **`Guard` fallback is eager** — `Guard(1/0, 1/0)` throws from the fallback. Keep the
   fallback a safe value (PITFALLS #53).
6. **`T r` is truthiness, not `!=null`** — `0`/`""`/`[]` are falsy. When `0` is a legal
   result (e.g. `safe_div(0,n)`), test `r==null` explicitly.

## Reproduce

```bash
python ft_bench/run_med6.py      # 3/3 green (first-pass frozen in med6_results_firstpass.json)
node ft_bench/count_med6.mjs     # o200k totals; med6_tokens.json
python -m ft check ft_bench/med6/m27_opsafe.ft
```

Artifacts: `ft_bench/med6_tasks.py`, `ft_bench/med6/*.{ft,py}` (6 files),
`ft_bench/run_med6.py`, `ft_bench/count_med6.mjs`, `ft_bench/med6_results.json`,
`ft_bench/med6_results_firstpass.json`, `ft_bench/med6_tokens.json`,
`ft_bench/med6_payload.json`.
