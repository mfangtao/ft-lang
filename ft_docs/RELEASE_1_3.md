# FT 1.3.0 — Developer Release Notes (one page)

**Date:** 2026-12-18 · **Version:** `ft/version.py` = `1.3.0` · **Gate:** `python ft_bench/acceptance2.py`

## What's in 1.3

| Area | Change |
|---|---|
| Language | `Rg(a,b)` two-arg range (Python `range(a,b)`, no step); keep `Rg(n)` |
| Language | Scientific-notation floats `1e-3` `2.5E2` `1e+2` (always `Y`=`f`) |
| Language | Recursion error is `recursion limit: 256` (FTError + line:col), not raw `RecursionError` |
| Language | int64 note: VM unbounded, C is int64, portable max `2^63-1` (SPEC §5) |
| Quality | `Read`/`Write`/`App` preserve newlines exactly (`newline=""`); `Lines` strips one trailing `\r` |
| Quality | `ft_tests/test_crlf_paths.py` — CRLF content + paths with spaces |
| Quality | `fmt` keeps top-level scripts bare (no forced `F main` wrap) |
| Quality | PITFALLS **61–70**; VM map-key collapse quirk `{1:true}` documented (not fixed) |
| Release | CHANGELOG 1.3.0 finalized; site 1.3 blurb; AGENT_CARD synced |
| Release | `ft/dist/ft.pyz` + `dist/ft-portable.zip` rebuilt |
| Release | PERF.md refreshed (fib(20): VM 131 ms / Node 70 ms / C 4 ms) |

## Backends

- **VM (Python)** — reference. `Rg(a,b)`, sci floats, recursion limit, exact CRLF IO.
- **JS** — `FT_range(a,b)` updated; sci floats emit valid JS. Float boxing (item 242) still open.
- **C** — `bi_Rg` 1–2 args; sci floats emit valid C. 12 VM-only builtins still refuse at compile time (`C_LIMITS.md`).

## Tests to run

```text
python -m pytest ft_tests/test_crlf_paths.py ft_tests/test_l2_lang.py ft_tests/test_l2_parity.py ft_tests/test_fmt.py -q
python ft_bench/acceptance2.py          # must be 24/24 or better
```

## Known gaps (do not regress)

1. JS float boxing / `Y(2.0)=="f"` end-to-end (L1 track).
2. VM map literal insertion collapses `1`/`true` and `1`/`1.0` keys (Python `dict`); lookup is `ft_eq`-strict (PITFALLS #65).
3. JS map literal key folding (item 157) still open for plain-object path.

## Rebuild

```text
python ft_bench/build_dist.py        # ft/dist/ft.pyz
python ft_bench/build_portable.py    # dist/ft-portable.zip
```
