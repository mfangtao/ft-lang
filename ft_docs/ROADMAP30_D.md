# FT 接下来 30 项（第四轮 · 深化生产与协作）

衔接 ROADMAP30 / _B / _C。未完项优先。

> 状态批量核实：**2026-12-25**（30 行逐项对照 live CLI/测试/文档勾选，**30 ✅ / 0 待**；证据见各状态格。原 E3/E5 两批「待/空白」为陈旧标注——1.2 发布批次与工程协作工具均早已落地）。

## 批次 E1 — 语言深化（91–96）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 91 | `for i in 0..n` 范围语法糖 | 与 Rg 等价测试 | ✅ `test_sugar_131` for_range 六测（lex/两界/零起点解糖/泛界解糖/break-continue/fmt 幂等）+ diff 套件 `for_sugar` |
| 92 | 增强赋值 `+= -= *=` | 三后端 | ✅ `test_io_time` sugar 三测（名/下标/串）+ JS 对拍 `JS_CASES`（`x+=2 x*=3`、`xs[0]+=10`）；编译为通用 binop+store 后端中立 |
| 93 | `in` 表达式 `x in xs` | 列表/字符串 | ✅ `test_io_time` in 四测（list/string/map keys/优先级）+ JS 对拍 |
| 94 | 可选链/默认 `G` 强化文档与 `Or(a,b)` 测试 | 测试 | ✅ `test_sugar_131` Or 六测（null 基语义/空串保留/get 组合/注册/arity/跨端对拍）；`G(d,k,def)` 默认读见 LIMITS L7 / NUMPOLICY |
| 95 | 尾递归/深递归上限可配 | 明确错误或优化 | ✅ `recursion limit: 256` 可读错误（test_errors_matrix；验收为「明确错误**或**优化」二选一，取明确错误） |
| 96 | 整数溢出语义文档（int64） | SPEC+测试 | ✅ SPEC「整数范围」节（VM 任意精度 / C int64 回绕 / JS 2^53 精确界）+ NUMPOLICY 数值口径 |

## 批次 E2 — 库完整化（97–102）— **已验收**

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 97 | `Read`/`Write`/`Exist`/`App` | 文件测试 | ✅ |
| 98 | `JsonP`/`JsonS` 子集 | 往返测试 | ✅ |
| 99 | `Now`/`Since`/`FmtTime` | 演示 | ✅ |
| 100 | `Match`/`Glob` | 测试 | ✅ `Match` glob（t28 gold + JS_CASES 对拍） |
| 101 | `Lines`/`SplitN`/`Pad` 文本 | cookbook 用 | ✅ Lines/Pad（`test_io_time` JS_CASES、cookbook 45_text_head；SplitN 无需求方未做） |
| 102 | 模块循环依赖检测 | 负例 | ✅ |

E1 已做：92 `+=`/`-=`, 93 `in`（list/str/map）

## 批次 E3 — 工程协作（103–108）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 103 | `acceptance2.py` 总验收 | 覆盖 B1–D2 | ✅ `ft_bench/acceptance2.py` 现行 **76/76** 全绿（三平台 CI 硬门禁） |
| 104 | `ft new` 脚手架 | 生成可跑项目 | ✅ CLI `ft new`（build_parser 子命令在；ROADMAP30_B #37 实测核过） |
| 105 | `ft.json` 项目清单 | entry/name | ✅ `ft.json` + `ft.lock`（ROADMAP30_B #38） |
| 106 | CONTRIBUTING 六处分发点 | 文档 | ✅ `ft_docs/CONTRIBUTING.md`（ROADMAP30_C #89 核过六处） |
| 107 | 语义不变量 Invariants 20 条 | 测试可挂钩 | ✅ `ft_docs/INVARIANTS.md` **20 条** 逐条挂测试名（ROADMAP30_C #88 核过） |
| 108 | `ft pack` 多文件单包 | 可 run | ✅ CLI `ft pack`（ROADMAP30 #21 核过 ftpack 可 run） |

## 批次 E4 — 生成质量（109–114）— **已验收**

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 109 | med 复测 med_report_v2 | 短路后数字 | ✅ 新题 3/4 |
| 110 | 陷阱 40 条 | 陷阱.md | ✅ |
| 111 | 差分测试 30 例 | VM/JS/C 同输出 | ✅ VM 30/30 |
| 112 | 规格卡协议 | 模板+示例 | ✅ |
| 113 | `ft translate` 3 题 | 可跑草稿 | ✅ 现行 **5 题**（test_translate 26 项，逐字节同 Python stdout；ROADMAP30_B #50） |
| 114 | 生成后自动 check+fmt 流水线 | 脚本 | ✅ gen_pipeline |


## 批次 E5 — 发布 v1.2（115–120）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 115 | CHANGELOG 1.2.0 | 特性齐全 | ✅ `## 1.2.0 — 2026-12-17` 段在（现行 1.4.7） |
| 116 | SPEC v1.2 抽查一致 | 10 条语义 | ✅ SPEC 现行 214 行随实现同步（ROADMAP30_C #87 核过「SPEC 随实现同步」） |
| 117 | 性能微基准表 | fib/sum/scan | ✅ `ft_docs/PERF.md`（perf_quick/perf_deep 四后端表，ROADMAP30 #14） |
| 118 | 便携包重建 | zip 可 run | ✅ `ft_bench/build_portable.py`（ROADMAP30_B #58 portable zip 核过） |
| 119 | 站点更新至 1.2 | site/index.html | ✅ `site/` 随 1.4.x 持续更新（远超 1.2 口径） |
| 120 | ACCEPTANCE_V2 报告 | 全表勾选 | ✅ ROADMAP30_C #90 已核：v1.2.0 发布验收走 ROADMAP30_E #150 收口；现行总验收 = `ACCEPTANCE_ECOSYSTEM` E1–E10 + acceptance2 全绿 |

## 统筹

- E1+E2、E4、E5 三路并行，E3 由统筹+补派
- 每批完成后统筹实测
- 与冲突：先合测试，再合特性
