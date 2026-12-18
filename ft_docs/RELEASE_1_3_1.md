# FT 1.3.1 — Developer Release Notes (one page)

**Date:** 2026-12-18 · **Version:** `ft/version.py` = `1.3.1` · **Gate:** `python ft_bench/acceptance2.py` = **26/26**

## What's in 1.3.1

| Area | Change |
|---|---|
| Language | `for i in 0..n` sugar → `V i Rg(n)`; `for i in a..b` → `V i Rg(a,b)`; `for x in xs` → `V x xs` |
| Language | `Or(a,b)` null-based default: `a` if `a` is not `null`, else `b` (not truthy) |
| Tooling | `ft fmt --diff` — unified diff on stdout, exit 1 if dirty, exit 0 if clean |
| Policy | **L7 pinned** — missing `d[k]` is a VM error; use `G(d,k,default)`. JS divergence documented, not papered over |
| Policy | **L8 FIXED** — map literal before `{` block parses (F3); release-pinned |
| Release | CHANGELOG 1.3.1 · ACCEPTANCE_V5 · AGENT_CARD + site synced · zipapp/portable rebuilt |

## Sugar semantics (short)

```text
for i in 0..4 { … }     # == V i Rg(4) { … }
for i in 2..5 { … }     # == V i Rg(2,5) { … }
Or(a,b)                 # a if a != null else b   (Or(0,5)=0, Or(false,5)=false)
ft fmt --diff file.ft   # unified diff; exit 1 if dirty
```

`fmt` prints the canonical `V` form. `..` is a real token (never folds into a float).

## Backends

- **VM / JS / C** — `Or` on all three; `for`-range desugars before codegen so every backend sees `Rg`.
- C still refuses the 12 VM-only builtins at compile time (`C_LIMITS.md`).

## Tests

```text
python -m pytest ft_tests/test_sugar_131.py -q   # 22/22
python ft_bench/acceptance2.py                   # 26/26
```

## Known residuals (do not regress)

1. JS float boxing (242) + JS map-key folding (157) still open.
2. VM map-key collapse `{1:true}` / `{1:1.0}` at literal insertion (PITFALLS #65).
3. **L7 policy:** `d[k]` missing key is a VM hard error; generators must use `G(d,k,default)`.

## Rebuild

```text
python ft_bench/build_dist.py        # ft/dist/ft.pyz
python ft_bench/build_portable.py    # dist/ft-portable.zip
```
