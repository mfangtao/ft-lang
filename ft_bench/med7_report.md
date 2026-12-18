# Medium Generation Report v7 (nested maps/lists + parse-sensitive shapes)

Date: 2026-12-18. Language baseline: **post-med6** (return / T-tail / Guard + nested
index assign + Flatten/Mp). Sample: 3 NEW medium tasks at ~30–60-line FT scale,
one-shot FT then Python reference. Focus: nested map/list structures and the
parse-sensitive shapes named in LIMITS L8 (map literal before a `{` block) — exercised
via the documented bind-before-block workaround, **not** by fixing the parser
(sibling owns N1).

## Protocol (honest)

Every `.ft` and `.py` in `ft_bench/med7/` was written **complete before any execution
of the solutions**. The first run of `python ft_bench/run_med7.py` is the measurement;
failures count against first-pass. Frozen in `ft_bench/med7_results_firstpass.json`
(summary: **ft 3/3, python 3/3**). After freezing, the suite was re-run green
(`med7_results.json`); FT stdout is **byte-identical** to Python stdout on all 3
(verified immediately after freeze, before writing this report).

Authoring used small language probes from the diff-40 set (`map_then_block`,
`listmap_block`, nested index assign, `Flatten`/`Mp` one-lambda form) **before**
writing solutions — toolchain research, not task solutions. Expected outputs were
computed from the task contracts and a scratch calculation, not by running the suite.
No solution file was edited between write-complete and the first `run_med7.py` invocation.

## Part 1 — First-pass rates

| Lang | First-pass (vs checks) | Total | Rate | True solution first-pass |
|---|---:|---:|---:|---:|
| FT | 3 | 3 | **100%** | **3/3 (100%)** |
| Python | 3 | 3 | **100%** | **3/3 (100%)** |

| Task | Lines FT/Py | FT 1st | Py 1st | Features exercised |
|---|---:|---:|---:|---|
| m30_deptree | 55/78 | PASS | PASS | map-of-maps with list values, recursive rollup/depth/DFS leaves, bind-before-block (`cfg`/`xs` + T), G-defaults, Srt/K |
| m31_matrix | 32/33 | PASS | PASS | 3×3 nested lists, nested `t[i][j]=m[j][i]`, Flatten + `Mp(xs,(x)=>Sv(x))`, nested index set `m[1][2]=99` |
| m32_ledger | 38/44 | PASS | PASS | map-of-lists-of-maps, per-account / per-tag aggregation, G-delta insert `S(by_tag,tg,G(...)+a)`, max via T-assign |

**Decomposition.** Against checks as written: FT 3/3, Python 3/3. Against solution
correctness: FT 3/3, Python 3/3. **0 check bugs this set.** FT↔Python stdout is
byte-identical on all 3 (verified after freeze).

**Final state:** 3/3 FT green, 3/3 Python green, FT stdout byte-identical to Python.

## Part 2 — Tokens FT vs Python (o200k via gpt-tokenizer)

`node ft_bench/count_med7.mjs` over `ft_bench/med7_payload.json` (ok-flags from the
frozen first pass).

| Lang | o200k tokens | chars | lines | total_cost* |
|---|---:|---:|---:|---:|
| **FT** | **1218** | 2786 | 130 | 1218 |
| Python | 1448 | 4015 | 160 | 1448 |

\* `total_cost = tokens × 1.25` on first-pass failures (same repair model as med…med6).
No failures this set, so total_cost == raw tokens.

- Raw tokens: FT **0.84×** Python (FT wins).
- Chars: FT **0.69×** Python (FT wins).
- Per-task o200k (FT/Py): m30 535/646, m31 382/443, m32 301/359. **FT wins 3/3.**
- Note: Python gaps here are narrower than med4–med6 because the tasks lean on
  nested literals and short helpers where Python is also compact; FT still wins on
  every task.

## Part 3 — Language features exercised (nested maps/lists + parse-sensitive)

- **Bind-before-block (L8 workaround)** — `cfg={"deep":1}` then `T G(cfg,"deep",0)>1{…}`
  and `xs=[{"k":5}]` then `T xs[0]["k"]>3{…}`. Both are the documented safe shapes;
  the L8 failure mode is a map literal *inside* an expression immediately followed by
  a `{` body (`T G({"a":1},"a",0)>0{…}`). Do not write the inline form until N1 lands.
- **Nested index assign at depth** — `t[i][j]=m[j][i]` and `m[1][2]=99` mutate in
  place (INVARIANTS #9). Read with the same path: `xs[0]["k"]`.
- **Map-of-maps with list values** — `tree[name]={"kids":[…],"score":n}`; recurse
  over `G(G(tree,n,{}),"kids",[])`. Missing node → `[]`/`0` via nested `G` defaults.
- **Map-of-lists-of-maps** — `accounts[name]` is a list of `{amt,tag}` maps;
  `V tx accounts[name]` binds each map; `tx["amt"]` / `tx["tag"]` read fields.
- **Delta insert** — `S(by_tag,tg,G(by_tag,tg,0)+a)` accumulates without a missing-key
  throw; same pattern as med5 counters.
- **One-arg lambda in a call** — `J(Mp(flat,(x)=>Sv(x)),",")` is legal (body is one
  expression). Nested arrow chains `(n)=>()=>e` remain a parse trap (PITFALLS #7) —
  use `F` for multi-step helpers.
- **DFS order is kids-order** — `leaves` appends in the order children appear;
  Python ref must iterate `tree[n]["kids"]` in list order (not sorted) to match.

## Part 4 — Comparison with med / med2 / med3 / med4 / med5 / med6 first-pass

| Set | N | Toolchain | FT first-pass | Notes |
|---|---:|---|---:|---|
| med (original) | 8 | pre-short-circuit | 4/8 (50%) | 3× `&&`, 1× `1==true` |
| med2 | 4 | post-short-circuit | 3/4 (75%) | 1× T-statement-return |
| med3 | 8 | return + T-tail + Fmt + Guard | 7/8 vs checks, 8/8 vs solutions | 1× check bug (harness) |
| med4 | 3 | + file IO + JSON + time | 3/3 (100%) | 0 check bugs |
| med5 | 3 | + float box + typed keys + files | 3/3 (100%) | 0 check bugs; FT↔Py byte-identical |
| med6 | 3 | + return / T-tail / Guard | 2/3 vs checks, 3/3 vs solutions | 1× check bug (harness); FT↔Py byte-identical |
| **med7** | **3** | **+ nested maps/lists + L8-safe shapes** | **3/3 (100%)** | 0 check bugs; FT↔Py byte-identical |

Directionally clean on the post-242 surface. Caveat: N=3, one authoring model that
has read the FT implementation — not a population-level claim. med7 deliberately
avoided the L8 inline-map-before-block form; a post-N1 suite should re-include it.

## Part 5 — Remaining traps (nested maps/lists / parse-sensitive)

1. **Map literal before `{` block still mis-parses (L8, open)** — bind to a name
   first. `T G({"a":1},"a",0)>0{…}` → `FTParseError`; `m={"a":1}` then `T G(m,…){…}` is fine.
2. **Same for list-of-maps in a block head** — `V x [{"a":1}]{…}` fails; assign the
   list first.
3. **Missing key / OOB throws** — `d[k]` and `xs[i]` are unchecked. Use `G(d,k,def)`,
   `H(d,k)`, `Z(xs)`, or `Guard(xs[i],null)` (PITFALLS #59).
4. **`V x d` over a map yields pairs** — iterate `V k K(d)` for keys, or index
   `x[0]`/`x[1]` if you really want pairs (PITFALLS #13).
5. **Do not mix key types in one map literal** — `{1:true, true:9}` collapses under
   Python `dict` (PITFALLS #65). String keys only in these tasks.
6. **Lambda body is one expression** — `Mp(xs,(x)=>Sv(x))` is fine; anything with
   statements needs `F`. No nested arrows.
7. **`Flatten` is one level** — `Flatten([[1,2],[3]])`→`[1,2,3]`; deeper nesting needs
   a second pass or a recursive helper.
8. **Print aggregates carefully** — `O([1,2])` is `[1,2]` (no spaces) but `Sv(list)`
   may not match Python `str(list)`. Prefer `J(Mp(xs,(x)=>Sv(x)),",")` for cross-lang
   identity.

## Reproduce

```bash
python ft_bench/run_med7.py      # 3/3 green (first-pass frozen in med7_results_firstpass.json)
node ft_bench/count_med7.mjs     # o200k totals; med7_tokens.json
python -m ft check ft_bench/med7/m30_deptree.ft
```

Artifacts: `ft_bench/med7_tasks.py`, `ft_bench/med7/*.{ft,py}` (6 files),
`ft_bench/run_med7.py`, `ft_bench/count_med7.mjs`, `ft_bench/med7_results.json`,
`ft_bench/med7_results_firstpass.json`, `ft_bench/med7_tokens.json`,
`ft_bench/med7_payload.json`.
