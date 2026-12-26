# FT 接下来 30 项（第五轮 · 对齐 / 发布 v1.2 / 生产就绪）

承第四轮剩余（91、94–96、103–108、113、115–120）并向前推进。

> 状态批量核实：**2026-12-25**（30 行逐项对照 live CLI/测试/文档勾选，**30 ✅ / 0 待**；证据见各状态格。原 F2/F3/F4 三批「空白」为陈旧标注——语言收尾/工程协作/生成与标准均早已落地）。

## 批次 F1 — 后端对齐（121–126）— **已验收（VM≡JS）**

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 121 | JS `/` 与 VM 地板除对齐 | 负数除测试 | ✅ `(0-7)/2=-4` |
| 122 | JS `%` 与 Python 语义对齐 | `(0-1)%26==25` | ✅ |
| 123 | JS 列表 `+` 与 VM 对齐 | `[1]+[2]→[1,2]` | ✅ |
| 124 | JS `Guard`/`Iv` 对齐 | 非法 Iv 抛错 | ✅ `Guard(Iv("x"),0)=0` |
| 125 | JS map 键 `ft_eq` 对齐 | 布尔/数字键 | ✅ FT_eq |
| 126 | 差分集清零 xfail | test_diff 无 xfail | ✅ |

## 批次 F2 — 语言收尾（127–132）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 127 | `return` 早退表达式 | 测试 | ✅ parser `RETURN` 语句（值须同行）+ `test_return` 全套；live `T n>2:{return 99}` 早退验证 |
| 128 | `for i in 0..n` 范围 | 等价 Rg | ✅ `test_sugar_131` for_range 六测 + diff 套件 `for_sugar`；live `for i in 0..3`→0,1,2 |
| 129 | `Or(a,b)` 默认值 | 测试 | ✅ `test_sugar_131` Or 六测；live `Or(null,7)=7`、`Or(0,7)=0`（0 保留） |
| 130 | int64 溢出文档+测试 | SPEC | ✅ SPEC「整数范围」（VM 任意精度 / C int64 回绕 / JS 2^53 界）+ `test_native_vm::test_cross_backend_overflow_differs` |
| 131 | 递归深度可配置/可读错误 | 测试 | ✅ `recursion limit: 256` 可读错误（`test_recursion_limit_readable`/`_message_has_n`/`test_mutual_recursion_limit`；深度为 `vm.MAX_CALL_DEPTH` 模块常量） |
| 132 | `ft fmt` 顶层脚本不强行包 main | 幂等 | ✅ `test_fmt` 顶层脚本 3 项（裸脚本/多返回/记录字段幂等且 run 保持，ROADMAP30_C #65）；live `a,b=1,2` 脚本 fmt 不包 main |

## 批次 F3 — 工程协作（133–138）— **已验收 acceptance2 19/19**

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 133 | `acceptance2.py` | B1–E4 覆盖 | ✅ `ft_bench/acceptance2.py` 现行 **77/77** 全绿（三平台 CI 硬门禁） |
| 134 | `ft new` 脚手架 | 可跑项目 | ✅ CLI `ft new`（build_parser 子命令在；ROADMAP30_B #37 实测核过） |
| 135 | `ft.json` + entry | 文档 | ✅ `ft.json` + `ft.lock`（ROADMAP30_B #38） |
| 136 | `ft pack` 多文件单包 | run | ✅ CLI `ft pack`（ROADMAP30 #21 核过 ftpack 可 run） |
| 137 | CONTRIBUTING 六处分发点 | 文档 | ✅ |
| 138 | Invariants 20 条测试挂钩 | 可跑 | ✅ |

## 批次 F4 — 生成与标准（139–144）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 139 | `ft translate` 3 题 | 可跑 | ✅ 现行 **5 题**（test_translate 26 项，逐字节同 Python stdout；ROADMAP30_B #50） |
| 140 | 陷阱卡嵌入 Prompt 引用 | AGENT_CARD 链 | ✅ AGENT_CARD「## Pitfalls (read twice)」58 行嵌入卡体；sample_eval/pipeline 以 `--card` 把 AGENT_CARD 注入 system prompt；卡内交叉引 PITFALLS #65 |
| 141 | 覆盖率：语句级测试清单 | 表 | ✅ `ft_docs/COVERAGE.md`「FT Statement-Level Coverage Checklist」**26 行全 covered**（语句形式→钉住测试文件） |
| 142 | 标准库 API 一页表 | SPEC 附录 | ✅ SPEC「## 附录 A — stdlib API 一览（一页）」 |
| 143 | 跨路径/换行兼容测试 | Win 测试 | ✅ `test_crlf_paths` 8 项（CRLF 往返/保留/strips/带空格路径）+ `test_rename` CRLF 字节往返 + CI `unit-windows` 三平台 |
| 144 | 崩溃信息统一（无裸 traceback） | CLI | ✅ live `ft run 缺文件` → `ft error: …` rc=1 无 traceback（ROADMAP30_B #47 核过） |

## 批次 F5 — 发布 v1.2（145–150）— **已验收 v1.2.0**

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 145 | CHANGELOG 1.2.0 | 齐全 | ✅ |
| 146 | SPEC v1.2 抽查 10 语义 | 一致 | ✅ |
| 147 | 性能微基准表 | 三后端 | ✅ |
| 148 | 便携包/zipapp 重建 | 可 run | ✅ |
| 149 | site 更新 | 1.2 特性 | ✅ |
| 150 | ACCEPTANCE_V2 总报告 | 全表 | ✅ |

## 统筹优先级

1. F1 后端对齐（正确性）  
2. F3+F5 发布收口  
3. F2 语言甜点、F4 质检  

子任务执行 → 统筹实测 → 勾表。
