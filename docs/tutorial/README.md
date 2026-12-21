# FT 教程目录 / Tutorial Index

8 课可跟做教程。每课 10–20 行说明 + 一个可运行 `.ft` 片段（放在
[`ft_docs/tutorial/snippets/`](../../ft_docs/tutorial/snippets/)，均已实测 `python -m ft run` 通过）。

| # | 课 | 片段 |
|---|---|---|
| 1 | [环境与上手 / Setup](01_setup.md) | `01_hello.ft` |
| 2 | [语法速览 / Syntax](02_syntax.md) | `02_syntax.ft` |
| 3 | [标准库 / Stdlib](03_stdlib.md) | `03_stdlib.ft` |
| 4 | [控制流 / Control](04_control.md) | `04_control.ft` |
| 5 | [集合 / Collections](05_collections.md) | `05_collections.ft` |
| 6 | [文件与 JSON / Files & JSON](06_files_json.md) | `06_files_json.ft` |
| 7 | [模块与包 / Packages](07_packages.md) | `07_import.ft` + `07_textlib.ft` |
| 8 | [工具链与 LSP / Pipeline & LSP](08_pipeline_lsp.md) | `08_pipeline.ft` |

运行任意片段：

```bash
python -m ft run ft_docs/tutorial/snippets/01_hello.ft
```

学完 8 课后，试试完整小项目 [`examples/wordtool/`](../../examples/wordtool/)（词频 Top-N CLI），
以及 CLI 五形态真实应用：
[`ft_examples/cli/todo.ft`](../../ft_examples/cli/todo.ft)（列表记录 · add/done/list/stats）、
[`ft_examples/cli/inv.ft`](../../ft_examples/cli/inv.ft)（map 键控库存 · in/out/low/value/stats）、
[`ft_examples/cli/notes.ft`](../../ft_examples/cli/notes.ft)（笔记标签 · add/list tag/tags/stats）、
[`ft_examples/cli/logs.ft`](../../ft_examples/cli/logs.ft)（日志轮转 · log/show/rotate/auto/stats，
纯文本无 JSON）与
[`ft_examples/cli/wc.ft`](../../ft_examples/cli/wc.ft)（词频语料 · add/count/top/uniq/stats，
派生词频 map），
导读见 [`ft_examples/cli/README.md`](../../ft_examples/cli/README.md)（同一套
`Argv()` 分发 + `Guard(JsonP)` + `Exit(n)` 模式，站点
[真实应用一节](../../site/docs.html#apps) 有对照表）；
要让 AI 从 prompt 产出可验收 FT，走官方
[生成流水线 GEN_PIPELINE](../GEN_PIPELINE.md)（generate → lint → grade → repair，
站点第 6 章 [`site/docs.html`](../../site/docs.html) 有可跟做摘要）。
