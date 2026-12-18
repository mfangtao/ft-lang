# Medium Generation Report v5 (float boxing + type-strict maps + files)

Date: 2026-12-17. Language baseline: **post-242 JS float boxing** (`FT_fl`), type-strict
map keys, file IO/JSON (Read/Write/App/Exist, JsonP/JsonS). Sample: 3 NEW medium
tasks at ~40–50-line FT scale, one-shot FT then Python reference.

## Protocol (honest)

Every `.ft` and `.py` in `ft_bench/med5/` was written **complete before any execution of
the solutions**. The first run of `python ft_bench/run_med5.py` is the measurement;
failures count against first-pass. Frozen in `ft_bench/med5_results_firstpass.json`
(summary: **ft 3/3, python 3/3**). After freezing, the suite was re-run green
(`med5_results.json`); FT stdout is **byte-identical** to Python stdout on all 3.

Authoring used small language probes (`Y(2.0)`, `JsonS` float rendering, map key
`1` vs `"1"`, `Lines`/`App` newline behavior, `Round` half-away-from-zero) **before**
writing solutions — toolchain research, not task solutions. Expected outputs were
computed from those semantics and a scratch calculator (`_calc_med5.py`), not by
running the suite. No solution file was edited between write-complete and the first
`run_med5.py` invocation.

## Part 1 — First-pass rates

| Lang | First-pass (vs checks) | Total | Rate | True solution first-pass |
|---|---:|---:|---:|---:|
| FT | 3 | 3 | **100%** | **3/3 (100%)** |
| Python | 3 | 3 | **100%** | **3/3 (100%)** |

| Task | Lines FT/Py | FT 1st | Py 1st | Features exercised |
|---|---:|---:|---:|---|
| m24_sensorstats | 43/81 | PASS | PASS | Fv/Y float boxing, string-key maps, G/S/K/Srt, Round/Floor/Ceil, Write/Read/Lines, JsonS/JsonP snap |
| m25_cartmix | 43/78 | PASS | PASS | int-key vs string-key maps (`10`≠`"10"`), H/G misses, float*int totals, `/4.0` true div, file + JSON pay round-trip |
| m26_pricelog | 49/99 | PASS | PASS | per-ticker first/last/n/mean, float deltas, App trailer, typed key map `nm[1]`, JsonS sorted snap |

**Decomposition.** Against checks as written: FT 3/3, Python 3/3. Against solution
correctness: FT 3/3, Python 3/3. **No check bugs this set.** FT↔Python stdout is
byte-identical on all 3 (verified after freeze).

**Final state:** 3/3 FT green, 3/3 Python green, FT stdout byte-identical to Python.

## Part 2 — Tokens FT vs Python (o200k via gpt-tokenizer)

`node ft_bench/count_med5.mjs` over `ft_bench/med5_payload.json` (ok-flags from the
frozen first pass).

| Lang | o200k tokens | chars | lines | total_cost* |
|---|---:|---:|---:|---:|
| **FT** | **1321** | **3058** | 138 | 1321 |
| Python | 2238 | 6859 | 261 | 2238 |

\* `total_cost = tokens × 1.25` on first-pass failures (same repair model as med/med2/med3/med4).
No failures this set, so total_cost == raw tokens.

- Raw tokens: FT **0.59×** Python (FT wins).
- Chars: FT **0.45×** Python (FT wins big).
- Per-task o200k (FT/Py): m24 403/723, m25 450/696, m26 468/819. **FT wins 3/3.**

## Part 3 — Language features exercised (float box + type-strict maps + files)

- **Float boxing (`Y`)** — `Y(3.2)=="f"`, `Y(5)=="n"`; means/deltas stay float through
  `+ - * /`. Integral floats print short (`2.0`→`2`, `0.5`→`0.5`); `Sv` matches that.
  Python refs needed a local `f2s` to mirror this (`str(2.0)` is `"2.0"` in Python).
- **True division** — `sum/count` where `sum` is float is always true div; `price*qty`
  with float price stays float; `grand/4.0` is true div. Int `/` alone is floor div
  (not used for the means here).
- **Type-strict map keys** — `{1:"one"}` and `{"1":"str1"}` are **two** entries
  (`Z(ids)==2`); `G(ids,1)` ≠ `G(ids,"1")`. Int-key price map misses on `"10"`
  (`G(pid,"10",-1)==-1`) while `G(pid,10,-1)==2.5`. `H(pnm,"pen")` vs `H(pnm,10)`.
- **Files + JSON** — `Write`/`Read`/`Lines`/`App` with `J(rows,Ch(10))` (no `\n`
  escape fragility). `JsonS` sorts keys at every level and **renders integral floats
  without `.0`** (`{"mean":3.2,"n":5}`, `{"AAPL":2.5,"GOOG":10,"MSFT":6}`) — matches
  Python `json.dumps(conv(o), sort_keys=True, separators=(",", ":"))` after converting
  integral floats to int.
- **`Round` is half-away-from-zero** (C `round()`), not Python banker's `round(2.5)==2`.
  `Round(3.2)==3`, `Floor(3.2)==3`, `Ceil(3.2)==4`.

## Part 4 — Comparison with med / med2 / med3 / med4 first-pass

| Set | N | Toolchain | FT first-pass | Notes |
|---|---:|---|---:|---|
| med (original) | 8 | pre-short-circuit | 4/8 (50%) | 3× `&&`, 1× `1==true` |
| med2 | 4 | post-short-circuit | 3/4 (75%) | 1× T-statement-return |
| med3 | 8 | return + T-tail + Fmt + Guard | 7/8 vs checks, 8/8 vs solutions | 1× check bug (harness) |
| med4 | 3 | + file IO + JSON + time | 3/3 (100%) | 0 check bugs |
| **med5** | **3** | **+ float box + typed keys + files** | **3/3 (100%)** | 0 check bugs; FT↔Py byte-identical |

Directionally clean on the post-242 surface. Caveat: N=3, one authoring model that
has read the FT implementation — not a population-level claim.

## Part 5 — Remaining traps (float / map keys / files)

1. **Integral floats print without `.0`** — `O(2.0)`→`2`, `Sv(2.0)`→`"2"`,
   `JsonS(2.0)`→`2`. Do not expect `2.0` in text output; assert on `Y` and values.
2. **Python refs need `f2s`** — `str(2.0)` is `"2.0"`; mirror FT’s short float print
   or checks/byte-identity will fail.
3. **Map keys are type-strict (`1`≠`"1"`)** — normalize with `Iv`/`Sv` before insert
   and lookup; `G`/`H` with the wrong key type is a silent miss (default / `false`).
4. **`JsonS` sorts keys and flattens integral floats** — great for cross-language
   identity with a `jconv` helper; do not assume insertion order or `2.0` text.
5. **`App` + `Lines`** — trailer `App(path,Ch(10)+"END")` then `Lines` yields n+1 rows
   (no phantom empty line when the body itself has no trailing newline).
6. **`Round` ≠ Python `round`** — half away from zero; use a local `ft_round` in refs
   when the value can be `*.5`.

## Reproduce

```bash
python ft_bench/run_med5.py      # 3/3 green (first-pass frozen in med5_results_firstpass.json)
node ft_bench/count_med5.mjs     # o200k totals; med5_tokens.json
python -m ft check ft_bench/med5/m24_sensorstats.ft
```

Artifacts: `ft_bench/med5_tasks.py`, `ft_bench/med5/*.{ft,py}` (6 files),
`ft_bench/run_med5.py`, `ft_bench/count_med5.mjs`, `ft_bench/med5_results.json`,
`ft_bench/med5_results_firstpass.json`, `ft_bench/med5_tokens.json`,
`ft_bench/med5_payload.json`.

## med6 note (partial, wrap-up cut)

med6 (return / T-tail / Guard) tasks + solutions exist under `ft_bench/med6/` and
`run_med6.py` is green (ft 3/3, python 3/3). First-pass froze with **one check bug**
on `m27_opsafe` (checks said `ok:6 err:2`; both solutions correctly printed
`ok:5 err:3`) — solutions were byte-identical and correct. No `med6_report.md` /
token count / `ft stats` wiring in this wrap-up.
