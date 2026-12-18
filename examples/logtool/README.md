# logtool — 日志统计小工具 / log stats CLI

用 FT 写的日志命令行：解析 `时间戳 LEVEL 消息` 行，统计各级别条数、错误率、时间跨度，
并把高频消息归并排行（数字折叠成 `#`，`timeout after 30s` 与 `45s` 会合并计数）。
A small FT CLI: parses `timestamp LEVEL message` lines, reports level counts,
error rate, time span, and top recurring messages (digits collapse to `#` so
`timeout after 30s` and `45s` group together).

## 运行 / Run

```bash
# 从文件读 / from file
python -m ft run examples/logtool/logtool.ft -f examples/logtool/sample.log

# 直接给日志行 / inline log lines
python -m ft run examples/logtool/logtool.ft "2026-12-18 10:00:00 ERROR boom 1"

# Top-N（默认 5）/ top-N messages (default 5)
python -m ft run examples/logtool/logtool.ft -n 3 -f examples/logtool/sample.log

# 只看某个级别 / filter top list by level
python -m ft run examples/logtool/logtool.ft -n 2 -l ERROR -f examples/logtool/sample.log
```

输出 / output:

```text
lines:   14  parsed: 14
     1 DEBUG
     8 INFO
     2 WARN
     3 ERROR
errors:  3 (21%)
span:    2026-12-18 10:00:01 .. 2026-12-18 10:00:30

top messages (-n 5):
     3 ERROR db connection timed out after #s
     2 INFO GET /api/users # #ms
     ...
```

## 测试 / Tests

```bash
python -m ft test examples/logtool         # → logtool tests passed
python -m ft check examples/logtool/logtool.ft
```

## 旗标 / Flags

| 旗标 | 含义 |
|---|---|
| `-f FILE` | 从文件读日志 |
| `-n N` | 高频消息条数（默认 5） |
| `-l LEVEL` | 高频榜只统计该级别（`ERROR`/`WARN`/`INFO`/…） |
| 位置参数 | 每个参数当作一行日志 |

## 解析规则 / Parse rules

- 在每行里找第一个级别词：`TRACE DEBUG INFO WARN/WARNING ERROR/FATAL/CRIT`（大小写不敏感）
- 级别前的记号拼回时间戳，级别后的是消息；找不到级别的行跳过（计入 `lines` 不计 `parsed`）
- 别名归并：`WARNING`→`WARN`，`FATAL`/`CRIT`/`CRITICAL`→`ERROR`
- 归并计数：消息里的连续数字段折叠为 `#`（`norm`）

## 结构 / Layout

- `logtool.ft` — 入口 CLI（`parseLine`/`parseLog`/`levelCounts`/`topMsgs`/`parseArgs`/`main`）
- `logtool_test.ft` — `Assert` 测试，`ft test` 自动收集
- `sample.log` — 演示输入

代码要点：`R Ln{ts,lv,msg}` 记录 · `Lines`/`Sp`/`J` 切分拼接 · `SrtK` 按计数稳定排序 ·
`Cn` 级别词表 · `Guard(Iv,5)` 保护 `-n` 解析。约 120 行 FT，无外部依赖。
