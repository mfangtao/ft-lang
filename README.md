# FT 语言

[![CI](https://github.com/mfangtao/ft-lang/actions/workflows/ci.yml/badge.svg)](https://github.com/mfangtao/ft-lang/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-1.4.7-blue.svg)](CHANGELOG.md)
[![Docs](https://img.shields.io/badge/docs-github%20pages-blueviolet)](https://mfangtao.github.io/ft-lang/)
[![English](https://img.shields.io/badge/README-English-blue)](README.en.md)

**FT**（Fluent Tokens）是一门**为 AI 读写优化**的编程语言：脚本、工具程序、中等规模业务逻辑，可正式用于开发。

- 抽象符号表面（`F R V T ~ ? :`），面向 Token 经济
- 自研栈式 VM + **独立 JS** + **原生 C99/MSVC** 三后端（另有 freestanding **WASM**）
- 标准库、`ft check` / `ft fmt`、LSP / REPL / **VS Code 高亮** / 包管理 / **并发** / Result API
- **1.4.7**：C 后端内置 **142/142** 对齐 VM · `run_all_evals` **97/97** · acceptance2 **81/81**
- 生态门禁 E1–E10 全绿 · 站点 https://mfangtao.github.io/ft-lang/

## 安装

### Windows（Scoop）

```powershell
scoop bucket add ft https://github.com/mfangtao/ft-scoop
scoop install ft-lang
ft --help
```

### macOS（Homebrew）

```bash
brew tap mfangtao/ft
brew install ft-lang
ft --help
```

### 任意平台（zipapp）/ Linux 源码

```bash
curl -L -o ft.pyz https://github.com/mfangtao/ft-lang/releases/download/v1.4.7/ft.pyz
python3 ft.pyz run ft_examples/hello.ft

# 或：git clone https://github.com/mfangtao/ft-lang.git && cd ft-lang
python3 -m ft run ft_examples/hello.ft
```

Release tag `v*` 会自动更新 Scoop / Homebrew tap（[`scripts/bump_taps.py`](scripts/bump_taps.py)；需 secret `TAP_TOKEN`）。

## 5 分钟上手

```bash
python -m ft run ft_examples/hello.ft      # → hi
python -m ft check ft_examples/hello.ft    # → ok
python -m ft fmt ft_examples/hello.ft
python -m ft build ft_examples/hello.ft    # → 独立 JS（node）
python -m ft build --release ft_examples/hello.ft  # → hello.js + hello.c + hello.exe（O2）
python -m ft buildc ft_examples/hello.ft   # → hello.c（全量内置）
python -m ft nativevm ft_examples/hello.ft # → 经 ftvm 出原生 exe
python -m ft repl
python -m ft debug ft_examples/fib.ft -b 1 # 行级调试：断点/步进（(ft-debug) 提示符）
python -m ft cover ft_examples/fib.ft      # 行覆盖率报告（--min PCT 可作 CI 门）
python -m ft watch ft_examples/fib.ft      # 源码变更自动重跑（-i SEC 轮询间隔）
python -m ft index ft_examples --find sort  # 检索索引：摘要 + 倒排词 + 符号表（--json / -o）
python -m ft changelog --check               # 变更日志：版本列表 / --from-git 起草发行说明 / --check 发版前门禁
python -m ft completion bash                 # 打印 shell 补全脚本（bash / powershell）
```

## 1.4.7 能力一览

| 能力 | 说明 |
|---|---|
| **C 后端全内置** | `buildc` 与 VM **142/142** 对齐（文件/文本/JSON/时间/glob；`Read/Write/App/Lines/Pad/…`） |
| **原生 VM** | `buildx` / `nativevm` 把字节码链入 `ft_native/ftvm.c` — `fib(22)` **~7 ms**（Python 栈 VM ~45 ms，约 6×） |
| **并发** | `Go/Wait/Sleep`、`Chan/Put/Take`、`Par` — native ftvm 与 `ft buildc` 均为真 OS 线程 |
| **4 个示例应用** | [wordtool](examples/wordtool/) · [logtool](examples/logtool/) · [csvq](examples/csvq/) · [mdstats](examples/mdstats/) |
| **生成评测** | `run_all_evals` **97/97**；multimodel 包自评 10/10 |

### 性能：要速度就用 `buildx` / `nativevm`

默认 VM（Python 栈式字节码）适合开发迭代；**发布与热路径请走 native ftvm**——字节码链入
`ft_native/ftvm.c`，`buildx` 出独立 exe，`nativevm` 构建并直接运行：

| 运行时 | `fib(22)` | 适用 |
|---|---:|---|
| Python VM（进程内执行，含编译） | ~45 ms | 开发迭代 |
| **native ftvm**（`buildx` / `nativevm`） | **~7 ms** | **速度首选**，约 6×（sum1e5 约 12×） |

```bash
python -m ft nativevm ft_examples/fib.ft         # 构建到临时目录并运行
python -m ft buildx ft_examples/fib.ft -o prog   # → prog.exe
```

实测口径见 [docs/AUDIT.md](docs/AUDIT.md)；深度基准（fib/sum/string）见 [ft_docs/PERF.md](ft_docs/PERF.md)。

## 30 秒看懂 FT

```text
F fib(n)=n<2?n:fib(n-1)+fib(n-2)     # 函数 = 表达式；三元 ?:
F sum(xs){t=0 V x xs{t=t+x} t}       # V = 遍历；末表达式返回
F main(){O(fib(20))}                 # O = 输出

R Pt{x,y}                            # 记录
T p.x>2{O("big")}                    # T = if；~ = while
d[w]=G(d,w,0)+1                      # G = get
add=(a,b)=>a+b                       # lambda
```

Token 经济（6 等价算法，o200k）：**FT 293** · JS 305 · Lua 338 · Python 377。

## 生成流水线：5 步上手

让模型（或人 + LLM）从 prompt 产出**可验收** FT。协议细节 / 评分口径见 [docs/GEN_PIPELINE.md](docs/GEN_PIPELINE.md)。

1. **备任务** — 任务目录放 `prompt.md`（给模型的契约）+ `expected.txt`（期望 stdout）；也可直接用内置 20 题 `ft_bench/multimodel/`
2. **只给卡** — 生成输入 = `prompt.md` + [ft_docs/AGENT_CARD.md](ft_docs/AGENT_CARD.md)；**不要**把 expected / gold 给模型
3. **跑流水线** — 需 API key，一条命令走完 **generate → `lint --fix` → grade → repair**：

   ```powershell
   $env:DEEPSEEK_API_KEY = "..."   # 或 ARK_API_KEY / OPENAI_API_KEY
   python scripts/gen_pipeline.py --vendor me --model MODEL
   ```

4. **读三个数** — `first X/N → lint Y/N → after repair Z/N`（first = 首稿诚实分；after repair = 交付分；勿把 9/10 洗成 10/10）
5. **本地收尾** — `python -m ft gen .../solutions_fix/x.ft`（check → fmt → run），再 `buildx` / `nativevm` 出货

```text
prompt.md ──generate──▶ 首稿 .ft ──lint --fix──▶ 评分 ──失败?──▶ repair ──▶ 交付
                         (冻结)                  │
                                    python -m ft gen  ◀─────────────┘
```

## 文档与路线图

- 站点 https://mfangtao.github.io/ft-lang/ · 教程 [docs/tutorial/](docs/tutorial/)（8 课）
- API / 迁移：[site/api.html](site/api.html) · [site/migrate.html](site/migrate.html)
- 亮点 / 采用：[docs/SHOWCASE.md](docs/SHOWCASE.md) · [docs/ADOPTION.md](docs/ADOPTION.md)
- **真实 CLI 示例（五形态）**：[ft_examples/cli/](ft_examples/cli/)（todo · inv · notes · logs · wc）· Cookbook 配方 [ft_docs/cookbook/](ft_docs/cookbook/)
- 公开路线图（已完成 vs 下一步）：[docs/ROADMAP.md](docs/ROADMAP.md)
- 把 [ft_docs/AGENT_CARD.md](ft_docs/AGENT_CARD.md) 交给 LLM 即可生成正确的 FT
- **其它 AI / Agent 接入一页说明**（中英）：[docs/AI_ONBOARDING.md](docs/AI_ONBOARDING.md)（`ft docs --card` → 生成 → check/fmt/run → 可选 gen_pipeline）
- **官方生成协议**（generate→grade→repair）：[docs/GEN_PIPELINE.md](docs/GEN_PIPELINE.md) · 入口 [scripts/gen_pipeline.py](scripts/gen_pipeline.py)
- 第三方模型生成评测（GPT/Claude/… 一键打分）：[ft_bench/multimodel/RUNBOOK.md](ft_bench/multimodel/RUNBOOK.md)
- 工具链 [ft_docs/TOOLCHAIN.md](ft_docs/TOOLCHAIN.md) · 规范 [ft_docs/SPEC.md](ft_docs/SPEC.md) · 破坏性变更政策 [ft_docs/BREAKING.md](ft_docs/BREAKING.md) · 发布流程 [ft_docs/RELEASE_RUNBOOK.md](ft_docs/RELEASE_RUNBOOK.md)
- 编辑器支持：VS Code 扩展（语法高亮 + **内置 LSP 客户端**，开箱诊断/补全/跳转）[editors/vscode/](editors/vscode/) · Neovim/Vim 语法插件 [editors/nvim/](editors/nvim/) · Sublime Text 语法包 [editors/sublime/](editors/sublime/) · LSP [ft_docs/LSP.md](ft_docs/LSP.md)
- 性能基准 [ft_docs/PERF.md](ft_docs/PERF.md)（fib/sum/string：VM vs Node vs 原生 C）

## 参与与安全

- **贡献 / PR 清单**：[CONTRIBUTING.md](CONTRIBUTING.md)（完整语言改动 checklist 在 [ft_docs/CONTRIBUTING.md](ft_docs/CONTRIBUTING.md)）
- **报 bug / 提需求**：用 [Issue 模板](https://github.com/mfangtao/ft-lang/issues/new/choose)（bug 需 version·复现·期望·实际）
- **安全漏洞**：请勿开公开 issue，见 [SECURITY.md](SECURITY.md)
- 行为准则：[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)

## License

MIT — 见 [LICENSE](LICENSE)。
