# FT Showcase

**FT**（Fluent Tokens）是一门为 AI 读写优化、可正式用于开发工作的编程语言：脚本、工具程序、中等规模业务逻辑。
**FT** (Fluent Tokens) is a programming language optimized for AI read/write — production-ready for scripts, tools, and medium-scale business logic.

- 抽象符号表面（`F R V T ~ ? :`），Token 经济实测领先 / compact glyph surface, measured token economy
- 自研栈式 VM + 独立 JS + 原生 C99/MSVC 三后端 / stack VM + standalone JS + native C backends
- 标准库、`ft check`、`ft fmt`、LSP / REPL / 包管理 / 并发 / Result API
- 生态门禁 E1–E10 全绿 / ecosystem gates E1–E10 green

## 亮点数字 / Highlights

| 项目 | 数据 |
|---|---|
| Token 经济（6 等价算法） | **FT 293** vs JS 305 / Lua 338 / Python 377 |
| 原生 ftvm `fib(22)` | **~10 ms**（Python VM ~171 ms，约 17×） |
| 生成实测（22 题） | 一次写成语义 100% 归因通过；字符省约 34% |
| 并发（1.4.3/1.4.4） | `Go/Wait/Sleep`、`Chan/Put/Take`、`Par` 在 native ftvm 与 `ft buildc` 均为**真 OS 线程** |

### 要速度：`buildx` / `nativevm` / Speed path

默认 Python VM 适合开发迭代；发布/热路径请走 **native ftvm**（字节码链入 `ft_native/ftvm.c`）。
The default Python VM is fine for iteration; ship on **native ftvm** for speed.

| 运行时 / runtime | `fib(22)` | 用途 / use for |
|---|---:|---|
| Python VM（`ft run`） | ~171 ms | 开发迭代（含编译）/ iteration |
| **native ftvm**（`buildx`/`nativevm`） | **~10 ms** | **速度首选**（约 17×）/ shipped speed |

```bash
python -m ft nativevm ft_examples/fib.ft         # build to temp and run
python -m ft buildx ft_examples/fib.ft -o prog   # → prog.exe
```

基准 / benchmarks: [ft_docs/PERF.md](../ft_docs/PERF.md) · [docs/AUDIT.md](AUDIT.md)

## 可运行示例应用 / Runnable example apps

四个完整 CLI，均含测试与 README（CN/EN），`ft test` 一键跑通：
Four complete CLIs, each with tests and a CN/EN README, all green under `ft test`:

### [examples/csvq/](../examples/csvq/) — CSV 查询工具 / CSV query

过滤（`col op value`）、列聚合、分组 Top-N、按列排序、对齐表格输出。
Filters, column aggregates, grouped top-N, column sort, aligned tables.

```bash
python -m ft run examples/csvq/csvq.ft rows -f examples/csvq/sample.csv -w "qty>2" -n 4
python -m ft run examples/csvq/csvq.ft agg amount -f examples/csvq/sample.csv
python -m ft test examples/csvq                      # → csvq tests passed
```

```text
      date  region  product  qty  amount
2026-12-01   north    apple    3    6.00
2026-12-01   south     pear    5    7.50
...
count: 10   sum: 67.5   avg: 6.75   min: 2   max: 12
```

### [examples/wordtool/](../examples/wordtool/) — 词频 Top-N / word frequency

读文本（参数或文件）、词频统计、Top-N、`-n`/`-f` 旗标。约 70 行 FT。
Text from arg or file, frequencies, top-N, `-n`/`-f` flags. ~70 lines of FT.

```bash
python -m ft run examples/wordtool/wordtool.ft -n 3 -f examples/wordtool/sample.txt
```

### [examples/logtool/](../examples/logtool/) — 日志统计 / log stats

解析 `时间戳 LEVEL 消息` 行：级别计数、错误率、时间跨度、高频消息归并（数字折叠成 `#`）。
Parses `timestamp LEVEL message` lines: level counts, error rate, time span, top recurring messages.

```bash
python -m ft run examples/logtool/logtool.ft -f examples/logtool/sample.log
```

### [examples/mdstats/](../examples/mdstats/) — Markdown 文档统计 / Markdown stats

行数/词数、h1–h3 标题、链接、图片、列表/任务项、代码围栏；`-o` 打印标题大纲。约 110 行 FT。
Lines/words, h1–h3 headings, links, images, list/task items, code fences; `-o` prints the heading outline. ~110 lines of FT.

```bash
python -m ft run examples/mdstats/mdstats.ft -o -f examples/mdstats/sample.md
python -m ft test examples/mdstats                     # → mdstats tests passed
```

```text
lines:      26   blank 9
headings     5   (h1 1 h2 4 h3 0)
links:       4   images 1
- Release Notes
  - Highlights
  ...
```

更多：[ft_docs/cookbook/](../ft_docs/cookbook/)（40 个可运行片段）、[docs/tutorial/](tutorial/)（8 课教程）。
More: 40 runnable cookbook snippets and an 8-lesson tutorial.

## 30 秒看懂 FT / FT in 30 seconds

```text
F fib(n)=n<2?n:fib(n-1)+fib(n-2)     # 函数 = 表达式；三元 ?:
F sum(xs){t=0 V x xs{t=t+x} t}       # V = 遍历；末表达式返回
F main(){O(fib(20))}                 # O = 输出

R Pt{x,y}                            # 记录
d[w]=G(d,w,0)+1                      # G = get；下标赋值
add=(a,b)=>a+b                       # lambda
```

## 工具链 / Toolchain

```bash
python -m ft run|check|fmt|build|buildc|buildx|nativevm|test|repl|lsp|pkg|doctor
```

- `ft check` 静态诊断（`line:col`，E/W 码）· `ft fmt --check` 规范化源码
- `ft build` → 独立 JS · `ft buildc` → C99 exe · `ft buildx`/`nativevm` → 原生 ftvm exe（速度首选）
- 并发原语 `Go/Wait/Sleep`、`Chan/Put/Take`、`Par`：Python VM / native ftvm / buildc 三后端真线程（[ft_docs/CONCURRENCY.md](../ft_docs/CONCURRENCY.md)）

## 上手 / Get started

```bash
python -m ft run ft_examples/hello.ft        # → hi
python -m ft test examples/csvq              # → csvq tests passed
```

- 安装与 5 分钟上手：[README](../README.md) / [README.en](../README.en.md)
- 交给 AI 的生成约定：[ft_docs/AGENT_CARD.md](../ft_docs/AGENT_CARD.md)
- 采用案例与可复制片段：[docs/ADOPTION.md](ADOPTION.md)
- 博客 / blog：[FT 1.4: a language shaped for AI](blog/2026-12-ft-1.4.md)、[FT 1.4.2: 原生 C VM（ftvm）](blog/2026-12-ft-1.4.2.md)
