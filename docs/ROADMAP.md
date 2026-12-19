# Roadmap · 路线图

Public status for **FT 1.4.6** (2026-12-19). Internal planning lives in `ft_docs/ROADMAP30_*.md`.
1.4.6（2026-12-19）公开状态。内部批次表见 `ft_docs/ROADMAP30_*.md`。

## Done · 已完成

| Area | Shipped |
|---|---|
| **Language** | Glyph surface `F R V T ~ ? :`, records, lambdas, collections, `break/continue`, `Guard`, Result API |
| **Toolchain** | `run` `check` `fmt` `build` `buildc` `buildw` `buildx` `nativevm` `native` `repl` `lsp` `test` `pkg` `doctor` |
| **Backends** | Python stack VM · standalone **JS** · **native C99** (builtins **137/137** vs VM) · freestanding **WASM** (9 cookbook programs) |
| **Native VM** | `ft_native/ftvm.c` — `fib(22)` ~10 ms vs ~380 ms on the Python VM |
| **Concurrency** | `Go/Wait/Sleep`, `Chan/Put/Take`, `Par` on real OS threads (native ftvm **and** `ft buildc`) |
| **Install** | Scoop (`ft-scoop`) · Homebrew (`homebrew-ft`) · zipapp; release tags auto-bump both taps |
| **Examples** | 4 apps: `wordtool` `logtool` `csvq` `mdstats` · 82 runnable samples (cookbook 40 + golden 30 + root 12) |
| **Quality** | 1000+ tests · acceptance2 **46/46** · `run_all_evals` **97/97** · fuzz (0 crashes) · golden 30/30 |
| **Ecosystem gates** | E1–E10 green ([ft_docs/ACCEPTANCE_ECOSYSTEM.md](../ft_docs/ACCEPTANCE_ECOSYSTEM.md)) |
| **Docs / site** | 8-lesson tutorial · API + Py/JS→FT migrate pages · AGENT_CARD · SHOWCASE · ADOPTION · blog |

## Next · 下一步

| Priority | Item |
|---|---|
| **P0** | Unify JS numeric boxing (`Y(2.0)=="f"`) and map-key folding (`{1:0}` ≡ `{"1":0}`) with the VM/C reference |
| **P0** | Blind multi-vendor generation eval (current multimodel pack is self-eval 10/10) |
| **P1** | Stronger gradual type checker (catch real type errors without changing runtime semantics) |
| **P1** | Module visibility / export rules + `ft doc` package docs |
| **P1** | Performance: VM hot-path work and a documented C `O2` release path |
| **P2** | More installable sample packages (`ft pkg`) |
| **P2** | CI matrix live on Win/Linux/macOS (local Win fully verified today; CI documented in `ft_docs/CI.md`) |
| **P2** | `ft debug` breakpoints / stepping (or a pinned design note) |

Non-goals for now: macros/metaprogramming, BigInt in the VM, JIT (prefer the C backend / `nativevm` path).

Contributions welcome — gate before PR: `python ft_bench/acceptance2.py` green
([ft_docs/CONTRIBUTING.md](../ft_docs/CONTRIBUTING.md)).
