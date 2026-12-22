# Roadmap · 路线图

Public status for **FT 1.4.7** (2026-12-22). Internal planning lives in `ft_docs/ROADMAP30_*.md`.
1.4.7（2026-12-22）公开状态。内部批次表见 `ft_docs/ROADMAP30_*.md`。

## Done · 已完成

| Area | Shipped |
|---|---|
| **Language** | Glyph surface `F R V T ~ ? :`, records, lambdas, collections, `break/continue`, `Guard`, Result API |
| **Toolchain** | `run` `check` `fmt` `build` `buildc` `buildw` `buildx` `nativevm` `native` `repl` `debug` `lsp` `test` `pkg` `doctor` `doc` |
| **Backends** | Python stack VM · standalone **JS** · **native C99** (builtins **137/137** vs VM) · freestanding **WASM** (9 cookbook programs) |
| **JS ↔ VM 语义对齐** | map 键端到端类型严格（`FT_map`→`new Map` + `ft_eq` 查找，`{1:0}` ≢ `{"1":0}`，缺键抛 `key not found`）· float 装箱 `Y(2.0)=="f"`（`FT_fl` + `JsonP` `FT_jpre`）——31 例探针 0 分歧，`test_semdec_j1`/`test_floatbox` 固化（was items 157/242, LIMITS L2/L3/L7） |
| **Native VM** | `ft_native/ftvm.c` — `fib(22)` ~7 ms vs ~45 ms on the Python VM |
| **Concurrency** | `Go/Wait/Sleep`, `Chan/Put/Take`, `Par` on real OS threads (native ftvm **and** `ft buildc`) |
| **Generation eval** | generate→lint→grade→repair 流水线 · multimodel **30 题** · 多厂商评测（DeepSeek / 豆包 / ark N=20）e2e repair **30/30** |
| **Install** | Scoop (`ft-scoop`) · Homebrew (`homebrew-ft`) · zipapp; release tags auto-bump both taps |
| **Examples** | 5 CLI forms (`todo` `inv` `notes` `logs` `wc`) · 91 runnable samples (cookbook 43 + golden 30 + root 13 + cli 5) |
| **Quality** | 1000+ tests · acceptance2 **59/59** · `run_all_evals` **97/97** · fuzz (0 crashes) · golden 30/30 |
| **Ecosystem gates** | E1–E10 green ([ft_docs/ACCEPTANCE_ECOSYSTEM.md](../ft_docs/ACCEPTANCE_ECOSYSTEM.md)) |
| **Docs / site** | 8-lesson tutorial · API + Py/JS→FT migrate pages · AGENT_CARD · SHOWCASE · ADOPTION · blog · **`ft doc`** API 文档生成（MD/HTML，E202 可见性边界） |
| **Packages** | 8 installable sample packages (`math` `text` `jsonx` `stat` `timefmt` `path` `rand` `listx`) |
| **CI matrix** | Live on Win/Linux/macOS (`.github/workflows/ci.yml`: `unit-windows`/`unit-macos`/ubuntu `acceptance` run `acceptance2`, plus `pages` deploy) |
| **Performance** | VM hot-path rounds (fib22 ~45 ms in-process) · documented **C `O2` release path** — `ft native`/`buildx` default O2, `buildc` manual O2 commands in [TOOLCHAIN](../ft_docs/TOOLCHAIN.md#发布构建o2-release-path), locked by `test_release_o2_flags` |

## Next · 下一步

| Priority | Item |
|---|---|
| **P1** | Stronger gradual type checker (catch real type errors without changing runtime semantics) |

Non-goals for now: macros/metaprogramming, BigInt in the VM, JIT (prefer the C backend / `nativevm` path).

Contributions welcome — gate before PR: `python ft_bench/acceptance2.py` green
([ft_docs/CONTRIBUTING.md](../ft_docs/CONTRIBUTING.md)).
