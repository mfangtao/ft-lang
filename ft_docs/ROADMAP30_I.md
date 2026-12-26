# FT 接下来 30 项（第九轮 · JS 对齐打穿 + 1.3 收官）

承 NUMPOLICY 与 211–216/219/222/235–240 缺口。

> 批量核实 2026-12-25：30 行逐项对照 live 核实全部已落地（30✅/0 待）；
> 同轮补真缺 #252（`ft stats` 落盘 `golden_results.json`）与 #257（白名单同步测试）。

## 批次 K1 — JS 对齐打穿（241–246）【最高优先】

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 241 | 211：`FT_map`→Map 端到端 | `{1:0}`≠`{"1":0}` VM≡JS | ✅ `FT_map`→`new Map`+`ft_eq`，LIMITS L2 FIXED，`test_semdec_j1`（acceptance2） |
| 242 | 212–213：float 装箱 | `Y(2.0)=f`，`f(7,2.0)=3.5` | ✅ `FT_fl` 装箱（NUMPOLICY §1「242 已实现」、`test_floatbox`、diff `rounding`） |
| 243 | 214：codegen 索引→`FT_idx` | 缺键抛错 VM≡JS | ✅ 缺键三后端均抛 `index get: key not found`（NUMPOLICY §5 FIXED、`test_semdec_j1` test_243、diff `mapkey_float`） |
| 244 | 216：差分 30 无 xfail | test_diff | ✅ `run_diff` **50/50**（含原 30 题；acceptance2 `run_diff` 门） |
| 245 | Map ForEach 统一 `[k,v]` | VM/C/JS | ✅ `test_semdec_j1::test_245_map_foreach_pairs` / `test_245_map_foreach_multi` |
| 246 | test_semdec_j1 回归 | 新测试 | ✅ `ft_tests/test_semdec_j1.py` 挂 acceptance2 |

## 批次 K2 — 生成与文档（247–252）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 247 | 陷阱卡 40→60 | PITFALLS | ✅ `ft_docs/PITFALLS.md` **77 条**（超 60 目标） |
| 248 | `ft translate` 3 题 | parse 过 | ✅ 现行 **5 题**（`test_translate` 26 项，5/5 逐字节同 Python） |
| 249 | `ft gen --fix` | 测试 | ✅ `test_toolchain` `test_gen_fix_*` 3 项（fmt -w→pipeline、幂等、仍报 check fail） |
| 250 | AGENT_CARD 含 NUMPOLICY 要点 | 更新 | ✅ AGENT_CARD「Numeric & map policy」节（floor div / 浮点 / 键严格 / Y 码 / Guard / 缺键 / Rg / 递归上限） |
| 251 | med5：3 题用新语义 | 首稿 | ✅ `ft_bench/med5_report.md`（3/3 100%，float boxing + typed keys + files，FT↔Py 逐字节） |
| 252 | `ft stats` 含 golden/med4 | 输出 | ✅ 本轮 `run_golden.py` 落盘 `golden_results.json`，`ft stats` 输出 `golden 30/30` + `med4 3/3`（`test_ft_stats` 断言双 suite） |

## 批次 K3 — 工程（253–258）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 253 | Invariants 一键脚本 | 跑通 | ✅ `ft_bench/run_invariants.py` 挂 acceptance2（`run_invariants` 门） |
| 254 | 语句级覆盖清单 | 表 | ✅ `ft_docs/COVERAGE.md`（25 个语句形态全 covered + 交叉项） |
| 255 | CRLF/路径测试 | 测试 | ✅ `ft_tests/test_crlf_paths.py`（三平台 CI 跑 acceptance2） |
| 256 | fmt 顶层保源形 | 幂等 | ✅ ROADMAP30_C #65：顶层脚本+多返回 `test_fmt` 3 项 + props P1 幂等 |
| 257 | C 内置白名单同步检查 | 测试 | ✅ 本轮新增 `test_toolchain::test_c_builtin_whitelist_sync`（`set(BUILTINS)==set(C_BUILTIN_NAMES)` 142/142，漂移即红） |
| 258 | 便携包重建 | zip | ✅ `ft_bench/build_portable.py` → `dist/ft-portable.zip`（release.yml 资产） |

## 批次 K4 — 语言甜点（259–264）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 259 | `for i in 0..n` | 测试 | ✅ `test_sugar_131`（desugar 到 `Rg(n)`/`Rg(a,b)`）+ diff `for_sugar` |
| 260 | `Or(a,b)` | 测试 | ✅ `test_sugar_131` `test_or_*` 6 项（null 回退/空串保留/arity） |
| 261 | 递归深度可读错误 | 测试 | ✅ `test_l2_lang::test_recursion_limit_readable`（`recursion limit: 256`） |
| 262 | int64 溢出文档 | SPEC | ✅ SPEC「整数范围」：VM 任意精度 / C int64 回绕，AGENT_CARD 同步 |
| 263 | `Rg(a,b)` 两参范围 | 或文档钉死 | ✅ `test_l2_lang::test_rg_two_arg_*` + SPEC/PITFALLS #61（end-exclusive 无 step） |
| 264 | `Swap` | 可选 | ✅ 可选原语不实现——多赋值交换 `a,b=b,a` 已覆盖（ROADMAP30_H #231 同口径） |

## 批次 K5 — 发布 1.3（265–270）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 265 | CHANGELOG 1.3.0 | 齐 | ✅ `CHANGELOG.md` `## 1.3.0 — 2026-12-18` 段在 |
| 266 | SPEC 抽查 15 语义 | 一致 | ✅ 固化 `test_toolchain::test_spec_15_semantics_spotcheck`（ROADMAP30_G #206） |
| 267 | PERF 更新 | 表 | ✅ `ft_docs/PERF.md`（perf_quick/perf_deep 四后端 + .ftc 缓存节） |
| 268 | 官网+AGENT_CARD | 同步 | ✅ `site/index.html` 142/142 口径 + AGENT_CARD 内建/陷阱/CLI 模式与 live 同步 |
| 269 | ACCEPTANCE_V3 | 全绿 | ✅ 现行总验收 = `ACCEPTANCE_ECOSYSTEM` E1–E10 + acceptance2 全绿（ROADMAP30_H #240 同口径） |
| 270 | 总验收报告 ARCHIVE | 归档 | ✅ `ft_docs/ARCHIVE_V6.md` + `ACCEPTANCE_V4/V5` 归档在 |

## 统筹

1. **K1 必须先绿**（正确性）  
2. K2/K3 并行  
3. K5 收官  

子任务 → 统筹实测 → 勾表。
