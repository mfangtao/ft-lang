# FT 接下来 30 项（第十轮 · 242 打穿 + 1.3 收官）

## 批次 L1 — 数值语义打穿（271–276）【最高优先】

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 271 | 242：JS float 装箱 `FT_fl` | `f(7,2.0)=3.5` | ✅ `FT_fl` 装箱，`test_floatbox`（24 项）+ diff `rounding` 例三后端一致 |
| 272 | `Y(2.0)=="f"` VM=JS=C | 测试 | ✅ `test_floatbox` 断言 VM/JS/C 均 `f`，diff 50/50 覆盖 |
| 273 | 算术传播装箱（+ - * % /） | 测试 | ✅ `test_floatbox` 运算传播组（float 参与结果仍 `f`） |
| 274 | 打印/JsonS 对装箱正确 | 测试 | ✅ LIMITS L5 文本形态已文档化（`Y`=`f` 打印 `2`），`test_floatbox`/diff `jsons` 固化 |
| 275 | NUMPOLICY 标记「已实现」 | 文档 | ✅ NUMPOLICY §2/§3/§5 全标 **FIXED**（2026-12-25 live 文档清理） |
| 276 | test_semdec_j1 + diff 全绿 | 回归 | ✅ `ft_tests/test_semdec_j1.py` 挂 acceptance2 + `run_diff` 50/50 |

## 批次 L2 — 语言甜点（277–282）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 277 | `Rg(a,b)` 两参范围 | 测试或钉死 | ✅ `Rg(a,b)`→`[a..b)`（AGENT_CARD/DIFF `for_sugar`/SPEC 一致） |
| 278 | `for i in 0..n` | 测试 | ✅ `for` 糖落地（`test_sugar` + diff `for_sugar`；`for i in a..b`→`Rg(a,b)`） |
| 279 | `Or(a,b)` | 测试 | ✅ diff `or_default`：`Or(0,5)=0`（仅 null 回退） |
| 280 | 科学计数法 `1e-3` | 解析 | ✅ lexer 支持（AGENT_CARD 表达式行 + SPEC 词法 + `test_spec_15` 抽查） |
| 281 | 递归深度可读错误 | 测试 | ✅ `recursion limit: 256` 可读 FTError（`test_errors_matrix`） |
| 282 | int64 溢出说明 | SPEC | ✅ SPEC「整数范围」节：VM 任意精度 / C int64 / JS 2^53 |

## 批次 L3 — 质检补漏（283–288）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 283 | CRLF/带空格路径测试 | 测试 | ✅ `test_crlf_paths` 8 项 + CI 三平台 |
| 284 | fmt 顶层脚本保源形 | 幂等 | ✅ `test_fmt` 脚本幂等 3 项（#65）+ props P1 随机不变量 |
| 285 | VM `{1,true}` 键合并说明/修 | 文档或修 | ✅ 文档化（LIMITS 不修）：PITFALLS #65 + AGENT_CARD Numeric policy 注 |
| 286 | C 内置白名单自动同步 | 测试 | ✅ `test_c_builtin_whitelist_sync` 锁 BUILTINS==C_BUILTIN_NAMES 142/142（I 表 #257） |
| 287 | 覆盖清单更新（含 return） | 表 | ✅ `ft_docs/COVERAGE.md` 26 行全 covered（含 return 路径） |
| 288 | 陷阱卡 61–70 | 补 10 | ✅ PITFALLS 已 **77 条**（超 61–70；#65 键合并在列） |

## 批次 L4 — 工程与生成（289–294）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 289 | med5 3 题（浮点/map） | 首稿 | ✅ `ft stats` med5 **3/3** + med5_report |
| 290 | `ft stats` 含 translate | 输出 | ✅ `ft_bench/run_translate_results.py` 落盘 `translate_results.json`（5 题 stdout 逐字节对拍），stats 自动发现 `translate 5/5`；`test_ft_stats` 断言 |
| 291 | `ft doctor` 加 invariants 行 | 输出 | ✅ doctor gates 段有 `run_invariants.py 20 invariants` |
| 292 | 便携包/zipapp 重建 | 可 run | ✅ `ft_bench/build_portable.py` + `dist/ft-portable.zip` |
| 293 | site 1.3 特性 | 更新 | ✅ site/index.html「1.3 新特性 / What's new in 1.3」节 |
| 294 | 性能微基准复测 | PERF | ✅ `ft_docs/PERF.md`（fib/sum/str × 四后端，随 VM 优化持续刷新） |

## 批次 L5 — 发布 1.3（295–300）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 295 | CHANGELOG 1.3.0 定稿 | 齐 | ✅ CHANGELOG.md 1.3.0 条目（`ft changelog --check` 通过） |
| 296 | SPEC 抽查 15 语义 | 一致 | ✅ `test_spec_15_semantics_spotcheck`（G 表 #206） |
| 297 | AGENT_CARD / PROMPT 同步 | 一致 | ✅ `prompt_card.txt`/`PROMPT.md` 与当前语义对齐（`1==true`→false、return/break/continue、`+=`、Srt/Flt/Mp、类型严格键、闭包）+ `test_prompt_cards_semantics_sync` 固化 |
| 298 | ACCEPTANCE_V3 | 全绿 | ✅ ACCEPTANCE_V3 口径 = ACCEPTANCE_ECOSYSTEM（H/G 表归档注） |
| 299 | ARCHIVE 总验收报告 | 归档 | ✅ `ft_docs/ARCHIVE_V6.md` |
| 300 | 发布说明（给开发者） | 一页 | ✅ `ft_docs/RELEASE_1_3.md`（+ RELEASE_1_3_1 / RELEASE_1_4） |

## 统筹

1. **L1 必须绿**（正确性）  
2. L2/L3 并行  
3. L5 收官  

子任务 → 统筹实测 → 勾表。
