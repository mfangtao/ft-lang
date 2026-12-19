# mdstats — Markdown 文档统计 / Markdown document stats

用 FT 写的完整小命令行：读 Markdown（参数或文件），统计行数/词数、各级标题、链接、图片、列表与任务项、代码围栏，`-o` 顺带打印标题大纲。
A complete little FT CLI: Markdown from arg or file — lines/words, heading levels, links, images, list & task items, code fences — plus a heading outline with `-o`.

## 运行 / Run

```bash
# 从文件读 / from file
python -m ft run examples/mdstats/mdstats.ft -f examples/mdstats/sample.md

# 直接给文本 / inline text
python -m ft run examples/mdstats/mdstats.ft "# hi *bold* words"

# 附带标题大纲 / with heading outline
python -m ft run examples/mdstats/mdstats.ft -o -f examples/mdstats/sample.md
```

输出 / output:

```text
== examples/mdstats/sample.md ==
lines:      26   blank 9
words:      71
chars:     492
headings     5   (h1 1 h2 4 h3 0)
links:       4   images 1
items:       6   tasks 2   fences 2

- Release Notes
  - Highlights
  ...
```

## 测试 / Tests

```bash
python -m ft test examples/mdstats        # → mdstats tests passed
python -m ft check examples/mdstats/mdstats.ft
```

## 旗标 / Flags

| 旗标 | 含义 |
|---|---|
| `-f FILE` | 从文件读 Markdown（与位置参数二选一） |
| `-o` | 追加打印 h1–h3 标题大纲（缩进层级） |
| 位置参数 | 直接作为文本，按空格拼接 |

## 统计口径 / Metrics

- `links` = `](...)` 出现次数减去 `![` 图片标记数（图片不计作文本链接）；`images` = `![` 数
- 标题只认 h1–h3，`#` 超过 6 个或行内 `#` 不计；代码围栏 ```` ``` ```` 内的行不计标题/链接/列表
- 任务项 `- [ ]` / `- [x]` 同时计入 `items` 与 `tasks`

## 结构 / Layout

- `mdstats.ft` — 入口 CLI（`words`/`headingLevel`/`analyze`/`report`/`outline`/`parseArgs`/`main`）
- `mdstats_test.ft` — `Assert` 测试，`ft test` 自动收集
- `sample.md` — 演示输入

代码要点：`Lines` 按行切分 · `countSub` 手写子串扫描（无正则）· `G`/`K` 读写统计映射 ·
`Pad` 对齐计数列 · `T`/`~`/`V` 控制流。约 110 行 FT，无外部依赖。
