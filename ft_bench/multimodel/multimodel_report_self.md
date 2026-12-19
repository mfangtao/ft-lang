# Multi-model Kit — Self-Eval Report (MiMo)

Date: 2026-12-19. Language baseline: **FT 1.4** (`main` @ 2026-12-19).
Sample: **10 medium tasks** in `ft_bench/multimodel/`, ~30–40 lines of FT each.
Agent: **MiMo (this session's build agent)**.

> **This is a self-eval, not a multi-vendor comparison.** The same agent that
> designed the prompts and wrote `expected.txt` also generated the solutions.
> Treat 10/10 as an **upper bound / toolchain-consistency check**. The number
> that belongs in a vendor table is the one from `README.md` step 3, produced
> by a model that only saw `prompt.md`. This report exists so the kit ships
> with at least one honest, in-repo baseline and so the protocol is exercised
> end to end.

## Protocol (honest)

1. All 10 `prompt.md` + `expected.txt` were written **first**, from hand
   computed contracts. No FT was run to derive the oracle.
2. All 10 `gold.ft` were then written **complete, with zero executions in
   between** (no run, no `ft check`, no probe of the task's own solution).
   This is the one-shot self-eval draft.
3. **Freeze**: `python ft_bench/multimodel/run_multimodel.py --freeze
   ft_bench/multimodel/gold_firstpass` — the drafts were copied to
   `gold_firstpass/<id>.ft` and graded in the same invocation. That run is
   the measurement.
4. `multimodel_results_firstpass.json` is the frozen record. Nothing was
   repaired, so `gold.ft` and `gold_firstpass/*.ft` are byte-identical and
   `multimodel_results.json` equals the first-pass record.

**Toolchain research before authoring (not task solutions):** builtins were
probed for exact call shapes and print forms — `Flt`/`Mp`/`SrtK` take the
sequence **first** (`Flt(xs,f)`), `Fd` is **index-of** (not predicate-find),
`Match` is **glob** not regex, `Pad` is 2-arg left-pad, `Round` is
half-away-from-zero (`Round(0.5)=1`, `Round(-2.5)=-3`), integral floats print
without `.0` (`Sv(4.0)`→`4`), list-as-stack is `P`/`Sl` (no `pop` builtin),
and a bare `{` statement after `}` parses as a **map literal**, not an else
block (else must be `}:{…}`). Source: `_probe_mm1.ft`, `_probe_mm2.ft`,
`ft/builtins.py`. This is the same toolchain-research allowance the
`med8_report.md` protocol records.

## Part 1 — First-pass rates

| Lang | First-pass (exact stdout) | Total | Rate | vs checks | true solution |
|---|---:|---:|---:|---:|---:|
| FT (gold, self-eval) | **10** | **10** | **100%** | 10/10 | 10/10 |

**Decomposition. 0 check bugs, 0 solution bugs.** Every `expected.txt` matched
byte-for-byte on the first run — there is nothing to wash. The rate is
genuinely green on the exact-match oracle, not a substring approximation
(the grader is exact normalized stdout, stricter than the substring checks
used in `ft_bench/med*_`).

| Task | Lines | o200k | 1st | Features exercised |
|---|---:|---:|:---:|---|
| t01_wordstats | 33 | 249 | PASS | freq map `S(d,w,G(d,w,0)+1)`, `Srt(K())`, A–Z tie-break walks, true div `tl/Fv(n)` |
| t02_inventory | 39 | 317 | PASS | `Sp`/`Iv`/`Guard(Iv,0)`, restock threshold, `Srt` low list, min/max walk with A–Z tie-break |
| t03_caesar | 31 | 233 | PASS | `Od`/`Ch` letter shift via int ranges (not string `>=`), `%26`, `Rg(26)` brute force, non-letter passthrough |
| t04_matrix | 41 | 267 | PASS | nested list index, row/col/diag/anti sums, transpose build with `P`, `J(row,",")` |
| t05_runlen | 43 | 397 | PASS | RLE encode/decode, multi-digit count accumulation, `break` out of digit scan, loop-built 12-char string |
| t06_stats | 43 | 341 | PASS | float list, `Srt` median of middle pair, mode scan, population variance, `Sqrt`, `Round` half-away incl. negative |
| t07_logfile | 29 | 229 | PASS | `Write`/`Read`/`Lines` round-trip, `Sl(p,1)`+`J` message rebuild, per-level map counts, ordered warn/error dumps |
| t08_brackets | 29 | 209 | PASS | list-as-stack `P`/`Sl`, closer→opener map + `H`, early `return false`, empty-string case |
| t09_gradebook | 42 | 393 | PASS | list-of-lists, `(a+b)/2.0` true div, T-tail-style letter chain via early return, honor-roll `Srt`, count map, top walk |
| t10_json_roundtrip | 33 | 343 | PASS | `JsonS`/`Write`/`Read`/`JsonP` on map **and** list-of-maps, type-strict `==` checks, bool print via branch, float total |
| **TOTAL** | **363** | **2978** | **10/10** | |

(o200k via `node ft_bench/multimodel/count_multimodel.mjs`, `gpt-tokenizer`,
o200k_base. Line counts from `multimodel_results_firstpass.json`.)

## Part 2 — Tokens

| Lang | o200k | chars | lines | avg o200k/task | total_cost* |
|---|---:|---:|---:|---:|---:|
| **FT (gold)** | **2978** | 6798 | 363 | 298 | 2978 |

\* `total_cost = tokens × 1.25` applied only to first-pass failures
(same repair model as `ft_bench/med*_report.md`). Zero failures ⇒ cost = tokens.

For a vendor comparison, also record the vendor API's own in/out token
counts — those are what the bill reflects. `count_multimodel.mjs` only
measures the **solution source**.

## Part 3 — Failure classes observed

None on this run. The kit still defines the four-way classification
(`syntax` / `contract` / `pitfall` / `scope`) in `README.md` §5 so vendor
failures stay comparable. The expected failure modes for a blind model are
exactly the ones these tasks were built to expose:

- **`/` floor division** — t01 `avg_len`, t06 `mean`, t09 `(a+b)/2` all
  silently become ints without `Fv` / `/2.0`.
- **`Round` half-away** — t06 `round_neg` (`-2.5`→`-3`, not `-2`).
- **type-strict `==`** — t10 `active==true` (never `1==true`).
- **float print form** — `Sv(4.0)` is `4`, `Sv(88.5)` is `88.5`; asserting on
  `".0"` breaks t06/t09.
- **map read throws** — t01/t02 accumulation needs `G(d,k,def)`, not `d[k]`.
- **no `pop` builtin** — t08 must rebuild the stack with `Sl(st,0,n-1)`.
- **bare `{` is a map literal** — t08's closer branch must be `}:{…}`, not a
  following `{…}`.
- **`Guard` is a special form** — t02's `Guard(Iv(p[1]),0)` must keep the
  parse **inline** (pitfall #52).

## Part 4 — Honesty caveats (do not quote 100% as a vendor score)

1. **Not blind.** Prompt design, oracle design, and solution authoring are all
   this agent. A 10/10 here mostly says the FT toolchain is internally
   consistent and that the tasks are solvable one-shot by an agent that has
   just read `ft_docs/PITFALLS.md`.
2. **Research preceded drafting.** Builtins and print forms were probed
   beforehand. That is allowed by the med8 protocol, but a blind vendor does
   not get those probes, so its rate will be lower for the same reason.
3. **N=10.** Raw counts are reported above; do not over-read the percentage.
4. **The oracle is hand-computed.** A wrong `expected.txt` would show up as a
   first-pass failure and would have to be reported as a check bug (see
   README honesty §2). There were none here, but the risk is real and the
   protocol is written so it cannot be silently absorbed.
5. **What this *does* establish:**
   - the 10 tasks are **solvable one-shot** and their oracles are **reachable**;
   - the grader (`run_multimodel.py`) works end to end including the freeze step;
   - FT 1.4 can express all of this surface in ~298 o200k tokens per task;
   - there is a committed baseline for future vendors to beat or lose to.

## Reproduce

```
python ft_bench/multimodel/run_multimodel.py                      # expect 10/10
node ft_bench/multimodel/count_multimodel.mjs                   # expect 2978
python -m ft stats                                              # does not include this set yet
```

## Artefact map

| Artefact | Path |
|---|---|
| Task index | `ft_bench/multimodel/multimodel_tasks.py` |
| Protocol | `ft_bench/multimodel/README.md` |
| Grader | `ft_bench/multimodel/run_multimodel.py` |
| Token counter | `ft_bench/multimodel/count_multimodel.mjs` |
| Prompts + oracles | `ft_bench/multimodel/t*/prompt.md`, `…/expected.txt` |
| Gold (final) | `ft_bench/multimodel/t*/gold.ft` |
| Frozen one-shot | `ft_bench/multimodel/gold_firstpass/*.ft` |
| First-pass record | `ft_bench/multimodel/multimodel_results_firstpass.json` |
| Final record | `ft_bench/multimodel/multimodel_results.json` |
| Tokens | `ft_bench/multimodel/multimodel_tokens.json`, `multimodel_payload.json` |
