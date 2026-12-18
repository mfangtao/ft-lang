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
- Ecosystem gates E1–E10 green (see [ft_docs/ACCEPTANCE_ECOSYSTEM.md](ft_docs/ACCEPTANCE_ECOSYSTEM.md))

## Install

### Windows (Scoop)

```powershell
# Portable zip from Releases
# https://github.com/mfangtao/ft-lang/releases
scoop bucket add ft https://github.com/mfangtao/ft-lang
scoop install ft-lang
# or one-shot without bucket:
scoop install https://github.com/mfangtao/ft-lang/releases/download/v1.4.0/ft-portable.zip
```

Minimal path (Python 3 only):

```powershell
git clone https://github.com/mfangtao/ft-lang.git
cd ft-lang
python -m ft --help
# or zipapp:
python ft.pyz run ft_examples/hello.ft
```

### macOS (Homebrew)

```bash
# Until a tap formula is published, use the zipapp (needs python3)
brew install python
curl -L -o ft.pyz https://github.com/mfangtao/ft-lang/releases/download/v1.4.0/ft.pyz
python3 ft.pyz run ft_examples/hello.ft

# Or clone
git clone https://github.com/mfangtao/ft-lang.git
cd ft-lang
python3 -m ft run ft_examples/hello.ft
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

## Toolchain

```bash
python -m ft run|check|fmt|build|buildc|buildw|native|repl|lsp|test|gen|stats|doctor|pkg|translate
```

See [ft_docs/TOOLCHAIN.md](ft_docs/TOOLCHAIN.md) and [docs site](https://mfangtao.github.io/ft-lang/).

## License

MIT — see [LICENSE](LICENSE).
