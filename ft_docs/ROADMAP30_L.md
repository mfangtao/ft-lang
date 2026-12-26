# FT 接下来 30 项（第十二轮 · 解析修复与工程化）

优先：L8 真解析 bug、diff-40、acceptance 并表。

## 批次 N1 — 解析与语义修复（331–336）【最高】

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 331 | L8：map 字面量后 `{` 块 | `T G({"a":1},"a",0)>0{...}` 可解析 | ✅ 探针 PARSE_OK；LIMITS L8 FIXED（`parse_primary` 表达式位 `{` 恒 map）；`test_parse_maps.py` |
| 332 | `V x [{"a":1}]{...}` 类列表+块 | 测试 | ✅ 探针 PARSE_OK；LIMITS L8 列出示例；`test_parse_maps.py` |
| 333 | 解析回归 20 例 | 全绿 | ✅ `ft_tests/test_parse_maps.py` **20 项**（acceptance2 挂载） |
| 334 | L7：JS 缺键与 VM 策略统一 | 修或钉死 | ✅ LIMITS L7 钉死硬错 `index get: key not found`；`find_unsupported_builtins`/diff 50 例覆盖；`test_no_stale_backend_gap_claims` |
| 335 | JsonP("2.0") 显示 | 修或 SPEC | ✅ LIMITS/F3/NUMPOLICY 钉死「Y=f 文本省 .0」；`test_floatbox`/`test_jsonp_nested_float_text`；PITFALLS #75 |
| 336 | fuzz 复跑 200 | 0 crash | ✅ 本轮 acceptance2/doctor/CI 文档 `--n 50→200`；实测 seed50 n=200 **crash 0**（clean 107 / clean_err 93） |

## 批次 N2 — 测试扩容（337–342）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 337 | 差分 30→40 | 全绿 | ✅ `test_diff_backend`/`run_diff` **50 例**（超额；`run_c` vcvars 感知 0 skip） |
| 338 | 属性测试 10 条 | 测试 | ✅ `ft_tests/test_props_backends.py` **16 项**（#327 收口后扩至 native，acceptance2 挂载） |
| 339 | med6 完整报告+token | 报告 | ✅ `ft_bench/med6_report.md` + `med6_tokens.json` + `run_med6.py`；`ft stats` 自动发现 |
| 340 | med7：3 题解析/嵌套结构 | 首稿 | ✅ `ft_bench/med7_report.md` + `med7_results.json` + `run_med7.py` |
| 341 | 陷阱卡 76–85 | 补 10 | ✅ PITFALLS **85 条**（本轮补 81–85：别名共享存储 / `F f(x)=?:{` 解析陷阱 / 禁嵌套 F / `for` 糖非 `V in` / Guard fb 急切求值；76–80 已在 K 表 #309 落） |
| 342 | `ft stats` 全套自动发现 | 输出 | ✅ `cmd_stats` 自动发现 golden/med*/translate 等 suite（`test_ft_stats` 断言） |

## 批次 N3 — 工程并表（343–348）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 343 | invariants 并入 acceptance2 | 一行 | ✅ acceptance2 行 `run_invariants`（`run_invariants.py` 20 invariants） |
| 344 | fuzz 并入 acceptance2 | 一行 | ✅ acceptance2 行 `fuzz_small --seed 50 --n 200`（本轮升 200） |
| 345 | CRLF 已在 acceptance 确认 | 勾 | ✅ `test_crlf_paths` 挂 acceptance2（K 表 #314 同源） |
| 346 | `doctor` 加 gate 摘要 | 输出 | ✅ `ft doctor` gates 段：run_diff（动态计数，现 52） / invariants 20 / fuzz n=200 / acceptance2 full（`cmd_doctor`） |
| 347 | 便携包/zipapp 重建 | 可 run | ✅ `ft/dist/ft.pyz` + `dist/ft-portable.zip`；`test_dist_artifacts_fresh` 防过期（K 表 #316/#317） |
| 348 | CONTRIBUTING 装箱分发点 | 文档 | ✅ CONTRIBUTING 装箱/分发点 + Numeric/boxing policy 节（K 表 #328） |

## 批次 N4 — 语言扩展（349–354）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 349 | `for i in 0..n` | 测试 | ✅ `for` 糖 → `V i Rg(n)`；`test_sugar_131` + diff `for_sugar` + PITFALLS #84 |
| 350 | `Or(a,b)` | 测试 | ✅ 内建 `Or` 仅 null 回退；`test_guard`/diff `or_default` + PITFALLS #78 |
| 351 | `fmt --diff` | 输出 | ✅ CLI `ft fmt --diff`（`cmd_fmt`；TOOLCHAIN 命令表） |
| 352 | C Read/Write 子集或保持拒绝 | 测试/文档 | ✅ C 后端 Read/Write 子集落地（C_LIMITS §2·§3 + `test_c_*`；#224 同源） |
| 353 | WASM 评估一页 | 文档 | ✅ `ft_docs/WASM.md`（评估/子集/9 程序） |
| 354 | LSP 诊断草图 | 文档或最小实现 | ✅ `ft/lsp.py` 全量（publishDiagnostics + 多文件归属 + formatting/references/rename/signatureHelp/definition/hover/completion/codeAction/documentSymbol/workspace/symbol）；LSP.md |

## 批次 N5 — 发布 1.3.1（355–360）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 355 | CHANGELOG 1.3.1 | L8+bugfix | ✅ CHANGELOG 含 1.3.1 段（L8+bugfix）；现行 1.4.7 |
| 356 | LIMITS 更新（L8 关闭） | 文档 | ✅ LIMITS L8 **FIXED**（见 F3） |
| 357 | ACCEPTANCE_V5 | 全绿 | ✅ `ft_docs/ACCEPTANCE_V5.md`（1.3.1 / P1–P2 归档） |
| 358 | 站点/AGENT_CARD 小同步 | 一致 | ✅ site + AGENT_CARD 与 1.3.1+ 语义一致（后续 1.4.x 持续同步） |
| 359 | PERF 复测 | 表 | ✅ `ft_docs/PERF.md` + perf_gate（fib22 进程内门禁） |
| 360 | 开发者补丁说明 | 一页 | ✅ `ft_docs/RELEASE_1_3_1.md`（一页 Developer Release Notes） |

## 统筹

1. **N1 必须绿**（真实代码会踩）  
2. N2 测试  
3. N3–N5  

子任务 → 统筹实测 → 勾表。
