# FT 语言

[![CI](https://github.com/mfangtao/ft-lang/actions/workflows/ci.yml/badge.svg)](https://github.com/mfangtao/ft-lang/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-1.4.0-blue.svg)](CHANGELOG.md)
[![Docs](https://img.shields.io/badge/docs-github%20pages-blueviolet)](https://mfangtao.github.io/ft-lang/)
[![English](https://img.shields.io/badge/README-English-blue)](README.en.md)

**FT**（Fluent Tokens）是一门**为 AI 读写优化**、并已达到**可正式用于开发工作**的编程语言：脚本、工具程序、中等规模业务逻辑。

- 抽象符号表面（`F R V T ~ ? :`），面向 Token 经济
- 自研栈式 VM + **独立 JS** + **原生 C99/MSVC** 三后端
- 标准库（排序/过滤/字符串/数学/CLI）、`ft check`、`ft fmt`、`line:col` 诊断
- LSP / REPL / 包管理 / 并发 / Result API
- 1.4.3/1.4.4 原生并发：`Go/Wait/Sleep`、`Chan/Put/Take`、`Par` 在 native ftvm 与 `ft buildc` 均为真 OS 线程
- 生态门禁 E1–E10 全绿（[ft_docs/ACCEPTANCE_ECOSYSTEM.md](ft_docs/ACCEPTANCE_ECOSYSTEM.md)）

## 安装

### Windows（Scoop）

```powershell
scoop bucket add ft https://github.com/mfangtao/ft-scoop
scoop install ft-lang
ft --help
# 或直接：
scoop install https://github.com/mfangtao/ft-scoop
```

### macOS（Homebrew）

```bash
brew tap mfangtao/ft
brew install ft-lang
ft --help
```

备用（zipapp）：

```bash
curl -L -o ft.pyz https://github.com/mfangtao/ft-lang/releases/download/v1.4.0/ft.pyz
python3 ft.pyz run ft_examples/hello.ft
```

### Linux

```bash
git clone https://github.com/mfangtao/ft-lang.git
cd ft-lang
python3 -m ft run ft_examples/hello.ft
python3 -m ft buildw ft_examples/wasm_fib.ft -o out/fib.wasm
```

### 发布自动化（Scoop / Homebrew tap）

发布新的 GitHub Release（tag `v*`）后，[`.github/workflows/bump-taps.yml`](.github/workflows/bump-taps.yml) 会运行 [`scripts/bump_taps.py`](scripts/bump_taps.py)，自动更新 [ft-scoop](https://github.com/mfangtao/ft-scoop) 与 [homebrew-ft](https://github.com/mfangtao/homebrew-ft) 中的版本、下载地址与 sha256，并提交推送。

> **需要配置 secret `TAP_TOKEN`**：默认的 `GITHUB_TOKEN` 只能操作本仓库，无法推送到 tap 仓库。请在 Settings → Secrets and variables → Actions 添加一个对两个 tap 仓库有 `contents: write` 权限的 PAT，命名为 `TAP_TOKEN`；未配置时工作流只警告并跳过，不会报错。

手动更新（不依赖 Actions）：

```bash
python scripts/bump_taps.py v1.4.1   # 更新本地 ../ft-scoop 与 ../homebrew-ft 并提交
git -C ../ft-scoop push && git -C ../homebrew-ft push
```

## 5 分钟上手

无需安装任何依赖（有 Python 3 即可）：

```bash
# 1. 运行 hello
python -m ft run ft_examples/hello.ft          # → hi

# 2. 跑一个 cookbook 示例
python -m ft run ft_docs/cookbook/01_hello.ft

# 3. 静态检查
python -m ft check ft_examples/hello.ft        # → ok

# 4. 格式化（打印规范化源码）
python -m ft fmt ft_examples/hello.ft

# 5. 编译为独立 JS（可 node 运行）
python -m ft build ft_examples/hello.ft        # → ft_examples/hello.js

# 6. 编译为原生 exe 并运行（需 gcc/clang/MSVC 之一）
python -m ft native ft_examples/hello.ft
```

更多可运行示例见 [ft_docs/cookbook/](ft_docs/cookbook/)（30 个）；
8 课入门教程见 [docs/tutorial/](docs/tutorial/)（含示例项目 [examples/wordtool/](examples/wordtool/)、[examples/logtool/](examples/logtool/)、[examples/csvq/](examples/csvq/)、[examples/mdstats/](examples/mdstats/)）；
亮点与示例应用见 [docs/SHOWCASE.md](docs/SHOWCASE.md)；
采用案例与可复制片段见 [docs/ADOPTION.md](docs/ADOPTION.md)；
博客：[FT 1.4: a language shaped for AI](docs/blog/2026-12-ft-1.4.md)、
[FT 1.4.2: 原生 C VM（ftvm）](docs/blog/2026-12-ft-1.4.2.md)；
把 [ft_docs/AGENT_CARD.md](ft_docs/AGENT_CARD.md) 交给 LLM 即可生成正确的 FT。

## 实测结果（6 个等价算法）

| 语言 | Tokens | 相对 FT |
|---|---:|---:|
| **FT** | **293** | 1.00x |
| JavaScript | 305 | 1.04x |
| Lua | 338 | 1.15x |
| Python | 377 | 1.29x |
| S-expr | 410 | 1.40x |

生成实测（22 题一次写成）：FT/Python/JS 语义首稿均可 100% 归因通过（FT 曾有 1 次解释器 `&&` bug，已修）。**字符** FT 1751 vs JS 2329 / Py 2387（省约 34%）；**o200k Token** 三者接近（879–900）。详见 [ft_bench/gen_report.md](ft_bench/gen_report.md)。

## 30 秒看懂 FT

```text
F fib(n)=n<2?n:fib(n-1)+fib(n-2)     # 函数 = 表达式；三元 ?: 
F sum(xs){t=0 V x xs{t=t+x} t}       # V = 遍历；末表达式返回
F main(){O(fib(20))}                 # O = 输出
```

```text
R Pt{x,y}                            # 记录
p=Pt{x:3,y:4}
T p.x>2{O("big")}                    # T = if；~ = while
d[w]=G(d,w,0)+1                      # G = get；下标赋值
add=(a,b)=>a+b                       # lambda
```

## 运行

```bash
python -m ft ft_examples/fib.ft
python -m ft build ft_examples/fib.ft   # → 独立 JS，可 node 运行
python -m ft check ft_examples/fib.ft
python -m ft_tests.test_ft
python -m ft_tests.test_ft_extra
python ft_bench/snippets.py && node ft_bench/count.mjs
python ft_bench/run_gen.py && node ft_bench/count_gen.mjs
```

工具链详见 [ft_docs/TOOLCHAIN.md](ft_docs/TOOLCHAIN.md)；生成质量实测见 [ft_bench/gen_report.md](ft_bench/gen_report.md)。

## Native C VM（原生 C 虚拟机）

`buildx` 把 FT 字节码嵌入 C 数据，与 `ft_native/ftvm.c` 链接成原生 exe（需 MSVC/gcc/clang）；
`nativevm` 一步构建到临时目录并直接运行：

```bash
python -m ft buildx ft_examples/fib.ft -o prog     # → prog.exe（+ prog.bc.c）
python -m ft nativevm ft_examples/fib.ft           # 构建到临时目录并运行
```

| 程序 | Python 栈 VM | native ftvm |
|---|---:|---:|
| `fib(22)` | ~380 ms | **~10 ms** |

语义与 `ft/vm.py` 一致（floor 除法、Python `%`、类型严格 `==`）；
详见 [ft_docs/NATIVE_VM.md](ft_docs/NATIVE_VM.md)，源码在 [ft_native/](ft_native/)。

## 目录

| 路径 | 内容 |
|---|---|
| `ft/` | 解释器：lexer / parser / compiler / stack VM / checker / JS codegen / sigla |
| `ft_native/` | 原生 C VM（ftvm.c/ftvm.h，`buildx`/`nativevm` 后端） |
| `ft_examples/` | 可运行示例 |
| `ft_tests/` | 测试 |
| `ft_bench/` | Token 与生成实测 |
| `ft_docs/` | 规范、设计、符号文、工具链 |
| `mint/` | 早期实验（已由 FT 取代） |

## 为什么是这些符号

| 符号 | 含义 | 原因 |
|---|---|---|
| `F` | 定义函数 | 1 token，区别于 `fun/def` |
| `R` | 记录 | Record |
| `V` | 遍历 | Vector walk |
| `T` | if 语句 | 与三元 `?` 分离，避免歧义 |
| `~` | while | 循环闭环 |
| `c?a:b` | 三元 | 最便宜的分支（3 tokens） |
| `O G P C Sp` | 内置 | 输出/取/压/连接/切分 |

细节见 [ft_docs/SPEC.md](ft_docs/SPEC.md)、[ft_docs/DESIGN.md](ft_docs/DESIGN.md)、[ft_docs/SIGLA.md](ft_docs/SIGLA.md)。

## 交给 AI 的生成约定

1. 优先 `F name(args)=expr` 单表达式形式  
2. 分支用 `?:`，语句分支才用 `T cond{...}`  
3. 不用 `return` / `let` / `def` / `if`  
4. 输出用 `O`，取值用 `G`  
5. 名字避开 `f` 开头且紧跟 `(`（易被 BPE 切开）  
6. 不写注释和空行  
