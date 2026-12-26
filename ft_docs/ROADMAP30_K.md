# FT 接下来 30 项（第十一轮 · 归档 1.3 与下一阶段）

## 批次 M1 — 归档与文档固化（301–306）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 301 | ARCHIVE 总验收报告（271–300+） | 归档 | ✅ ROADMAP30_J 271–300 逐行✅ 证据在表内 + `ARCHIVE_V6` 归档速览 |
| 302 | RELEASE_1_3 与 CHANGELOG 互链 | 一致 | ✅ `RELEASE_1_3.md` ↔ CHANGELOG 互链（RELEASE_1_3 引 CHANGELOG 1.3.0；CHANGELOG 引 RELEASE_1_3_1） |
| 303 | NUMPOLICY 标 242 已实现 | 更新 | ✅ NUMPOLICY 头部「JS float 装箱（item 242）已实现」+ §1 表 |
| 304 | JsonP("2.0") 差异写入 C_LIMITS/NUMPOLICY | 文档 | ✅ NUMPOLICY §1 `JsonP("2.0")` 文本形态差异 + PITFALLS #75；C_LIMITS JsonP 已补（对齐 VM） |
| 305 | VM `{1,true}` 键 quirk 修复或警告 | 修或文档+测试 | ✅ LIMITS L1 + NUMPOLICY §2 + PITFALLS #65 文档 + 本轮 `test_241_literal_collapse_quirk` 钉 VM 塌缩/JS·C 不塌缩 |
| 306 | 开发者一页「已知边界」汇总 | 边界.md | ✅ `LIMITS.md`（已知边界 consolidated 一页，L1–L8 + Example inventory） |

## 批次 M2 — 生成规模化（307–312）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 307 | med5：3 题浮点/map/文件 | 首稿+报告 | ✅ `ft stats` med5 **3/3** + `med5_report.md` |
| 308 | med6：3 题 Guard/return/T | 首稿+报告 | ✅ `ft stats` med6 2/3 + `med6_report.md`（首稿+报告齐） |
| 309 | 陷阱卡 71–80 | 补 10 | ✅ PITFALLS **80 条**（本轮补 78–80：Or 仅 null 回退 / Conf 字符串值 / Log stderr+阈值） |
| 310 | `ft stats` 含 med4/med5 | 输出 | ✅ `ft stats` 输出含 med4 3/3 与 med5 3/3（另有 med6–med8） |
| 311 | 生成流水线 `gen --stats` | 输出 | ✅ 本轮 `ft gen --stats` 输出逐步耗时（check/fmt/run/total + rc） |
| 312 | 首稿率回归对比图/表 | 报告 | ✅ `ft_bench/MED_INDEX.md`（med1–med7 首稿率 + token 对比表） |

## 批次 M3 — 工程化（313–318）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 313 | `ft doctor` 加 invariants/acceptance 行 | 输出 | ✅ `ft doctor` gates 段有 `run_invariants.py 20 invariants` + `acceptance2.py full suite` |
| 314 | CRLF/路径测试并入 acceptance2 | 一行 | ✅ acceptance2 含 `ft_tests.test_crlf_paths` |
| 315 | 覆盖清单含 return/T/float | 更新 | ✅ COVERAGE 26 行（本轮补 float/scientific 行；return #12–13、T #8·9·17 已在） |
| 316 | 便携包重建 | zip | ✅ 本轮重建 `dist/ft-portable.zip`（cli 含全部 33 命令）+ 新鲜度测试 |
| 317 | zipapp 重建+冒烟 | 可 run | ✅ 本轮重建 `ft/dist/ft.pyz`（`--help` 含 changelog/completion）+ 冒烟 run |
| 318 | Invariants 一键并入 acceptance | 一行 | ✅ acceptance2 `add("run_invariants", …)` |

## 批次 M4 — 语言/后端扩展（319–324）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 319 | C 实现 Read/Write 子集 | 或拒绝保持 | ✅ C `Read`/`Write` 已实现（C_LIMITS 文件组语义表；G/H 表 142/142 已核） |
| 320 | `for i in 0..n` 语法糖 | 测试 | ✅ `for i in 0..n`→`Rg(n)` 糖（test_sugar + diff `for_sugar`） |
| 321 | `Or(a,b)` | 测试 | ✅ diff `or_default`：`Or(0,5)=0`（仅 null 回退） |
| 322 | WASM 路径评估（文档） | 评估.md | ✅ `ft_docs/WASM.md`（C→wasm 路径评估 + 工作流） |
| 323 | LSP 最小（诊断） | 或文档 | ✅ LSP 全量落地（test_lsp 112 项，诊断为其中一环） |
| 324 | `ft fmt --diff` | 输出 | ✅ `ft fmt --diff`（cmd_fmt --diff 聚合输出） |

## 批次 M5 — 质量与协作（325–330）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 325 | 差分扩到 40 例 | 全绿 | ✅ 差分 **50 例**（超 40；run_diff 50/50） |
| 326 | 模糊 100 随机程序不崩 | 报告 | ✅ `fuzz_report.md` 100 随机程序 0 crash（seed 20261218） |
| 327 | 跨后端属性测试 10 条 | 测试 | ✅ `ft_tests/test_props_backends.py` **16 项**（随机语料 VM↔JS↔C↔native clean stdout/error kind 对拍 + 比较操作数矩阵 10 层 + Z/Rg/Srt/Mn/索引边界矩阵 + fmt 往返 JS/native 对拍 + native 索引·Rg 回归；`test_props` 语料生成器复用，后端结果按源缓存共享一趟 node/编译）挂 acceptance2；落地时揪出并修复三类真分歧：JS 比较强转不抛错（`FT_cmp3` 严格化）、C 比较拒 bool/list（`v_cmp3`）、C `Rg` 拒非整浮点（`try_int_trunc`）、C 字符串索引 `idx==len` 越界读（`v_index_get` 守卫）、JS `Z(非尺寸)` 返 null（`FT_len` 抛错）；后续 native 对拍面扩展再揪出浮点索引/bool 索引/`Rg` 字符串强转三类 native 分歧并修复（`seq_index`/`rg_to_int`） |
| 328 | CONTRIBUTING 更新（含装箱） | 文档 | ✅ 本轮 CONTRIBUTING 增「Numeric / boxing policy」节（指 NUMPOLICY + 对拍测试） |
| 329 | AGENT_CARD 精简复核 | ≤8k | ✅ `ft docs --card` 6712 ≤ 8000 预算硬门（test_docs_card）；prompt_card 3052 / PROMPT 5592 均 ≤8k |
| 330 | 总验收 ACCEPTANCE_V4 | 全绿 | ✅ `ACCEPTANCE_V4.md` 归档在（ECOSYSTEM 口径已刷 50/50） |

## 统筹

1. M1 归档  
2. M2 生成数据  
3. M3/M4/M5 并行  

子任务 → 统筹实测 → 勾表。
