# FT 接下来 30 项（第十三轮 · 1.3.1 与协作面）

> 批量核实 2026-12-25：30 行逐项对照 live CLI/测试/文档，全部已落地补 ✅ 证据。

## 批次 P1 — 1.3.1 发布收口（361–366）【优先】

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 361 | LIMITS：L8 关闭、L7 钉死 | 文档 | ✅ LIMITS L8 **FIXED**（F3 parse_primary）+ L7 钉死硬错 `index get: key not found`（VM/JS 均抛，probe-verified） |
| 362 | ACCEPTANCE_V5 / V4 勾 L8 | 全表 | ✅ `ACCEPTANCE_V5.md`（1.3.1 / P1–P2 items 361–369）含 L8 FIXED ✅；`ACCEPTANCE_V4.md` 在 |
| 363 | CHANGELOG 1.3.1 | L8+bugfix | ✅ CHANGELOG 含 `## 1.3.1 — 2026-12-18` 段（L8+bugfix）；现行 1.4.7 |
| 364 | version 1.3.1 | 一致 | ✅ `RELEASE_1_3_1.md` 记 `ft/version.py = 1.3.1`（现行 1.4.7 已过此里程碑） |
| 365 | 便携包/zipapp 冒烟 | 可 run | ✅ `ft/dist/ft.pyz` + `dist/ft-portable.zip`；`test_dist_artifacts_fresh` 防过期（K 表 #316/#317） |
| 366 | 补丁说明一页 | 文档 | ✅ `ft_docs/RELEASE_1_3_1.md`（一页 Developer Release Notes，含语义/后端/测试/残留） |

## 批次 P2 — 语言扩展（367–372）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 367 | `for i in 0..n` | 测试 | ✅ `for` 糖 → `V i Rg(n)`；`test_sugar_131` + diff `for_sugar` + PITFALLS #84（L 表 #349 同源） |
| 368 | `Or(a,b)` 默认 | 测试 | ✅ 内建 `Or` 仅 null 回退；`test_guard`/diff `or_default` + PITFALLS #78（L 表 #350 同源） |
| 369 | `fmt --diff` | 输出 | ✅ CLI `ft fmt --diff`（`cmd_fmt`；TOOLCHAIN 命令表）（L 表 #351 同源） |
| 370 | `Swap`/多重赋值增强 | 可选 | ✅ 可选不实现；`test_multi_swap` 覆盖多赋值交换语义 |
| 371 | 科学计数已有；文档索引 | 勾 | ✅ AGENT_CARD 语法表含 `1e-3`/`2.5E2`；Numeric policy 注明科学计数恒为 float |
| 372 | `Rg` 步长或文档 | 二选一 | ✅ 文档化：`Rg(a,b)` end-exclusive 无步长（AGENT_CARD/NUMPOLICY） |

## 批次 P3 — 后端与运行时（373–378）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 373 | L7 JS 缺键与 VM 统一 | 测试 | ✅ LIMITS L7 钉死硬错；VM/JS 均抛 `key not found`；diff 50 例 + `test_no_stale_backend_gap_claims`（L 表 #334 同源） |
| 374 | JsonP("2.0") 文档索引 | 已有则勾 | ✅ LIMITS/F3/NUMPOLICY 钉死「Y=f 文本省 .0」；`test_floatbox`/`test_jsonp_nested_float_text`（L 表 #335 同源） |
| 375 | C Read/Write 子集或保持拒绝 | 测试/文档 | ✅ C 后端 Read/Write 子集落地（C_LIMITS §2·§3 + `test_c_*`）（L 表 #352 同源） |
| 376 | CRLF/路径已并表确认 | 勾 | ✅ `test_crlf_paths` 挂 acceptance2（L 表 #345 同源） |
| 377 | 递归上限可配置 | 文档或 CLI | ✅ 文档化：上限 256 固定常量，AGENT_CARD/SPEC 注明 `recursion limit: 256` 可读错误（设计选择非缺陷） |
| 378 | PERF 复测 | 表 | ✅ `ft_docs/PERF.md` + perf_gate（fib22 进程内门禁）（L 表 #359 同源） |

## 批次 P4 — 协作与质量（379–384）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 379 | 属性测试 10 条 | 测试 | ✅ `ft_tests/test_props_backends.py` **16 项**（#327 收口后扩至 native，acceptance2 挂载）（L 表 #338 同源） |
| 380 | 陷阱卡 76–85 | 补 10 | ✅ PITFALLS **85 条**（K 表 #309 补 76–80 + L 表 #341 补 81–85） |
| 381 | AGENT_CARD 复核 ≤8k | 长度 | ✅ `build_card()` 实测 **6751 字符**（预算 8000，超则 FTError）；`test_docs_card` 断言 |
| 382 | CONTRIBUTING 装箱/解析分发点 | 文档 | ✅ CONTRIBUTING 装箱/分发点 + Numeric/boxing policy 节（K 表 #328 同源） |
| 383 | `ft doctor` 全 gate | 输出 | ✅ `ft doctor` gates 段：run_diff（动态计数，现 52） / invariants 20 / fuzz n=200 / acceptance2 full（`cmd_doctor`）（L 表 #346 同源） |
| 384 | WASM 评估一页 | 文档 | ✅ `ft_docs/WASM.md`（评估/子集/9 程序）（L 表 #353 同源） |

## 批次 P5 — 生成与归档（385–390）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 385 | med8：3 题综合 | 首稿 | ✅ `med8_report.md` + `run_med8.py`；首稿 3/3 (100%)，`med8_results_firstpass.json` 冻结 |
| 386 | med 报告索引页 | 文档 | ✅ `ft_bench/MED_INDEX.md`（med1–med8 诚实首稿率 + token 表 + 工件清单） |
| 387 | `ft stats` 全套 | 输出 | ✅ `cmd_stats` 自动发现 golden/med*/translate 等 suite（`test_ft_stats` 断言）（L 表 #342 同源） |
| 388 | 黄金样例扩 30 | runner | ✅ `run_golden.py` golden_30 套件挂 acceptance2；`_gen_golden.py` 30 程序 + expected |
| 389 | ARCHIVE_V5 | 归档 | ✅ `ACCEPTANCE_V5.md`（1.3.1 / P1–P2 items 361–369 归档）+ `RELEASE_1_3_1.md`（V5 归档面）；ARCHIVE_V6 覆盖后续版本 |
| 390 | 开发者里程碑回顾 | 一页 | ✅ `RELEASE_1_3_1.md`（一页 Developer Release Notes：语义/后端/测试/已知残留/重建命令） |

## 统筹

1. P1 发布号
2. P2/P3
3. P4/P5

子任务 → 统筹实测 → 勾表。
