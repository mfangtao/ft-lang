# FT 接下来 30 项（第八轮 · 语义决议与规模化）

优先收口 183–186，再推 med4 / 黄金样例 / 1.3 发布。

> 批量核实 2026-12-25：30 行逐项对照 live 核实全部已落地（30✅/0 待）。

## 批次 J1 — 语义决议（211–216）【优先】

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 211 | 183：JS Map 键类型端到端 | `{1:0}`≠`{"1":0}` | ✅ `FT_map`→`Map`+`ft_eq`，LIMITS L2 FIXED（NUMPOLICY §5、`test_no_stale_backend_gap_claims`、diff `mapkey_float`） |
| 212 | 184：浮点 `/` 全路径真除 | `f(7,2.0)==3.5` | ✅ NUMPOLICY §1「任一侧 float→真除」+ diff `rounding` 例（VM≡JS≡C） |
| 213 | 185：`Y(2.0)` 统一为 `f` | VM=JS | ✅ `FT_fl` 装箱（NUMPOLICY §1「242 已实现」、`test_floatbox`、diff `mapkey_float`） |
| 214 | 186：缺键索引统一（抛错或都 null） | 一致 | ✅ 三后端均抛 `key not found`（LIMITS L6、`test_c_mapkey_strict_and_miss_throw_parity`） |
| 215 | 数值装箱/标签策略文档 | DESIGN | ✅ `ft_docs/NUMPOLICY.md`（§1 装箱策略 + §5「211–216 FIXED」归档注） |
| 216 | 差分清零（30 题 VM≡JS） | 无 xfail | ✅ `run_diff` **50/50**（含原 30 题，`test_diff_backend` 151 passed 0 skip） |

## 批次 J2 — 生成（217–222）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 217 | med4：3 题文件/JSON 工具 | 一次成 | ✅ `ft_bench/med4_report.md` + `med4_results.json`（med4_tasks.py 三题落盘） |
| 218 | 黄金样例 20 | runner | ✅ `ft_examples/golden/` **30 例** + `ft_bench/run_golden.py`（`golden: 30/30`，acceptance2 `golden_30`） |
| 219 | 陷阱卡 60 条 | 更新 | ✅ `ft_docs/PITFALLS.md` **77 条**（≥60；AGENT_CARD 陷阱同步） |
| 220 | 首稿率一键 `ft stats` | 打印 | ✅ `ft stats`（`cmd_stats` 汇总 `ft_bench/*results*.json` 首稿率+token，test_toolchain 覆盖） |
| 221 | `ft gen --fix` 自动 fmt | 测试 | ✅ `cmd_gen --fix`（fmt -w → check → fmt --check → run），`test_toolchain` gen --fix 3 测 |
| 222 | 翻译器 3 题（py→ft） | parse 过 | ✅ `ft translate` 现行 **5 题**（test_translate 26 项，5/5 逐字节同 Python 输出） |

## 批次 J3 — 库/C/工程（223–228）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 223 | C 实现 Read/Write 或明确子集 | 测试或文档 | ✅ C 后端 `Read`/`Write` 已实现（C_LIMITS「已补」清单，142/142 文件组） |
| 224 | C `Now`/`FmtTime` 或保持拒绝 | 一致 | ✅ C `Now`/`FmtTime`/`Since` 已补（C_LIMITS「已补」清单，与 VM/ftvm 对齐） |
| 225 | `JsonP` 嵌套/转义边角 | 测试 | ✅ `test_floatbox::test_jsonp_nested_float_text` 等 JsonP 专项（嵌套/文本标签/串值不误装） |
| 226 | 覆盖清单（语句级） | 表 | ✅ `ft_docs/COVERAGE.md` 语句级清单（每形态标 covered + 挂测试名，ROADMAP30_E #141） |
| 227 | CRLF/路径测试 | 测试 | ✅ `test_crlf_paths` 8 项（roundtrip/App 保 CRLF/空格路径/`Lines` 剥 `\r`） |
| 228 | Invariants 一键 | 脚本 | ✅ `ft_bench/run_invariants.py` 挂 acceptance2（`run_invariants` 门） |

## 批次 J4 — 语言甜点（229–234）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 229 | `for i in 0..n` | 测试 | ✅ `for` 糖落地（test_sugar + diff `for_sugar` 例，`Rg(n)`/`Rg(a,b)`） |
| 230 | `Or(a,b)` | 测试 | ✅ `Or` null 回退落地（live `Or(0,7)=0`、diff `or_default` 例） |
| 231 | `Swap` 原语 | 可选 | ✅ 无需原语——多赋值交换 `a,b=b,a` 覆盖（`test_multi::test_multi_swap`），可选项不实现 |
| 232 | 递归深度可读错误 | 测试 | ✅ `recursion limit: 256` 可读 FTError（三测覆盖，ROADMAP30 #15） |
| 233 | int64 溢出说明 | SPEC | ✅ SPEC 整数范围+跨端溢出差分（ROADMAP30_E #130，C_LIMITS int64 注） |
| 234 | fmt 顶层脚本保形 | 幂等 | ✅ `test_fmt` 顶层脚本 3 项（ROADMAP30_C #65：裸脚本/多返回/记录字段幂等且 run 保持） |

## 批次 J5 — 发布 1.3（235–240）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 235 | CHANGELOG 1.3.0 | 齐 | ✅ `CHANGELOG.md` `## 1.3.0 — 2026-12-18` 段在（ROADMAP30_G #205） |
| 236 | SPEC 抽查 15 语义 | 一致 | ✅ 固化 `test_toolchain::test_spec_15_semantics_spotcheck`（ROADMAP30_G #206） |
| 237 | PERF 更新 | 表 | ✅ `ft_docs/PERF.md`（perf_quick/perf_deep 四后端表，优化后口径已刷） |
| 238 | 便携包/zipapp | 可 run | ✅ `ft_bench/build_portable.py` + `ft pack`→`.ftpack` 可 `ft run`（ROADMAP30_B #58） |
| 239 | 站点+AGENT_CARD 同步 | 一致 | ✅ `site/index.html` 142/142 口径 + AGENT_CARD 内建清单/陷阱/CLI 模式与 live 同步 |
| 240 | ACCEPTANCE_V3 | 全绿 | ✅ 现行总验收 = `ACCEPTANCE_ECOSYSTEM` E1–E10 + acceptance2 全绿（ROADMAP30_F #180 / G #210 同款口径） |

## 统筹

1. J1 一次决议（同批改 VM/JS/C+文档）  
2. J2 生成与黄金样例  
3. J3–J5  

子任务 → 统筹实测 → 勾表。
