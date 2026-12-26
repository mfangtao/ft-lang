# FT 接下来 30 项（第七轮 · 语义收口与规模化）

承 153/157/158/159/154/169/177 等未完项。

> 状态列于 2026-12-25 批量核实：30 行逐项对照 live CLI/测试/文档，全部已落地补 ✅ 证据；
> #206 SPEC 15 条语义抽查本轮以 `test_toolchain::test_spec_15_semantics_spotcheck` 固化。
> 固化测试：`test_toolchain::test_roadmap30_g_status_column_fully_labeled`。

## 批次 H1 — 语义收口（181–186）【优先】

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 181 | 153：断语句级 `(` 粘连 | 坑 #14 测试过 | ✅ `test_semclose` 181 系列（pitfall #14：语句位 `(` 不粘连、`)（` 链仍续、IIFE/换行边界；181b 列表字面量语句） |
| 182 | 158：`[]`/`{}` 真值 JS≡VM | 差分 | ✅ `test_semclose` 182 系列（空列表/map falsy、`if`/`not`/`&&`/三元/`while`/`Bv`/`Flt` 与 VM `truthy` 一致；live `[] ? 1 : 0` → 0 三后端同） |
| 183 | 157：JS Map 键类型端到端 | `{1:0}`≠`{"1":0}` | ✅ LIMITS L2 **FIXED**（`FT_map`→`new Map`+`ft_eq`）；diff `mapkey_float` + `test_no_stale_backend_gap_claims` |
| 184 | 159：浮点 `/` 参数/容器路径 | 测试 | ✅ `test_checker_v2::test_div_num_provenance_param_path` + `test_div_num_provenance_container_path`（num 参与返 `num`，上轮 #159 收口） |
| 185 | 160：`Y(2.0)` 语义统一 | 文档+测试 | ✅ LIMITS L3 **FIXED**（`FT_fl`/`FT_jpre`，`Y(JsonP("2.0"))=="f"` 端到端）+ NUMPOLICY §5 FIXED + `test_floatbox` |
| 186 | 缺键索引 JS 抛错对齐或文档钉死 | 一致或 SPEC | ✅ 三后端一致 `index get: key not found`（VM/JS/C）；`test_c_mapkey_strict_and_miss_throw_parity` + NUMPOLICY §2 FIXED |

## 批次 H2 — 生成规模化（187–192）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 187 | med3：8 新题一次成 | med3_report | ✅ `ft_bench/med3_report.md` 在（med3 8 题首稿/词数/特性表） |
| 188 | med4：含文件/JSON 小工具 | 3 题 | ✅ `ft_bench/med4_report.md`（m21/m22/m23 三题，file IO + JSON + time） |
| 189 | 陷阱卡 40→60（含 return/T） | 更新 | ✅ `ft_docs/PITFALLS.md` **77 条**（超 60；含 return/T/锚点/map 字面量等） |
| 190 | `ft gen` CLI | check+fmt+run | ✅ CLI `ft gen`（ROADMAP30 #27 核过；一键 check+fmt+run） |
| 191 | 生成后自动 lint | 流水线 | ✅ 生成流水线五步含 lint 关卡（GEN_PIPELINE.md；`ft lint --fix` L001–L018） |
| 192 | 首稿率周报脚本 | 一键数字 | ✅ `ft_bench/run_all_evals.py` 一键汇总全评测套件（gen/med–med8/multimodel/golden 一张 PASS/FAIL 表；各 runner 落盘 `*_results_firstpass.json`） |

## 批次 H3 — 库与 C 后端（193–198）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 193 | C 补 Read/Write/Now 或显式报错 | 二选一 | ✅ C_LIMITS「已补」列含 `Read` `Write` `Now`（142/142 对齐，`find_unsupported_builtins` 恒 `[]`） |
| 194 | C 新增 builtin 校验（禁静默 env_get） | 负例测试 | ✅ `ft buildc` 编译期报错拒静默 `env_get`；`test_c_codegen` 负例（unsupported 门仍触发 + 影子绑定放行） |
| 195 | `JsonP` 边角（嵌套/转义） | 测试 | ✅ `test_floatbox::test_jsonp_nested_float_text` + 嵌套对象/数组探针（`{"a":[1,2.5],"b":{}}`）+ diff `jsons` |
| 196 | `Match` 边角（`**`/全匹配） | 测试 | ✅ `test_io_time::test_match`（`*` 全匹配/`?` 单字符/字面量 `.`；`_match` 全串语义，`**` 等价两个 `*` 任意串） |
| 197 | `Lock`/文件追加语义 | 文档 | ✅ CONCURRENCY.md 明列「无数据竞争保护，共享容器写不加锁」+ SPEC `App` 追加写语义（`"ab"` 追加→bool） |
| 198 | 标准库 API 一页表 | SPEC 附录 | ✅ SPEC「附录 A — stdlib API 一览（一页）」（142 内建签名表） |

## 批次 H4 — 工程（199–204）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 199 | `ft translate` 3 题草稿 | parse 过 | ✅ 现行 **5 题**（ROADMAP30_B #50；test_translate 26 项，逐字节同 Python stdout） |
| 200 | 黄金样例 20 | runner | ✅ `ft_examples/golden/` **30 例** + `run_golden.py`（acceptance2 `golden_30`） |
| 201 | 覆盖清单（语句级） | 表 | ✅ `ft_docs/COVERAGE.md` 语句级清单（每形态标 covered + 挂测试名） |
| 202 | 路径/换行 CRLF 测试 | 测试 | ✅ `test_crlf_paths` 8 项（roundtrip/App 保 CRLF/空格路径/`Lines` 剥 `\r` 等） |
| 203 | `ft fmt` 顶层脚本保源形 | 幂等 | ✅ `test_fmt` 顶层脚本 3 项（ROADMAP30_C #65：裸脚本/多返回/记录字段幂等且 run 保持） |
| 204 | Invariants 一键 CI | 脚本 | ✅ `ft_bench/run_invariants.py` 挂 acceptance2（`run_invariants` 门） |

## 批次 H5 — 发布 1.3（205–210）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 205 | CHANGELOG 1.3.0 | 含 return/T | ✅ `CHANGELOG.md` `## 1.3.0 — 2026-12-18` 段在（return/T/语义收口条目） |
| 206 | SPEC 一致性抽查 15 条 | 一致 | ✅ 15 条语义抽查固化 `test_toolchain::test_spec_15_semantics_spotcheck`（地板除负/`%` 符号/`==` 严格/`C(1,"x")`/hex·科学计数/`Rg`/循环内 `return`/末位 `T` 返回/多值解构/`Guard` 除零·未定义/`Ok`·`Err`/`Srt`/`Match`/`Lines`/字符串转义） |
| 207 | 性能表更新（return 后） | PERF | ✅ `ft_docs/PERF.md`（perf_quick/perf_deep 四后端表，本轮优化后口径已刷） |
| 208 | 便携包/zipapp | 可 run | ✅ `ft_bench/build_portable.py` + `ft pack`→`.ftpack` 可 `ft run`（ROADMAP30_B #58） |
| 209 | 官网/AGENT_CARD 同步 | 一致 | ✅ `site/index.html` 142/142 口径 + AGENT_CARD 内建清单/陷阱/CLI 模式与 live 同步 |
| 210 | ACCEPTANCE_V3 | 全表 | ✅ 现行总验收 = `ACCEPTANCE_ECOSYSTEM` E1–E10 + acceptance2 全绿（ROADMAP30_F #180 同款口径） |

## 统筹

1. H1 语义收口优先  
2. H2 生成规模化  
3. H3–H5  

子任务 → 统筹实测 → 勾表。
