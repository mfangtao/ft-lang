# csvq — CSV 查询小工具 / CSV query CLI

用 FT 写的完整 CSV 命令行：解析表头 + 数据行，支持过滤（`col op value`）、
列聚合（count/sum/avg/min/max）、分组 Top-N、按列排序与表格对齐输出。
A complete little FT CLI: parses header + data rows, with `col op value`
filters, column aggregates (count/sum/avg/min/max), grouped top-N, column
sort, and aligned table output.

## 运行 / Run

```bash
# 行数（可先过滤）/ row count (filters apply first)
python -m ft run examples/csvq/csvq.ft count -f examples/csvq/sample.csv

# 列名 / column names
python -m ft run examples/csvq/csvq.ft cols -f examples/csvq/sample.csv

# 表格输出：过滤 + 限行 / table output: filter + row limit
python -m ft run examples/csvq/csvq.ft rows -f examples/csvq/sample.csv -w "qty>2" -n 4

# 列聚合 / column aggregate
python -m ft run examples/csvq/csvq.ft agg amount -f examples/csvq/sample.csv

# 过滤后再聚合 / aggregate after filter
python -m ft run examples/csvq/csvq.ft agg qty -f examples/csvq/sample.csv -w "region=north"

# 分组 Top-N（默认 10）/ grouped top-N (default 10)
python -m ft run examples/csvq/csvq.ft top region -f examples/csvq/sample.csv

# 按列排序（-desc 降序，-n 限行）/ sort by column (-desc, -n limit)
python -m ft run examples/csvq/csvq.ft sort amount -f examples/csvq/sample.csv -desc -n 3
```

输出 / output（节选 / excerpts）:

```text
$ csvq rows -w "qty>2" -n 4
      date  region  product  qty  amount
2026-12-01   north    apple    3    6.00
2026-12-01   south     pear    5    7.50
2026-12-02    east   banana    8   12.00
2026-12-03   north     pear    4    6.00
(3 more rows, 7 total)

$ csvq agg amount
count: 10
sum:   67.5
avg:   6.75
min:   2
max:   12

$ csvq top region
     4 north
     3 east
     3 south
```

## 测试 / Tests

```bash
python -m ft test examples/csvq        # → csvq tests passed
python -m ft check examples/csvq/csvq.ft
```

## 命令与旗标 / Commands & flags

| 命令 / command | 说明 |
|---|---|
| `count` | 输出过滤后的行数 |
| `cols` | 输出列名 |
| `rows` | 对齐表格输出数据行 |
| `agg COL` | 数值列的 count/sum/avg/min/max |
| `top COL` | 按列分组计数，输出前 N |
| `sort COL` | 按列排序（数值列按数值序）后表格输出 |

| 旗标 / flag | 说明 |
|---|---|
| `-f FILE` | CSV 文件（位置参数也可） |
| `-w "col op value"` | 过滤条件，`op` ∈ `= != > < >= <=`；数值列按数值比较，否则字符串 |
| `-n N` | `rows`/`sort` 限行；`top` 的 N（默认 10） |
| `-desc` | `sort` 降序 |

## 结构 / Layout

- `csvq.ft` — 入口 CLI（`parseCsv`/`parseFilter`/`matchRow`/`agg`/`top`/`sortRows`/`parseArgs`/`main`）
- `csvq_test.ft` — `Assert` 测试，`ft test` 自动收集
- `sample.csv` — 演示数据（10 行销售记录）

代码要点：`Read`/`Lines` 读文件 · `Sp` 切 CSV · `Guard(Fv(...),null)` 安全数值化 ·
`SrtK` 数值排序（`[0,n]`/`[1,s]` 键保证混型可比）· `Pad` 对齐表格列 ·
记录 `Filt{col,op,val}` 表示过滤器。约 155 行 FT，无外部依赖。
限制：按逗号分面，字段两侧引号会被剥掉（不支持引号内逗号）。
