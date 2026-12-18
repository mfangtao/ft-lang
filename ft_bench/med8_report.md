# Medium Generation Report v8 (parse-safe maps + float + files + return/T)

Date: 2026-12-18. Language baseline: **post-med7** (return / T-tail / Guard / Or +
float boxing + L8 maps + files/JSON). Sample: 3 NEW medium tasks at ~35–80-line
scale, one-shot FT then Python reference. Focus: the comprehensive surface named in
`med8_tasks.py` — map-literal-in-T-header, bind-before-block maps, float mean +
Round half-away, Write/Read/Lines round-trip, JsonS/JsonP, T-tail chains, early
`return`, Guard fallbacks, G/H/S map ops.

## Protocol (honest)

Every `.ft` and `.py` in `ft_bench/med8/` was written **complete before any execution
of the solutions**. The first run of `python ft_bench/run_med8.py` is the
measurement; failures count against first-pass. Frozen in
`ft_bench/med8_results_firstpass.json` (summary: **ft 3/3, python 3/3**). After
freezing, the suite was re-run green (`med8_results.json`); FT stdout is
**byte-identical** to Python stdout on all 3 (verified immediately after freeze,
before writing this report).

Authoring used the pre-existing language probe `_probe_med8.py` (T-tail chain,
early-return `find_w`/`band`, Round/Floor/Ceil half-away, Y types, Guard(Iv),
JsonS/JsonP, float means) plus reading the builtin/VM implementation (`/` is
int-division only when both sides are int; `to_str` prints integral floats without
`.0`) **before** writing solutions — toolchain research, not task solutions.
Expected outputs were computed from the task contracts and a scratch calculation,
not by running the suite. No solution file was edited between write-complete and the
first `run_med8.py` invocation.

## Part 1 — First-pass rates

| Lang | First-pass (vs checks) | Total | Rate | True solution first-pass |
|---|---:|---:|---:|---:|
| FT | 3 | 3 | **100%** | **3/3 (100%)** |
| Python | 3 | 3 | **100%** | **3/3 (100%)** |

| Task | Lines FT/Py | FT 1st | Py 1st | Features exercised |
|---|---:|---:|---:|---|
| m33_mapclass | 31/52 | PASS | PASS | word-freq map build `S(freq,w,G(freq,w,0)+1)` inside `V`, T-tail chain `cls`, early-return `find_w`, **inline map literal in T-header** `T G({"x":1},"x",0)>0{…}`, **list-of-map in V-header** `V x [{"a":1}]{…}`, Srt/K max walk |
| m34_floatlog | 37/75 | PASS | PASS | file round-trip Write/Lines/Read, per-key float sums/counts, means + grand via float division, Round/Floor/Ceil half-away, Y type tags, JsonS/JsonP round-trip with `&&` compare, map literal with variable values |
| m35_orders | 36/55 | PASS | PASS | CSV rows through a file, `Guard(Iv(f[1]),0)` parse fallback, early-return band chain, per-tag int aggregation, Srt/K top-tag walk |

**Decomposition.** Against checks as written: FT 3/3, Python 3/3. Against solution
correctness: FT 3/3, Python 3/3. **0 check bugs, 0 solution bugs this set** — every
failure class the decomposition distinguishes is empty; the first pass is genuinely
green on both sides, not a washed check string. FT↔Python stdout is byte-identical
on all 3 (verified after freeze).

**Final state:** 3/3 FT green, 3/3 Python green, FT stdout byte-identical to Python.

## Part 2 — Tokens FT vs Python (o200k via gpt-tokenizer)

`node ft_bench/count_med8.mjs` over `ft_bench/med8_payload.json` (ok-flags from the
frozen first pass).

| Lang | o200k tokens | chars | lines | total_cost* |
|---|---:|---:|---:|---:|
| **FT** | **1034** | 2442 | 107 | 1034 |
| Python | 1582 | 4834 | 185 | 1582 |

\* `total_cost = tokens × 1.25` on first-pass failures (same repair model as med…med7).
No failures this set, so total_cost == raw tokens.

- Raw tokens: FT **0.65×** Python (FT wins).
- Chars: FT **0.51×** Python (FT wins).
- Per-task o200k (FT/Py): m33 328/411, m34 387/732, m35 319/439. **FT wins 3/3.**
- The gap is widest on m34 (0.53×): Python's reference carries `f2s`/`jconv`/
  `ft_json_s`/`ft_round` helpers to mimic FT's float/JSON/Round semantics, while FT
  gets them as builtins (`Sv`, `JsonS`, `Round`).

## Part 3 — Language features exercised (parse-safe maps + float + files + return/T)

- **Map literal in a T-header now parses (L8 fixed)** —
  `T G({"x":1},"x",0)>0{O("lit:ok")}:{O("lit:no")}` runs clean. med7 Part 5 trap #1
  ("map literal before `{` block mis-parses") is **stale**: the L8-safe parse landed
  (see `ft/parser.py` map-literal comment: "`{` in expression-start position is
  ALWAYS a map … never swallows a following `{ body }`").
- **List-of-maps in a V-header also parses** — `V x [{"a":1}]{O("pair:"+Sv(G(x,"a",0)))}`
  runs clean. med7 trap #2 is likewise stale.
- **Map literal with variable values** — `snap={"grand":grand,"n":4}` parses and
  evaluates (keys and values are full `parse_expr()`); JsonS/JsonP round-trips it.
- **Bind-before-block maps still work** — `freq={}` / `sums={}` / `by_tag={}` bound
  before the `V` block, then `S(m,k,G(m,k,def)+v)` delta-insert (med5 pattern).
- **T-tail chain** — `F cls(n){T n<=1{"once"}:{T n==2{"twice"}:{"many"}}}` returns
  the tail value of the `T…:{T…:{…}}` chain.
- **Early return** — `F find_w(d,w){T H(d,w){return d[w]} return 0}` and
  `F band(n){T n>=15{return "hi"} T n>=5{return "mid"} return "lo"}`: `return` exits
  the function immediately; the statement after a T-block is reachable when the
  condition is false.
- **Float semantics** — `/` is float division when either side is a float
  (`ft/vm.py` binop: int//int only when both are non-bool ints); `Sv`/`to_str`
  prints integral floats as `3` not `3.0`; `Y` distinguishes `n`/`f`; `Round` is
  half-away-from-zero (2.5→3, 1.5→2, 2.4→2).
- **Files + JSON** — `Write(p,J(rows,Ch(10)))` → `Lines(Read(p))` gives exactly the
  rows (no trailing empty when there is no trailing newline); `JsonS` writes
  `{"grand":2.5,"n":4}`, `JsonP` gives back `2.5` float and `4` int so
  `b["n"]==4&&b["grand"]==grand` holds.
- **Guard as a special form** — `Guard(Iv("zz"),0)` returns 0 on parse error; inside
  the loop `Guard(Iv(f[1]),0)` is the safe-int parse (never fires on this clean
  data, but is the prescribed shape).

## Part 4 — Comparison with med…med7 first-pass

| Set | N | Toolchain | FT first-pass | Notes |
|---|---:|---|---:|---|
| med (original) | 8 | pre-short-circuit | 4/8 (50%) | 3× `&&`, 1× `1==true` |
| med2 | 4 | post-short-circuit | 3/4 (75%) | 1× T-statement-return |
| med3 | 8 | return + T-tail + Fmt + Guard | 7/8 vs checks, 8/8 vs solutions | 1× check bug (harness) |
| med4 | 3 | + file IO + JSON + time | 3/3 (100%) | 0 check bugs |
| med5 | 3 | + float box + typed keys + files | 3/3 (100%) | 0 check bugs; FT↔Py byte-identical |
| med6 | 3 | + return / T-tail / Guard | 2/3 vs checks, 3/3 vs solutions | 1× check bug (harness); FT↔Py byte-identical |
| med7 | 3 | + nested maps/lists + L8-safe shapes | 3/3 (100%) | 0 check bugs; FT↔Py byte-identical |
| **med8** | **3** | **+ inline L8 maps + float log + files + return/T** | **3/3 (100%)** | 0 check bugs; FT↔Py byte-identical |

Directionally clean on the post-242 surface. Caveat: N=3, one authoring model that
has read the FT implementation — not a population-level claim. med8 deliberately
*includes* the inline map-before-block shapes med7 avoided (the task contract names
them); they now work, which is the main delta vs med7.

## Part 5 — Remaining traps (this surface)

1. **`/` on two ints floors** — `10/4` is `2`, not `2.5`. Keep sums in float
   (`0.0+v`) or the mean/grand checks fail silently (output `2` instead of `2.5`).
   Same trap for `sums[k]/cnt[k]` when sums stayed int.
2. **Missing key / OOB throws** — `d[w]` and `f[i]` are unchecked. Use `G(d,k,def)`,
   `H(d,k)`, `Z(xs)`, or `Guard(Iv(f[1]),0)` (PITFALLS #59).
3. **`Y` of an int is `n`, of a float `f`** — a mean computed with true float
   division tags `f`; if both operands were ints you get `n` and the `ymean:f` check
   fails. Force `total=0.0` before accumulating.
4. **JsonP returns Python ints/floats** — `b["n"]==4` is int equality; a float `4.0`
   in the snapshot still `==4` under `ft_eq`, but `Y` output would differ. Keep the
   literal `4` for `n`.
5. **Sv of integral floats drops `.0`** — `3.0` prints as `3`. Checks like `s1:3`
   match either, but cross-lang identity needs the same `f2s` in the Python ref.
6. **Lambda body is one expression** — anything with statements needs `F`. No
   nested arrows (PITFALLS #7).
7. **Short check strings risk false positives** — `n:5` and `pair:1` are
   substring-checked with whitespace stripped; keep them on their own `O` line and
   avoid neighbouring lines that could absorb them.

## Reproduce

```bash
python ft_bench/run_med8.py      # 3/3 green (first-pass frozen in med8_results_firstpass.json)
node ft_bench/count_med8.mjs     # o200k totals; med8_tokens.json
python -m ft stats               # med8 auto-discovered row
```

Artifacts: `ft_bench/med8_tasks.py`, `ft_bench/med8/*.{ft,py}` (6 files),
`ft_bench/run_med8.py`, `ft_bench/count_med8.mjs`, `ft_bench/med8_results.json`,
`ft_bench/med8_results_firstpass.json`, `ft_bench/med8_tokens.json`,
`ft_bench/med8_payload.json`.
