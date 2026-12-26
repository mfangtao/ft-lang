# FT 总验收归档 · ACCEPTANCE_V4 (2026-12-18)

**Version:** `ft/version.py` = `1.3.0` · **Scope:** roadmap through **1.3 / batches J–K**
· **Gate:** `python ft_bench/acceptance2.py` = **24/24 PASS**

## Done (through 1.3 / J–K)

| Area | Status |
|---|---|
| Language core (`Rg(a,b)`, sci floats, `return`/T-tail, recursion limit) | ✅ |
| Toolchain (`ft run/check/fmt/gen/build/buildc/translate/stats/doctor`) | ✅ |
| Backends: VM (reference) · JS · C (102 builtins, 12 refused at compile) | ✅ |
| Release 1.3 notes + CHANGELOG + AGENT_CARD + site blurb | ✅ |
| Fuzz 100 (`ft_bench/fuzz_small.py`) — **0 crashes**, rest clean `FTError` | ✅ |
| VM robustness: `%0`→`FTError("mod0")`, cross-type compare→`FTError` | ✅ |

## Gates (all green)

| Gate | Command | Result |
|---|---|---|
| acceptance2 (unit + cookbook + examples + toolchain + diff) | `python ft_bench/acceptance2.py` | **24/24** |
| Cookbook | `python ft_bench/run_cookbook.py` | 30/30 |
| Differential (VM) | `python ft_bench/run_diff.py` | 30/30 at archive time → **现已扩至 52/52**（含并发/Result/map-float/L8/pkg/`mapkey_float`/records/闭包/JSON/`andor`·`listcmp`，见 `ACCEPTANCE_ECOSYSTEM.md` Gates） |
| Invariants | `python ft_bench/run_invariants.py` | green |
| Golden | `python ft_bench/run_golden.py` | green |
| Unit suites | `python -m pytest ft_tests -q` | green (148+ core) |
| Fuzz 100 | `python ft_bench/fuzz_small.py --report` | 0 crashes |

## Fuzz summary (100 tiny random programs, seed 20261218)

- **56 clean** (ran to completion) · **44 clean errors** (all `FTError`, acceptable) · **0 crashes**
- Clean-error kinds: comparison/type-mismatch 25 · index 9 · other 6 · arithmetic (div0/mod0) 4
- Re-verified **0 crashes across 6 seeds (600 programs)**. Report: `ft_bench/fuzz_report.md`.

## Known residuals → see `ft_docs/LIMITS.md`

1. **VM map-key collapse quirk** `{1:true}` / `{1:1.0}` (Python `dict` insertion); lookup is `ft_eq`-strict. Not fixed. (L1)
2. **`JsonP("2.0")`** float-form display vs JSON expectations differ. (L5)
3. **C builtin subset** — 12 VM-only builtins refused at compile time (`C_LIMITS.md`). (L6) — *归档后已修（1.4.6 起 142/142），现状见 `LIMITS.md` L6 **FIXED**。*
4. JS float boxing (242) + JS map-key folding (157) open. (L2, L3) — *归档后已修，现状见 `LIMITS.md` L2/L3 **FIXED**。*
5. Parser: map literal before a `{` block mis-parses (clean `FTParseError`). (L8)

## Links

- Release notes · `RELEASE_1_3.md` · `CHANGELOG.md`
- Limits · `LIMITS.md` · `NUMPOLICY.md` · `C_LIMITS.md` · `PITFALLS.md`
- Spec · `SPEC.md` · `SPEC_CARD.md` · `AGENT_CARD.md` · `PROMPT.md`
- Roadmap · `ROADMAP30_J.md` · `ROADMAP30_K.md`
- Fuzz · `ft_bench/fuzz_small.py` · `ft_bench/fuzz_report.md`
- Rebuild · `python ft_bench/build_dist.py` · `python ft_bench/build_portable.py`
