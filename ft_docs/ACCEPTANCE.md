# FT 生产化验收清单（总统筹用）

> 本表是 **v1 时代（2026-12-17）的生产化硬门槛记录**；现行总验收见
> `ft_docs/ACCEPTANCE_ECOSYSTEM.md`（E1–E10）与 `python ft_bench/acceptance2.py`。

目标：语言可**正式用于开发工作**（脚本/工具/中等规模程序），不是玩具。

## 硬门槛（全部满足才算达标）

| # | 标准 | 验收方式 | 状态 |
|---|---|---|---|
| A1 | 核心语法稳定，SPEC 与实现一致 | SPEC + 测试 | ✅ |
| A2 | 标准库覆盖脚本常用 | test_stdlib 30 项 | ✅ |
| A3 | 运行时错误带 `line:col` | ft/errors.py + 实测 | ✅ |
| A4 | `ft check` 挡未定义/元数/字段 | test_ft_extra + stdlib | ✅ |
| A5 | `ft fmt` 幂等 | test_fmt | ✅ |
| A6 | 3 个真实小工具可跑 | ft_apps/ wordstats,csvsum,todo | ✅ |
| A7 | 8 个中等程序全绿 | med/ 8/8 | ✅ |
| A8 | 生成 Prompt 卡 | ft_docs/PROMPT.md | ✅ |
| A9 | 中等规模实测数字 | med_report.md | ✅ |
| A10 | acceptance.py 全绿 | 12 passed | ✅ |

**结论：硬门槛 10/10 通过，FT 达到「可正式用于开发工作」（脚本/工具/中等规模）。**

## 加分（试点扩展 — 均已落地）

- ✅ B1 WASM/浏览器可执行（freestanding wasm，9 程序 + Sp/J）
- ✅ B2 LSP（`ft lsp` 全方法集，test_lsp 112 项）
- ✅ B3 多模型验证（multimodel 30 题 + N=20 Pro 采样 + e2e repair 30/30）
- ✅ B4 性能基准（`perf_quick`/`perf_deep`/`perf_gate`，PERF.md）

## 已知边界（开发时注意）

1. ~~`1==true` 为真~~ **已修**：`1==true` → `false`（B1 #6；判类型仍用 `Y(v)=="b"`）
2. 字符串在列表内打印不带引号
3. ~~无显式 `break`/`return`~~ **已支持**：`break`/`continue`/`return` 可用（循环外 `break` 报 parse 错）
4. o200k Token 与 Python/JS 接近；优势在字符密度与部分结构任务
5. 中等程序生成首稿率随 lint/repair 流水线大幅提升（N=20 Pro 首稿 87.3%，端到端 repair 30/30）

## 验收记录

- 2026-12-17：T5.1 标准库/错误/检查 ✅；T5.2 fmt/工具/1.1.0 ✅；T5.3 中等生成/Prompt ✅；P0 短路 `&&`/`||` ✅

