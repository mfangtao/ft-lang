# FT Language

[![CI](https://github.com/mfangtao/ft-lang/actions/workflows/ci.yml/badge.svg)](https://github.com/mfangtao/ft-lang/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-1.4.7-blue.svg)](CHANGELOG.md)
[![Docs](https://img.shields.io/badge/docs-github%20pages-blueviolet)](https://mfangtao.github.io/ft-lang/)
[![中文](https://img.shields.io/badge/README-中文-red)](README.md)

**FT** (Fluent Tokens) is a programming language optimized for **AI read/write** — production-ready for scripts, tools, and medium-scale business logic.

- Compact glyph surface (`F R V T ~ ? :`) aimed at LLM token economy
- Stack VM + standalone **JS** + **native C99** backends (plus freestanding **WASM**)
- Stdlib, `ft check` / `ft fmt`, LSP / REPL / **VS Code highlighting** / pkg / **concurrency** / Result API
- **1.4.7**: C backend builtins **142/142** vs VM · `run_all_evals` **97/97** · acceptance2 **81/81**
- Ecosystem gates E1–E10 green · site: https://mfangtao.github.io/ft-lang/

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

### Any platform (zipapp) / Linux from source

```bash
curl -L -o ft.pyz https://github.com/mfangtao/ft-lang/releases/download/v1.4.7/ft.pyz
python3 ft.pyz run ft_examples/hello.ft

# or: git clone https://github.com/mfangtao/ft-lang.git && cd ft-lang
python3 -m ft run ft_examples/hello.ft
```

Release tags `v*` auto-bump the Scoop / Homebrew taps ([`scripts/bump_taps.py`](scripts/bump_taps.py); needs secret `TAP_TOKEN`).

## Quick start

```bash
python -m ft run ft_examples/hello.ft      # → hi
python -m ft check ft_examples/hello.ft    # → ok
python -m ft fmt ft_examples/hello.ft
python -m ft build ft_examples/hello.ft    # → standalone JS (node)
python -m ft build --release ft_examples/hello.ft  # → hello.js + hello.c + hello.exe (O2)
python -m ft buildc ft_examples/hello.ft   # → hello.c (full builtins)
python -m ft nativevm ft_examples/hello.ft # → native exe via ftvm
python -m ft repl
python -m ft debug ft_examples/fib.ft -b 1 # line debugger: breakpoints/step ((ft-debug) prompt)
python -m ft cover ft_examples/fib.ft      # line coverage report (--min PCT gates CI)
python -m ft watch ft_examples/fib.ft      # auto-rerun on source change (-i SEC poll interval)
python -m ft index ft_examples --find sort  # retrieval index: summaries + inverted terms + symbols (--json / -o)
python -m ft changelog --check               # changelog: list releases / --from-git release-notes draft / --check pre-release gate
python -m ft completion bash                 # print shell completion script (bash / powershell)
```

## 1.4.7 at a glance

| Capability | Detail |
|---|---|
| **C backend full builtins** | `buildc` matches the VM **142/142** (file/text/JSON/time/glob; `Read/Write/App/Lines/Pad/…`) |
| **Native VM** | `buildx` / `nativevm` link bytecode into `ft_native/ftvm.c` — `fib(22)` **~7 ms** vs ~45 ms on the Python stack VM (~6×) |
| **Concurrency** | `Go/Wait/Sleep`, `Chan/Put/Take`, `Par` — real OS threads on native ftvm and `ft buildc` |
| **4 example apps** | [wordtool](examples/wordtool/) · [logtool](examples/logtool/) · [csvq](examples/csvq/) · [mdstats](examples/mdstats/) |
| **Eval** | `run_all_evals` **97/97**; multimodel pack self-eval 10/10 |

### Performance: use `buildx` / `nativevm` for speed

The default VM (Python stack bytecode) is fine for development iteration;
**ship and run hot paths on native ftvm** — bytecode linked into
`ft_native/ftvm.c`, `buildx` emits a standalone exe, `nativevm` builds and runs:

| runtime | `fib(22)` | use for |
|---|---:|---|
| Python VM (in-process, compile included) | ~45 ms | development iteration |
| **native ftvm** (`buildx` / `nativevm`) | **~7 ms** | **speed path of choice**, ~6× (sum1e5 ~12×) |

```bash
python -m ft nativevm ft_examples/fib.ft         # build to temp and run
python -m ft buildx ft_examples/fib.ft -o prog   # → prog.exe
```

Measured on this machine: [docs/AUDIT.md](docs/AUDIT.md); deep benchmarks
(fib/sum/string): [ft_docs/PERF.md](ft_docs/PERF.md).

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

Token economy (6 equivalent algos, o200k): **FT 293** · JS 305 · Lua 338 · Python 377.

## Generation pipeline: 5-step start

Turn a prompt into **gradeable** FT with a model (or human + LLM). Full
protocol / scoring rules: [docs/GEN_PIPELINE.md](docs/GEN_PIPELINE.md).

1. **Task dir** — `prompt.md` (contract) + `expected.txt` (stdout oracle);
   or reuse the 20-task kit under `ft_bench/multimodel/`.
2. **Prompt surface** — model sees `prompt.md` +
   [ft_docs/AGENT_CARD.md](ft_docs/AGENT_CARD.md) **only**. Never show
   `expected.txt` / `gold.ft` during generate.
3. **One command** — needs an API key; stages are fixed
   **generate → `lint --fix` → grade → repair**:

   ```powershell
   $env:DEEPSEEK_API_KEY = "..."   # or ARK_API_KEY / OPENAI_API_KEY
   python scripts/gen_pipeline.py --vendor me --model MODEL
   ```

4. **Read three numbers** — `first X/N → lint Y/N → after repair Z/N`
   (`first` = honest first-pass; `after repair` = what you ship; never wash 9/10 into 10/10).
5. **Local handoff** — `python -m ft gen .../solutions_fix/x.ft`
   (check → fmt → run), then `buildx` / `nativevm` to ship.

```text
prompt.md ──generate──▶ first .ft ──lint --fix──▶ grade ──fail?──▶ repair ──▶ ship
                         (frozen)                   │
                                    python -m ft gen  ◀─────────────┘
```

## Docs & roadmap

- Site: https://mfangtao.github.io/ft-lang/ · tutorial [docs/tutorial/](docs/tutorial/) (8 lessons)
- API / migrate: [site/api.html](site/api.html) · [site/migrate.html](site/migrate.html)
- Showcase / adoption: [docs/SHOWCASE.md](docs/SHOWCASE.md) · [docs/ADOPTION.md](docs/ADOPTION.md)
- **Real CLI examples (five shapes)**: [ft_examples/cli/](ft_examples/cli/) (todo · inv · notes · logs · wc) · cookbook recipes [ft_docs/cookbook/](ft_docs/cookbook/)
- Public roadmap (done vs next): [docs/ROADMAP.md](docs/ROADMAP.md)
- Give [ft_docs/AGENT_CARD.md](ft_docs/AGENT_CARD.md) to an LLM to generate FT
- **One-page onboarding for other AIs / agents** (EN/中文): [docs/AI_ONBOARDING.md](docs/AI_ONBOARDING.md) (`ft docs --card` → generate → check/fmt/run → optional gen_pipeline)
- **Official generation protocol** (generate→grade→repair): [docs/GEN_PIPELINE.md](docs/GEN_PIPELINE.md) · entry [scripts/gen_pipeline.py](scripts/gen_pipeline.py)
- Score a third-party model on FT generation (GPT/Claude/…): [ft_bench/multimodel/RUNBOOK.md](ft_bench/multimodel/RUNBOOK.md)
- Full toolchain: [ft_docs/TOOLCHAIN.md](ft_docs/TOOLCHAIN.md) · spec: [ft_docs/SPEC.md](ft_docs/SPEC.md) · breaking-change policy: [ft_docs/BREAKING.md](ft_docs/BREAKING.md) · release runbook: [ft_docs/RELEASE_RUNBOOK.md](ft_docs/RELEASE_RUNBOOK.md)
- Editor support: VS Code extension (syntax highlighting + **built-in LSP client**, diagnostics/completion/jump out of the box) [editors/vscode/](editors/vscode/) · Neovim/Vim syntax plugin [editors/nvim/](editors/nvim/) · Sublime Text syntax package [editors/sublime/](editors/sublime/) · LSP [ft_docs/LSP.md](ft_docs/LSP.md)
- Performance benchmarks: [ft_docs/PERF.md](ft_docs/PERF.md) (fib/sum/string: VM vs Node vs native C)

## Contributing & security

- **Contributing / PR checklist**: [CONTRIBUTING.md](CONTRIBUTING.md) (full language-change checklist in [ft_docs/CONTRIBUTING.md](ft_docs/CONTRIBUTING.md))
- **Bugs / features**: use the [issue templates](https://github.com/mfangtao/ft-lang/issues/new/choose)
- **Security vulnerabilities**: do not open a public issue — see [SECURITY.md](SECURITY.md)
- Code of conduct: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)

## License

MIT — see [LICENSE](LICENSE).
