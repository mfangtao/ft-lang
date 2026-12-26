# FT 总验收归档 · ACCEPTANCE_V5 (2026-12-18)

**Version:** `ft/version.py` = `1.3.1` · **Scope:** roadmap through **1.3.1 / batch P1–P2 (items 361–369)**
· **Gate:** `python ft_bench/acceptance2.py` = **26/26 PASS**

## Done (through 1.3.1 / P1–P2)

| Area | Status |
|---|---|
| Language core (`Rg(a,b)`, sci floats, `return`/T-tail, recursion limit) | ✅ |
| Language sugar 1.3.1 (`for i in 0..n`, `Or(a,b)`, `fmt --diff`) | ✅ |
| Toolchain (`ft run/check/fmt/gen/build/buildc/translate/stats/doctor`) | ✅ |
| Backends: VM (reference) · JS · C (102+ builtins, 12 refused at compile) | ✅ |
| Release 1.3.1 notes + CHANGELOG + AGENT_CARD + site blurb | ✅ |
| Fuzz 100 (`ft_bench/fuzz_small.py`) — **0 crashes**, rest clean `FTError` | ✅ |
| VM robustness: `%0`→`FTError("mod0")`, cross-type compare→`FTError` | ✅ |
| **L8 FIXED** — map literal before `{` block parses correctly (F3) | ✅ |
| **L7 policy pinned** — missing-key read is `G(d,k,def)`; `d[k]` only when guaranteed | ✅ |

## Gates (all green)

| Gate | Command | Result |
|---|---|---|
| acceptance2 (unit + cookbook + examples + toolchain + diff) | `python ft_bench/acceptance2.py` | **26/26** |
| Sugar tests (`for` range, `Or`, `fmt --diff`) | `python -m pytest ft_tests/test_sugar_131.py -q` | **22/22** |
| Cookbook | `python ft_bench/run_cookbook.py` | 30/30 |
| Differential (VM) | `python ft_bench/run_diff.py` | 30/30（归档时；现 52/52） |
| Invariants | `python ft_bench/run_invariants.py` | green |
| Golden | `python ft_bench/run_golden.py` | green |
| Unit suites | `python -m pytest ft_tests -q` | green (486 passed) |
| Fuzz 100 | `python ft_bench/fuzz_small.py --report` | 0 crashes |

## New in 1.3.1 (batch P2 sugar)

1. **`for i in 0..n`** — statement sugar for `V i Rg(n)`; `for i in a..b` → `V i Rg(a,b)`;
   `for x in xs` → `V x xs`. Desugars at parse time (no new AST node).
   `fmt` prints the canonical `V` form. Tests: `ft_tests/test_sugar_131.py`.
2. **`Or(a,b)`** — null-based default: `a` if `a` is not `null`, else `b`.
   Not truthy-based: `Or(0,5)`→`0`, `Or(false,5)`→`false`, `Or("",5)`→`""`.
   VM / JS / C parity. Tests: `ft_tests/test_sugar_131.py`.
3. **`ft fmt --diff`** — unified diff on stdout, exit 1 if dirty, exit 0 if clean.
   Does not write the file. Tests: `ft_tests/test_sugar_131.py`.

## Known residuals → see `ft_docs/LIMITS.md`

1. **VM map-key collapse quirk** `{1:true}` / `{1:1.0}` (Python `dict` insertion); lookup is `ft_eq`-strict. Not fixed. (L1)
2. **`JsonP("2.0")`** float-form display vs JSON expectations differ. (L5)
3. **C builtin subset** — 12 VM-only builtins refused at compile time (`C_LIMITS.md`). (L6) — *归档后已修（1.4.6 起 142/142），见 `LIMITS.md` L6 **FIXED**。*
4. JS float boxing (242) + JS map-key folding (157) open. (L2, L3) — *归档后已修，见 `LIMITS.md` L2/L3 **FIXED**。*
5. **L7 policy (pinned, not fixed):** missing `d[k]` is a VM error; JS currently diverges.
   Generators must use `G(d,k,default)`. Unification is out of scope for 1.3.x.
   — *归档后 VM/JS 已一致（均抛 `key not found`），现状见 `LIMITS.md` L7。*
6. ~~Parser: map literal before a `{` block mis-parses~~ — **FIXED (L8 / F3).** ✅

## Links

- Release notes · `RELEASE_1_3_1.md` · `RELEASE_1_3.md` · `CHANGELOG.md`
- Limits · `LIMITS.md` · `NUMPOLICY.md` · `C_LIMITS.md` · `PITFALLS.md`
- Spec · `SPEC.md` · `SPEC_CARD.md` · `AGENT_CARD.md` · `PROMPT.md`
- Roadmap · `ROADMAP30_M.md` (P1–P2 done)
- Fuzz · `ft_bench/fuzz_small.py` · `ft_bench/fuzz_report.md`
- Rebuild · `python ft_bench/build_dist.py` · `python ft_bench/build_portable.py`
