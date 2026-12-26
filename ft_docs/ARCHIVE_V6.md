# ARCHIVE_V6 — 生态批次归档速览（1.4.0-dev / E1–E10）

**日期:** 2026-12-18 · **版本面:** `ft/version.py` = `1.3.1`（CHANGELOG `1.4.0-dev`）·
**权威记分卡:** [`ACCEPTANCE_ECOSYSTEM.md`](ACCEPTANCE_ECOSYSTEM.md)（E1–E10 Scorecard + X1–X5 批次映射，本页只做归档速览，勾表以记分卡为准）

## 门禁一览（可复跑）

| Gate | 命令 | 归档时结果 |
|---|---|---|
| 总验收 | `python ft_bench/acceptance2.py` | **37/37 PASS**（含 golden 行） |
| Golden 30 | `python ft_bench/run_golden.py` | **30/30**（g01–g30，含并发/Result/map-float/L8/pkg 导入） |
| Cookbook | `python ft_bench/run_cookbook.py` | 40/40 |
| 差分 / 不变量 / fuzz | `run_diff.py` / `run_invariants.py` / `fuzz_small.py --seed 50 --n 200` | green / green / 0 crash |
| 全量单测 | `python -m pytest ft_tests -q` | green（637 collected，见 E9 缺口） |
| 生成基准 | `python -m ft stats` | FT 46/54 首稿；o200k 12000 vs Py 14228（0.84×）→ [`MED_INDEX.md`](../ft_bench/MED_INDEX.md) |

## E1–E10 结果速览

**汇总：✅ 6 / ⚠️ 4 / ❌ 0**（明细与证据链接见记分卡）。

- ✅ E2 包管理 · E3 LSP · E5 FFI/ccall · E6 性能选项 · E7 并发 · E8 文档站
- ⚠️ E1 CI 矩阵文档未落 · E4 wasm 依赖本机工具链 · E9 测试数 637<1000 · E10 CoC 缺失

## 示例库存（本批次新增）

`ft_docs/cookbook/` **40** + `ft_examples/` **12** + `ft_examples/golden/` **30** =
**82 个可跑示例**（另有 `golden/inc/` 2 个被导入的辅助库，不单独计数）。
明细见 `LIMITS.md`「Example inventory」。

## 本批次归档物

- 黄金样例 g21–g30（并发 Go/Wait/Chan/Par、Result Ok/Err、map float、L8 map 解析、
  `I "…"` 包式导入）+ `ft_bench/_gen_golden.py` 可再生。
- [`ft_bench/MED_INDEX.md`](../ft_bench/MED_INDEX.md) — med1–med7 诚实首稿率 + token 表；med8 任务已定义未跑。
- `ft stats` 全套发现 gen/med1–med7（含 med5/6/7）。
