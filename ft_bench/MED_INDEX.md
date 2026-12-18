# MED 报告索引 / Medium-Generation Report Index

One page over every generation-benchmark report in `ft_bench/`. Rates below are
**honest first-pass** (a solution written complete before its first run; failures
on that run count against first-pass, later fixes do not restore credit). Where a
report decomposes check-bugs vs solution-bugs, both numbers are shown.

Reproduce totals: `python -m ft stats` (discovers `*_results_firstpass.json` +
`*_tokens.json`). Per-set rerun: `python ft_bench/run_<set>.py`.

## Rates (first-pass)

| Set | N | FT 1st (vs checks) | Py 1st (vs checks) | FT true solution | Py true solution | Notes |
|---|---:|---:|---:|---:|---:|---|
| gen (short, 10–25 行) | 22 | 21/22 (95%) | 22/22 (100%) | — | — | `gen_report.md` |
| med | 8 | 4/8 (50%) | 8/8 (100%) | — | — | pre-short-circuit 工具链；3× `&&`、1× `1==true` |
| med2 | 4 | 3/4 (75%) | 3/4 (75%) | 3/4 (75%) | 4/4 (100%) | m9：Py 检查串错 + FT 真解错各一 |
| med3 | 8 | 7/8 (87.5%) | 7/8 (87.5%) | 8/8 (100%) | 8/8 (100%) | m18 检查串错（非解错） |
| med4 | 3 | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 无失败 |
| med5 | 3 | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | float boxing + 类型严格 map 键 |
| med6 | 3 | 2/3 (67%) | 2/3 (67%) | 3/3 (100%) | 3/3 (100%) | 双侧同挂 → 检查串类失败 |
| med7 | 3 | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 无失败 |
| med8 | 3 | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 无失败；L8 inline map 现已可用 |

合计（gen + med1–med8，`ft stats` ALL 行）：FT **49/57**、Python **54/57**、JS 22/22
（short set 含 JS 对照）。

## Tokens (o200k_base，FT / Python，越低越省)

| Set | FT | Py | FT/Py | 报告 |
|---|---:|---:|---:|---|
| gen | 898 | 900 | 1.00× | `gen_report.md` |
| med | 2736 | 2793 | 0.98× | `med_report.md` / `med_report_v2.md` |
| med2 | 1005 | 941 | 1.07× | `med_report_v2.md` |
| med3 | 2229 | 2343 | 0.95× | `med3_report.md` |
| med4 | 1100 | 1471 | 0.75× | `med4_report.md` |
| med5 | 1321 | 2238 | 0.59× | `med5_report.md` |
| med6 | 1493 | 2094 | 0.71× | `med6_report.md` |
| med7 | 1218 | 1448 | 0.84× | `med7_report.md` |
| med8 | 1034 | 1582 | 0.65× | `med8_report.md` |
| **ALL** | **13034** | **15810** | **0.82×** | `python -m ft stats` |

## 报告 / 工件对照

| 报告 | 题集 | 解 | 结果 JSON | token JSON | runner |
|---|---|---|---|---|---|
| `gen_report.md` | `gen_tasks.py` (22) | `gen/` | `gen_results*.json` | `gen_tokens.json` | `run_gen.py` |
| `med_report.md` (+`med_report_v2.md` 复盘) | `med_tasks.py` (8) | `med/` | `med_results*.json` | `med_tokens.json` | `run_med.py` |
| `med_report_v2.md` (Part 2) | `med2_tasks.py` (4) | `med2/` | `med2_results*.json` | `med2_tokens.json` | `run_med2.py` |
| `med3_report.md` | `med3_tasks.py` (8) | `med3/` | `med3_results*.json` | `med3_tokens.json` | `run_med3.py` |
| `med4_report.md` | `med4_tasks.py` (3) | `med4/` | `med4_results*.json` | `med4_tokens.json` | `run_med4.py` |
| `med5_report.md` | `med5_tasks.py` (3) | `med5/` | `med5_results*.json` | `med5_tokens.json` | `run_med5.py` |
| `med6_report.md` | `med6_tasks.py` (3) | `med6/` | `med6_results*.json` | `med6_tokens.json` | `run_med6.py` |
| `med7_report.md` | `med7_tasks.py` (3) | `med7/` | `med7_results*.json` | `med7_tokens.json` | `run_med7.py` |
| `med8_report.md` | `med8_tasks.py` (3) | `med8/` | `med8_results*.json` | `med8_tokens.json` | `run_med8.py` |

## 诚实性口径（必须读）

1. **首稿协议**：解文件写完到第一次 `run_<set>.py` 之间不许改解；首跑失败记
   first-pass 失败。冻结在 `*_results_firstpass.json`，事后修好只影响
   `*_results.json`（final），不回填 first-pass。
2. **检查串 ≠ 解**：检查串算错属 harness 失败，报告同时给 vs-checks 与
   true-solution 两个数，不把 7/8 洗成 8/8。
3. **样本局限**：N=3–8/集，单作者模型且读过 FT 实现，不是盲生成；short set 95%
   vs medium 50–100% 说明风险集中在 30–80 行尺度（见 `med_report_v2.md` 风险类估计）。
4. **token 口径**：o200k_base 经 `gpt-tokenizer`（`count_*.mjs`）；修复成本模型
   `total_cost = tokens × 1.25`（仅 first-pass 失败题）见各报告 Part 2。
