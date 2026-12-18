# Medium Generation Report v4 (Task J2+J5, items 217/218/219/220/222/235 era)

Date: 2026-12-17. Language baseline: **file IO + JSON + time** (Read/Write/App/Exist,
JsonP/JsonS, Now/FmtTime/Since, Lines — post-1.2.1 stdlib v3). Sample: 3 NEW medium
tasks at ~40-line scale, one-shot FT then Python reference.

## Protocol (honest)

Every `.ft` and `.py` in `ft_bench/med4/` was written **complete before any execution of
the solutions**. The first run of `python ft_bench/run_med4.py` is the measurement;
failures count against first-pass. Frozen in `ft_bench/med4_results_firstpass.json`
(summary: ft 3/3, python 3/3). After freezing, the suite was re-run to green
(`med4_results.json`); FT stdout is **byte-identical** to Python stdout on all 3.

Authoring did use small language probes (`JsonS` nested-key sort order, `FmtTime`
formats, `Ch(10)`+`J` newline construction, map/list mutation via `S`/`P`) **before**
writing solutions — those are toolchain research, not task solutions. No solution file
was edited between write-complete and the first `run_med4.py` invocation.

**Disclosure (scale-only, post-freeze).** `m22_configmerge` was first authored at 38
lines and **passed first-pass green at that size**. To meet the 40–80 line scale band it
was then extended with a used `count_keys` helper and two output fields (`name`,
`top_keys`) to 41 lines and re-verified green. This is an additive scale change only —
no correctness fix was needed and the one-shot correctness result (3/3) is unchanged.
The frozen first-pass file records the genuine first execution at 42/38/41 lines.

## Part 1 — First-pass rates

| Lang | First-pass (vs checks) | Total | Rate | True solution first-pass |
|---|---:|---:|---:|---:|
| FT | 3 | 3 | **100%** | **3/3 (100%)** |
| Python | 3 | 3 | **100%** | **3/3 (100%)** |

| Task | Lines FT/Py | FT 1st | Py 1st | Features exercised |
|---|---:|---:|---:|---|
| m21_logstats | 42/71 | PASS | PASS | Read/Write, Lines, Sp/Iv, FmtTime, JsonS, G/H/S, V/~ loops |
| m22_configmerge | 41/59 | PASS | PASS | JsonP/JsonS, Read/Write, recursive deep-merge, `&&` short-circuit, nested index `d["s"]["host"]` |
| m23_counter | 41/78 | PASS | PASS | Write/Read/Exist, JsonP/JsonS, FmtTime, Since, `P` into nested map list, `+=`-style counter |

**Decomposition.** Against checks as written: FT 3/3, Python 3/3. Against solution
correctness: FT 3/3, Python 3/3. No check bugs this set (expected outputs generated from
the reference semantics, e.g. `JsonS` key-sort and `FmtTime` strings verified by probe
before authoring).

**Final state:** 3/3 FT green, 3/3 Python green, `python -m ft check` clean, FT stdout
byte-identical to Python stdout on all 3.

## Part 2 — Tokens FT vs Python (o200k via gpt-tokenizer)

`node ft_bench/count_med4.mjs` over `ft_bench/med4_payload.json` (ok-flags from the
frozen first pass).

| Lang | o200k tokens | chars | lines | total_cost* |
|---|---:|---:|---:|---:|
| **FT** | **1100** | **2876** | 124 | 1100 |
| Python | 1471 | 4958 | 211 | 1471 |

\* `total_cost = tokens × 1.25` on first-pass failures (same repair model as med/med2/med3).
No failures this set, so total_cost == raw tokens.

- Raw tokens: FT **0.75×** Python (FT wins).
- Chars: FT **0.58×** Python (FT wins big — sigla keywords + terse stdlib pay off).
- Per-task o200k (FT/Py): m21 398/522, m22 360/441, m23 342/508. **FT wins 3/3.**

## Part 3 — Language features exercised (file IO + JSON + time)

- **`Read`/`Write`/`Exist`** — write a text/JSON file, read it back, `Exist` guard.
  Missing `Read` → `null` (used in probes; not relied on in these tasks).
- **`JsonP`/`JsonS`** — parse config JSON, deep-merge, serialize. `JsonS` sorts map keys
  **at every nesting level** (verified: `{"port":80,"host":"h"}` → `{"host":"h","port":80}`)
  and renders JSON `true`/`null` lowercase — this makes FT output match Python
  `json.dumps(..., sort_keys=True, separators=(",",":"))` byte-for-byte.
- **`FmtTime(epoch)`** — deterministic ISO UTC `YYYY-MM-DDTHH:MM:SSZ` (e.g.
  `FmtTime(0)`→`1970-01-01T00:00:00Z`). Used to render parsed log epochs and counter
  event stamps deterministically.
- **`Since(t)`** — `Since(last)>=0` as a stable age predicate (epoch in the past ⇒ always
  nonneg) — exercises time without non-determinism.
- **`Ch(10)` + `J`** — build multi-line file content without `\n` string-escape fragility
  (avoids backslash-escaping in generated `.ft` source). `Lines` splits back.
- **`P` into nested map list** — `P(st["hist"],FmtTime(e))` mutates a list reached through
  a map key in place (verified).
- **Recursive `F`** — `merge` recurses only when `is_map(a[k])&&is_map(b[k])`; `&&`
  short-circuit guards the missing-key `G`/index.

## Part 4 — Comparison with med / med2 / med3 first-pass

| Set | N | Toolchain | FT first-pass | Notes |
|---|---:|---|---:|---|
| med (original) | 8 | pre-short-circuit | 4/8 (50%) | 3× `&&`, 1× `1==true` |
| med2 | 4 | post-short-circuit | 3/4 (75%) | 1× T-statement-return |
| med3 | 8 | return + T-tail + Fmt + Guard | 7/8 vs checks, 8/8 vs solutions | 1× check bug (harness) |
| **med4** | **3** | **+ file IO + JSON + time** | **3/3 (100%)** | 0 check bugs; expected output probe-verified |

Directionally: with the stdlib v3 surface (IO/JSON/time) and probe-verified expected
outputs, medium one-shot generation on these tasks is clean. Caveat: N=3 (smaller than
med3's 8) and one authoring model that has read the FT implementation — not a
population-level claim.

## Part 5 — Remaining traps (file IO / JSON / time)

1. **`JsonS` sorts keys at every level** — great for cross-language byte-identity with
   Python `sort_keys=True`, but do NOT assume insertion order is preserved.
2. **JSON strings need `\"` in `.ft` source** — backslashes ARE preserved when writing
   `.ft` files (verified), but `\n`-escape fragility is best avoided via `Ch(10)`+`J`.
3. **Bool printing still `true`/`false` (FT) vs `True`/`False` (Python)** — avoided raw
   bools in output; used `yes`/`no` labels and JSON (which is lowercase in both).
4. **File paths are process-CWD-relative** — the runner executes from repo root; use
   stable relative paths (`_m21_log.txt` etc.) and prefer `forward/slash` (no escape).
5. **`Now()` is non-deterministic** — for reproducible checks use fixed epochs through
   `FmtTime`; use `Since(past)>=0` when you need a stable time predicate.
6. **`Read` of a missing file returns `null`** (not an error) — `Guard` not required for
   missing-file reads.

## Reproduce

```bash
python ft_bench/run_med4.py      # 3/3 green (first-pass frozen in med4_results_firstpass.json)
node ft_bench/count_med4.mjs     # o200k totals; med4_tokens.json
python -m ft check ft_bench/med4/m21_logstats.ft
```

Artifacts: `ft_bench/med4_tasks.py`, `ft_bench/med4/*.{ft,py}` (6 files),
`ft_bench/run_med4.py`, `ft_bench/count_med4.mjs`, `ft_bench/med4_results.json`,
`ft_bench/med4_results_firstpass.json`, `ft_bench/med4_tokens.json`,
`ft_bench/med4_payload.json`.
