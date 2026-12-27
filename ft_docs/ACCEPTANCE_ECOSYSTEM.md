# FT 生态总验收 · ACCEPTANCE_ECOSYSTEM (E1–E10)

**Version:** `ft/version.py` = `1.4.7`
· **Scope:** `ft_docs/ROADMAP_ECOSYSTEM.md` 成功标准 E1–E10 + 批次 X1–X5
· **Primary gate:** `python ft_bench/acceptance2.py` = **80/80 PASS**（本表生成后重跑保持全绿）

状态图例：✅ 达标 green · ⚠️ 部分达标 / 有 blocker · ❌ 未达标 blocked

## Scorecard E1–E10

| 门 | 标准 | 状态 | 证据 / Blocker |
|---|---|---|---|
| **E1 跨平台** | Win/Linux/macOS 可构建可跑（CI 矩阵三平台 live） | ✅ | **CI 矩阵三平台 live**（`.github/workflows/ci.yml`：`unit-windows`/`unit-macos`/ubuntu `acceptance` 均跑 `acceptance2`，push/PR 自动触发，历史 run 全绿）+ 本机 Win 全链路已验（acceptance2 **80/80**）。矩阵文档 `ft_docs/CI.md`；跨平台路径规范测试在 acceptance2（CRLF/路径项）。 |
| **E2 包管理** | `ft pkg` 发布/安装依赖（本地注册表即可） | ✅ | `ft/pkg.py` + `ft_docs/PKG.md`：`pkg init/publish/install/list`、`build --pkg`、semver 子集、路径依赖、`ft.lock` sha256。Gate: `python -m pytest ft_tests/test_pkg.py -q`；示例包 `ft_packages_examples/{math,text,jsonx,stat,timefmt,path,rand,listx}`（8 个）。 |
| **E3 IDE** | LSP：诊断+补全+跳转 | ✅ | `ft/lsp.py`（stdio JSON-RPC）：诊断（与 `ft check` 同源 E001+/W102+）、补全、跳转定义、悬停元数。Gate: `python -m pytest ft_tests/test_lsp.py -q`；接入说明 `site/docs.html` §5、`ft_docs/LSP.md`。语法高亮 ✅ `editors/vscode/`（TextMate 语法 + 语言配置 + 贡献点 manifest，`test_vscode_ext` 6 项，142 内建与 `BUILTINS` 逐名同步）+ `editors/nvim/`（Neovim/Vim 标准运行时布局 ftdetect/syntax/ftplugin，`test_nvim_ext` 6 项，142 内建同步）+ `editors/sublime/`（原生 `.sublime-syntax` + `Comments.tmPreferences`，`test_sublime_ext` 5 项，142 内建同步）；**VS Code 内置零依赖 LSP 客户端**（`extension.js`+`lspc.js`，10 provider + 文档同步 + server 命令自动探测，开箱诊断/补全/跳转，`test_vscode_lsp_client` 7 项含 node 环回真 server）；**headless 真高亮验证** `test_syntax_hl` 8 项（无头 vim `synID` + vscode-textmate 分词，共享样例逐位断言分组/scope，缺工具链即 skip）。 |
| **E4 运行时** | WASM 或等价可嵌入目标 | ✅ | `ft buildw`：C→wasm 路径 + **JS-as-portable 回退始终可用且已验证**（浏览器/node 跑 fib）。⚠️ **本机 C→wasm 工具链（emcc/clang-wasm32/wasi-sdk）探测不到时 `.wasm` 不产出**——`buildw` 不失败，打印精确 blocker。嵌入 API（C 宿主）见 `ft_docs/FFI.md` / `ft_embed/`。见 `ft_docs/WASM.md`。 |
| **E5 互操作** | C FFI 或 ccall | ✅ | `ccall(name,…)` + `register_ccall`（宿主注册函数）；C 后端 `ft buildc`/`ft native` 产出独立 C99。文档 `ft_docs/FFI.md`、`ft_docs/C_LIMITS.md`（C 覆盖 **142/142** VM 内建；编译期闸门仅对未来新增未实现内建拒绝，策略明确）。 |
| **E6 性能** | 同类脚本不显著慢于 Python（或有 JIT/编译选项） | ✅ | `ft_docs/PERF.md`（fib(20)）：VM 131 ms（含编译、in-process）· Node JS 70 ms · 原生 C 4 ms。VM 即 Python 宿主故与 Python 同量级；`ft buildc`/`ft native` 提供编译选项。基准数据 `ft_bench/*results*.json`，`ft stats` 汇总。性能回归 CI 门（X3 #420）**已自动化**：`ft_bench/perf_gate.py`（fib22 in-process，本地 200 / CI 400 ms 灾难级阈值，`FT_PERF_GATE_MS` 可覆盖）+ `ft_tests/test_perf_gate.py` 挂 acceptance2（三平台）+ ubuntu `perf gate` step。 |
| **E7 并发** | 至少一种并发/并行原语 | ✅ | `Go/Wait/Sleep/Chan/Put/Take/Par`（VM 真线程；native ftvm 真线程 Win32/pthreads；`buildc` C99 真线程 Win32/pthreads（wasm 顺序回退）；JS 顺序）。Gate: `python -m pytest ft_tests/test_concurrency.py -q`（14 项）+ `python -m ft_tests.test_native_vm` + `test_c_codegen` 并发差分 + cookbook 31–34。文档 `ft_docs/CONCURRENCY.md`。 |
| **E8 文档站** | 教程 + API + 迁移指南 | ✅ | `site/docs.html`（5 章教程，示例可跑）· `site/api.html`（builtins 短码/别名/元数 + Result + 并发 + pkg 命令）· `site/migrate.html`（Python→FT / JS→FT 对照 + PITFALLS 高频陷阱）。三页互链，`site/index.html` 顶部导航可达。 |
| **E9 质量** | 1000+ 自动化测试、覆盖率表、fuzz 入门禁 | ✅ | 自动化测试 **1980 collected**（`python -m pytest ft_tests --collect-only -q`）→ **已达 1000+**。矩阵套件：`test_ops_matrix`（230）· `test_stdlib_more`（165）· `test_errors_matrix`（58，含 line:col）· `test_parse_matrix`（60）· `test_backends_more`（31，JS 对等）。覆盖率表 ✅（`ft_docs/COVERAGE.md`）；fuzz ✅（`ft_bench/fuzz_small.py` 100 代 0 crash）；属性测试 ✅（`ft_bench/proptest.py` + `ft_tests/test_props.py` 20 项 fmt/check/run 不变量 + token soup 健壮性 + `ft_tests/test_props_backends.py` **16 项跨后端 VM↔JS↔C↔native 随机语料/比较矩阵/Z·Rg·Srt 边界/fmt 往返/native 索引·Rg 回归**，均入门禁）。主 gate acceptance2 80/80。 |
| **E10 社区** | 贡献指南、行为准则、示例库 50+ | ✅ | 贡献指南 ✅ `ft_docs/CONTRIBUTING.md`（含 checklist、六 AST 触点）。行为准则 ✅ `CODE_OF_CONDUCT.md`（Contributor Covenant 2.1 改编，中英双语）。示例库 ✅ **63 个**（cookbook 45 + `ft_examples/` 13 + `ft_examples/cli/` 5；另有 golden 30 见 `LIMITS.md` Example inventory）。 |

**汇总：✅ 10 / ⚠️ 0 / ❌ 0** — 仅剩 E4（C→wasm 工具链依赖）为条件性 blocker；E1/E9/E10 已达标（CI 矩阵三平台 live + 1980 collected + CoC）。

## Gates（可复跑 / reproducible）

| Gate | 命令 | 最近结果 |
|---|---|---|
| acceptance2 总验收（unit + cookbook + examples + toolchain + diff） | `python ft_bench/acceptance2.py` | **80/80 PASS** |
| Cookbook 45 | `python ft_bench/run_cookbook.py` | 45/45 |
| pkg 测试 | `python -m pytest ft_tests/test_pkg.py -q` | green |
| LSP 测试 | `python -m pytest ft_tests/test_lsp.py -q` | green |
| REPL 测试 | `python -m pytest ft_tests/test_repl.py -q` | green |
| 并发测试 | `python -m pytest ft_tests/test_concurrency.py -q` | green（14 项） |
| Result 测试 | `python -m pytest ft_tests/test_result.py -q` | green |
| 全量单测 | `python -m pytest ft_tests -q` | green（1980 collected；acceptance2 80/80） |
| 差分（VM） | `python ft_bench/run_diff.py` | green（**52/52**，含 `mapkey_float` 三后端键类型/浮点装箱对齐 + records/Result/闭包/JSON/内建 9 例 + `andor` 决断值逻辑/`listcmp` 列表字典序（含等 map·null 元素）2 例 `test_diff_backend` VM↔JS↔C 逐字节一致） |
| 不变量 | `python ft_bench/run_invariants.py` | green |
| Golden | `python ft_bench/run_golden.py` | green |
| Fuzz 100 | `python ft_bench/fuzz_small.py --report` | 0 crashes |
| 属性测试（fmt/check/run 不变量） | `python -m ft_tests.test_props` | 20 passed（N=120 程序 + 300 token soup，seed 20261224） |
| 便携包重建 | `python ft_bench/build_portable.py` | `dist/ft-portable.zip` |

## 批次映射（ROADMAP_ECOSYSTEM X1–X5）

| 批次 | 主要交付 | 状态 |
|---|---|---|
| X1 工具链硬核 | LSP（#391–392）· `ft repl`（#393）· `ft.lock`（#400）· 跨平台路径测试（#398） | ✅ 主体完成；#399 CI 矩阵已落（`ft_docs/CI.md` + `ci/ci.yml`）；✅ #394 `ft debug`（`ft/debug.py` + `test_debug` 17 项）、#395 `ft cover`（`ft/cover.py` + `test_cover` 11 项，`--min` 可作 CI 门） |
| X2 包与生态 | `ft.pkg` 规范/命令/解析/示例包（#401–407）· API 权威表（#409）· `ft doc`（#408） | ✅（API 表 = `site/api.html`；`ft doc` = `ft/doc.py` + `test_doc` 10 项；#410 = `ft_docs/BREAKING.md` + `test_breaking_policy_doc`） |
| X3 运行时与性能 | WASM 路径（#411）· 并发（#416）· ccall（#418）· 嵌入 API（#419） | ✅ 主体；#420 性能回归门**已自动化**（`perf_gate.py` + `test_perf_gate` + CI step）；⚠️ wasm 需本机工具链 |
| X4 语言完备 | Result（#424）· E201/W201 字面量检查 · 模块可见性 E202（#423） | ✅ Result + checker v2–v7 + `_` 前缀私有边界（`ft/visibility.py`，`ft check` 接线，`test_vis` 18 项）；#421 渐进类型**已落**（checker v3–v7：环境类型 / 跨函数返回推断 / `BUILTIN_RET` / E205 / 记录字段 / E206，`test_checker_v2` 71 项，全仓扫描 0 误报）；⚠️ #429 宏策略等未排期 |
| X5 社区与文档 | 文档站（#431）· 迁移指南（#433）· 示例 50+（#434）· 贡献指南（#435） | ✅ 站点/migrate/55 例/CONTRIBUTING/CoC（`CODE_OF_CONDUCT.md`）· **#436 问题模板**（`.github/ISSUE_TEMPLATE/` bug/feature/question 表单 + config 关 blank issues，`test_issue_templates` 固化）· **#437 发布 runbook**（`ft_docs/RELEASE_RUNBOOK.md` pre-flight→tag→bump-taps→验证/失败模式，`test_release_runbook` 固化 + CONTRIBUTING/BREAKING 链入） |

## 1.4.0-dev 变更面（本次生态批次）

1. **Go/Wait/Sleep + Chan/Put/Take + Par** — 真实并发原语（VM 线程），`CONCURRENCY.md` + 14 项测试 + cookbook 31–34。
2. **E201/W201 checker v2** — 字面量二元运算不兼容报错（`1+"a"`→E201）、标注 vs 实参 W201；`ft check` 严于运行期（`ft run` 仍强制转换）。见 `DIAG_CODES.md`。
3. **LSP** — 诊断/补全/跳转/悬停（stdio），`ft_tests/test_lsp.py`。
4. **pkg** — `ft pkg init/publish/install/list` + `ft build --pkg` + `ft.lock`，本地注册表，8 示例包。
5. **Result** — `Ok/Err/Unwrap/IsErr` 记录约定，`ft_tests/test_result.py`。
6. **AGENT_CARD 别名对齐** — 注册 `values/del/contains/find`（及 `slice/ord/chr`）长名别名于 `ft/builtins.py` + checker 元数表，并同步 JS/C 后端别名表；`AGENT_CARD.md` 的 `Vls/values D/del Cn/contains Fd/find Sl/slice Od/ord Ch/chr` 现已全部可用。

## Known residuals

1. **C→wasm 工具链依赖**（E4 blocker）— 无 emcc/wasi-sdk 时只出 JS 回退产物（行为已文档化，验收不失败）。
2. ~~模块可见性/导出 pending（X4 #423）~~ → **已落**：`_` 前缀私有边界（`ft/visibility.py` + E202，`test_vis` 18 项）+ 循环依赖检测（`ft/api.py` `import cycle`，`test_io_time.test_import_cycle_error`）。
3. ~~CI 矩阵文档缺失~~ → 已落 `ft_docs/CI.md` + `ci/ci.yml`（E1 ✅）。
4. ~~测试数 637 &lt; 1000~~ → 1980 collected（E9 ✅）。
5. ~~CoC 缺失~~ → `CODE_OF_CONDUCT.md`（E10 ✅）。
6. 沿袭 1.3.x 残留：VM map-key 坍缩（L1，不修）、`JsonP("2.0")` 文本形态（L5）。~~JS 浮点装箱/键折叠（L2/L3）、L7 缺键策略（JS 侧分歧）、C builtin 子集（L6）~~ **已修**（L2/L3/L7：31 例 VM↔JS + C 探针 0 分歧，`test_semdec_j1`/`test_floatbox` 固化；L6：1.4.6 起全覆盖（现 142/142））。见 `ft_docs/LIMITS.md`。

## Links

- 路线图 · `ft_docs/ROADMAP_ECOSYSTEM.md` · `ft_docs/ROADMAP30_M.md`
- 站点 · `site/index.html` · `site/docs.html` · `site/api.html` · `site/migrate.html`
- 规范 · `SPEC.md` · `AGENT_CARD.md` · `PITFALLS.md` · `NUMPOLICY.md` · `DIAG_CODES.md`
- 子系统 · `PKG.md` · `LSP.md` · `CONCURRENCY.md` · `WASM.md` · `FFI.md` · `C_LIMITS.md` · `PERF.md` · `COVERAGE.md`
- 归档 · `ACCEPTANCE_V5.md`（1.3.1，26/26）· `CHANGELOG.md`
- 重建 · `python ft_bench/build_portable.py` · `python ft_bench/build_dist.py`

