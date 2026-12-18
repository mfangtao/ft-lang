# wordtool — 词频 Top-N 小工具 / word frequency CLI

用 FT 写的完整小命令行：读文本（参数或文件）、统计词频、输出 Top-N，支持 `-n` / `-f` 旗标。
A complete little FT CLI: text from arg or file, word frequency, top-N output, `-n` / `-f` flags.

## 运行 / Run

```bash
# 直接给文本 / inline text
python -m ft run examples/wordtool/wordtool.ft "the quick brown fox the fox"

# 从文件读 / from file
python -m ft run examples/wordtool/wordtool.ft -f examples/wordtool/sample.txt

# 指定 Top-N（默认 10）/ top-N (default 10)
python -m ft run examples/wordtool/wordtool.ft -n 3 "aa bb aa cc aa"

# 组合 / combined
python -m ft run examples/wordtool/wordtool.ft -n 5 -f examples/wordtool/sample.txt
```

输出 / output:

```text
words:  21
unique: 13
     5 the
     2 dog
     ...
```

## 测试 / Tests

```bash
python -m ft test examples/wordtool        # → wordtool tests passed
python -m ft check examples/wordtool/wordtool.ft
```

## 旗标 / Flags

| 旗标 | 含义 |
|---|---|
| `-n N` | 输出前 N 个词（默认 10） |
| `-f FILE` | 从文件读文本（与位置参数二选一） |
| 位置参数 | 直接作为文本，按空格拼接 |

## 结构 / Layout

- `wordtool.ft` — 入口 CLI（`words`/`freq`/`topN`/`parseArgs`/`main`）
- `wordtool_test.ft` — `Assert` 测试，`ft test` 自动收集
- `sample.txt` — 演示输入

代码要点：`Argv` 读旗标 · `Read` 读文件 · `SrtK` 按词频稳定排序 · `Pad` 对齐计数列 ·
`Guard` 保护 `Iv` 解析。约 70 行 FT，无外部依赖。
