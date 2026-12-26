# FT 已知边界 / Known Limits (consolidated)

One page of residuals a developer must know. Cross-links: `NUMPOLICY.md`,
`C_LIMITS.md`, `PITFALLS.md`, `RELEASE_1_3.md`, `ft_bench/fuzz_report.md`,
`ft_bench/MED_INDEX.md`, `ARCHIVE_V6.md`.
Nothing here is a crash — every item is either a documented semantic choice or a
clean `FTError` / divergence between backends.

## Example inventory

| 目录 | 个数 | 内容 |
|---|---:|---|
| `ft_docs/cookbook/` | **43** | 01–43 教程式小例（31–34 并发；41–43 CLI/JSON 模式） |
| `ft_examples/` | **13** | 根目录示例程序（hello/fib/lib/mod 等） |
| `ft_examples/cli/` | **5** | 真实 CLI 形态（todo/inv/notes/logs/wc，各有契约测试） |
| `ft_examples/golden/` | **30** | 黄金样例 g01–g30 + `.expected`（`python ft_bench/run_golden.py` 30/30） |
| （合计可跑） | **91** | 另有 `golden/inc/` 2 个被 `I "…"` 导入的辅助库，不计数 |

## Numeric / type

| # | Limit | Detail | Where |
|---|---|---|---|
| L1 | VM map-literal key collapse | `{1:true}` and `{1:1.0}` can collapse at insertion (Python `dict` storage). Runtime **lookup** stays `ft_eq`-strict. Not fixed. | NUMPOLICY, PITFALLS #65 |
| L2 | ~~JS map-literal key folding~~ **FIXED** | `FT_map` lands `new Map()` end-to-end; lookup/set/del go through `ft_eq` `FT_mlookup`, so `{1:0}` ≢ `{"1":0}` and miss throws `index get: key not found` — same as VM. Locked by `test_semdec_j1` + 31-case parity probe (2026-12-22). Was item 157. | C_LIMITS §2 |
| L3 | ~~JS float boxing~~ **FIXED** | `Y(2.0)=="f"` end-to-end on JS via `FT_fl` (literals, arith, `Fv`, `JsonP` incl. `NaN`/`Infinity` via `FT_jpre`/`FT_jfix`). Locked by `test_floatbox` (24/24). Was item 242. | NUMPOLICY, PITFALLS #70 |
| L4 | int64 bound | VM ints are unbounded; C is `int64`. Portable max `2^63-1`. | SPEC §5 |
| L5 | `JsonP("2.0")` float form | JSON float parse/format of `2.0` differs from FT float display (integral floats print without `.0`). Keep JSON and display expectations separate. | NUMPOLICY |

## Backend coverage

| # | Limit | Detail | Where |
|---|---|---|---|
| L6 | ~~C builtin subset~~ **FIXED (1.4.6)** | C backend covers **142/142** VM builtins (file/text/JSON/time/glob/concurrency/log complete). The compile-time gate remains: a *future* VM builtin not yet in C makes `ft buildc`/`ft native` **refuse at compile time** (never silent `env_get`). Locked by `test_c_codegen` (`no_longer_unsupported` trio). | C_LIMITS §1 |
| L7 | `d[k]` missing key (**policy pinned**) | **Policy:** `d[k]` on a missing key is a hard runtime error (`index get: key not found`; list OOB → `out of range`) and is **not** the defaulting read. **VM and JS both throw** (JS since Policy A / item 214 — no divergence; probe-verified 2026-12-22). **Required style:** use `G(d,k,default)` for any lookup that may miss; use `d[k]` only when the key is guaranteed present. Presence test: `H(d,k)`. | C_LIMITS §3, AGENT_CARD, NUMPOLICY |

## Parser

| # | Limit | Detail | Where |
|---|---|---|---|
| L8 | ~~Map literal before a `{` block~~ | **FIXED (see F3).** Rule now: `{` in expression-start position is always a map literal (self-delimiting, never swallows a trailing `{ body }`); the `no_record` gate covers only `Name{…}` record literals in T/V/~/F headers. `T G({"a":1},"a",0)>0{…}:{…}`, `V x [{"a":1}]{…}`, `F main(){O(G({"a":1},"a",0)) T 1{O(1)}}` all parse+run (`ft_tests/test_parse_maps.py`). | found by `fuzz_small` |

## Fixed this session (were crashes → now clean `FTError`)

| # | Was | Now |
|---|---|---|
| F1 | `x % 0` leaked raw `ZeroDivisionError` | raises `FTError("mod0")`, matching `/`→`div0` (`ft/vm.py` `binop`) |
| F2 | cross-type compare `"a"<1` leaked raw `TypeError` | raises `FTError("cannot compare …")` (`ft/vm.py` `binop`); **JS/C/native now raise too** — JS `FT_cmp3` / C `v_cmp3` / native `cmp_values` mirror the VM matrix (num/bool, str/str, list/list lexicographic with **equality-first elements** — equal map/record/null elements inside a list compare without ordering, as Python tests `==` before `<`; everything else errors), locked by `ft_tests/test_props_backends.py` + diff `listcmp` |
| F3 | L8: map literal before a `{` block mis-parsed | `ft/parser.py` `parse_primary`: bare `{k:v,…}` is a map literal in **all** expression positions (`no_record` no longer blocks it); `no_record` still gates only `Name{…}` record literals so `T x{…}` stays "name + block". Tests: `ft_tests/test_parse_maps.py` (20 cases). |

These two fixes are why `ft_bench/fuzz_small.py` reports **0 crashes** (all
failures are clean `FTError`).
