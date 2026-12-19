# FT Language

[![CI](https://github.com/mfangtao/ft-lang/actions/workflows/ci.yml/badge.svg)](https://github.com/mfangtao/ft-lang/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-1.4.0-blue.svg)](CHANGELOG.md)
[![Docs](https://img.shields.io/badge/docs-github%20pages-blueviolet)](https://mfangtao.github.io/ft-lang/)
[![中文](https://img.shields.io/badge/README-中文-red)](README.md)

**FT** (Fluent Tokens) is a programming language optimized for **AI read/write**: token-efficient surface syntax, production tooling (VM / JS / native C / WASM path), and an agent-oriented generation pipeline.

- Compact glyph surface (`F R V T ~ ? :`) aimed at LLM token economy
- Custom stack VM + standalone **JS** + **native C99/MSVC** backends
- Stdlib (sort/map/filter, files, JSON, time, CLI), `ft check`, `ft fmt`, `line:col` diagnostics
- LSP, REPL, package manager, concurrency (`Go`/`Wait`/`Chan`), Result API
- 1.4.3/1.4.4 native concurrency: `Go/Wait/Sleep`, `Chan/Put/Take`, `Par` run on real OS threads on native ftvm and `ft buildc`
- Ecosystem gates E1–E10 green (see [ft_docs/ACCEPTANCE_ECOSYSTEM.md](ft_docs/ACCEPTANCE_ECOSYSTEM.md))

## Install

### Windows (Scoop)

```powershell
scoop bucket add ft https://github.com/mfangtao/ft-scoop
scoop install ft-lang
ft --help
```

### macOS (Homebrew)

```bash
brew tap mfangtao/ft
brew install ft-lang
ft --help
```

### Any platform (Python 3 zipapp)

```bash
curl -L -o ft.pyz https://github.com/mfangtao/ft-lang/releases/download/v1.4.0/ft.pyz
python3 ft.pyz run ft_examples/hello.ft
```

Optional (native binary backend):

```bash
# Xcode CLT provides clang; MSVC on Windows; gcc on Linux
python3 -m ft native ft_examples/hello.ft
```

### Linux

```bash
git clone https://github.com/mfangtao/ft-lang.git
cd ft-lang
python3 -m ft run ft_examples/hello.ft
# WASM freestanding (clang) or JS fallback:
python3 -m ft buildw ft_examples/wasm_fib.ft -o out/fib.wasm
```

### Release automation (Scoop / Homebrew taps)

When a new GitHub Release (tag `v*`) is published, [`.github/workflows/bump-taps.yml`](.github/workflows/bump-taps.yml) runs [`scripts/bump_taps.py`](scripts/bump_taps.py) to update the version, download URL and sha256 in [ft-scoop](https://github.com/mfangtao/ft-scoop) and [homebrew-ft](https://github.com/mfangtao/homebrew-ft), then commits and pushes both taps.

> **Secret `TAP_TOKEN` is required**: the default `GITHUB_TOKEN` can only touch this repo and cannot push to the tap repos. Add a PAT with `contents: write` on both taps as the `TAP_TOKEN` secret (Settings → Secrets and variables → Actions). Without it the workflow warns and skips instead of failing.

Manual update (no Actions needed):

```bash
python scripts/bump_taps.py v1.4.1   # updates local ../ft-scoop and ../homebrew-ft and commits
git -C ../ft-scoop push && git -C ../homebrew-ft push
```

## Quick start (5 minutes)

```bash
python -m ft run ft_examples/hello.ft      # → hi
python -m ft check ft_examples/hello.ft    # → ok
python -m ft fmt ft_examples/hello.ft
python -m ft build ft_examples/hello.ft    # → hello.js (node)
python -m ft native ft_examples/hello.ft   # → exe (if C compiler)
python -m ft repl
python -m ft doctor
```

Examples: [ft_docs/cookbook/](ft_docs/cookbook/) (40).
Tutorial: [docs/tutorial/](docs/tutorial/) (8 lessons + the [examples/wordtool/](examples/wordtool/), [examples/logtool/](examples/logtool/), [examples/csvq/](examples/csvq/) and [examples/mdstats/](examples/mdstats/) sample apps).
Showcase: [docs/SHOWCASE.md](docs/SHOWCASE.md).
Adoption use cases: [docs/ADOPTION.md](docs/ADOPTION.md).
Blog: [FT 1.4 — a language shaped for AI](docs/blog/2026-12-ft-1.4.md),
[FT 1.4.2 — native C VM (ftvm)](docs/blog/2026-12-ft-1.4.2.md).
Give [ft_docs/AGENT_CARD.md](ft_docs/AGENT_CARD.md) to an LLM to generate FT.

## 30-second syntax

```text
F fib(n)=n<2?n:fib(n-1)+fib(n-2)     # function = expression; ternary ?:
F sum(xs){t=0 V x xs{t=t+x} t}       # V = foreach; tail expr returns
F main(){O(fib(20))}                 # O = print

R Pt{x,y}                            # record
T p.x>2{O("big")}                    # T = if; ~ = while
d[w]=G(d,w,0)+1                      # G = get
add=(a,b)=>a+b                       # lambda
```

## Token benchmarks (measured, o200k)

| Lang | tokens (6 algos) | vs FT |
|---|---:|---:|
| **FT** | **293** | 1.00x |
| JavaScript | 305 | 1.04x |
| Python | 377 | 1.29x |

Medium programs: FT often 0.6–0.85× Python on tokens/chars. Details: [ft_bench/](ft_bench/).

## Native C VM

`buildx` embeds FT bytecode as C data and links it with `ft_native/ftvm.c` into a
native exe (MSVC / gcc / clang); `nativevm` builds to a temp dir and runs it:

```bash
python -m ft buildx ft_examples/fib.ft -o prog     # → prog.exe (+ prog.bc.c)
python -m ft nativevm ft_examples/fib.ft           # build to temp and run
```

| program | Python stack VM | native ftvm |
|---|---:|---:|
| `fib(22)` | ~380 ms | **~10 ms** |

Semantics match `ft/vm.py` (floor div, Python `%`, type-strict `==`).
Details: [ft_docs/NATIVE_VM.md](ft_docs/NATIVE_VM.md); sources in [ft_native/](ft_native/).

## Toolchain

```bash
python -m ft run|check|fmt|build|buildc|buildw|buildx|nativevm|native|repl|lsp|test|gen|stats|doctor|pkg|translate
```

See [ft_docs/TOOLCHAIN.md](ft_docs/TOOLCHAIN.md) and [docs site](https://mfangtao.github.io/ft-lang/).

## License

MIT — see [LICENSE](LICENSE).
