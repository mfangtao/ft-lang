# FT 接下来 30 项（总统筹清单）

目标：从「可正式开发」推进到「更稳、更好用、更省 Token、可协作」。
执行：子任务并行做，总统筹验收。每项完成后打勾并留证据命令。

## 批次 B1 — 语言核心补强（P0/P1）— **已验收 2026-12-17**

| # | 事项 | 验收标准 | 状态 |
|---|---|---|---|
| 1 | `break` / `continue` 循环控制 | while/for 可用，测试过 | ✅ test_ctrl 42 |
| 2 | 嵌套下标赋值 `xs[i][k]=v` | 解析+VM+C/JS | ✅ |
| 3 | 多重返回/元组 `a,b=f()` | 解构 + `a,b=1,2` | ✅ test_multi |
| 4 | 字符串插值或 `Fmt` 格式化 | `Fmt("a={} b={}",1,2)` | ✅ test_fmt_builtin |
| 5 | `try`/`catch` 错误捕获 | `Guard(e,fallback)` | ✅ test_guard |
| 6 | 修正 `1==true` 类型混叠 | `1==true` → false | ✅ |
| 7 | 顶层脚本（不必包 `F main`） | `O(1)` 直接跑 | ✅ hello.ft |
| 8 | 运算符优先级文档 + fmt 括号审计 | PREC.md + tests | ✅ test_prec |

## 批次 B2 — 工具链与错误

| # | 事项 | 验收标准 | 状态 |
|---|---|---|---|
| 9 | 诊断 JSON 输出 `ft check --json` | 机器可读 | |
| 10 | `ft test` 轻量断言运行器 | 跑 `Assert` 用例汇总 | |
| 11 | LSP 雏形（补全+诊断）`ft lsp` | stdio JSON-RPC 最小实现 | |
| 12 | 语法高亮/TextMate 或 VSCode 配置 | 打开 .ft 有高亮 | ✅ editors/vscode + editors/nvim（test_vscode_ext + test_nvim_ext；headless 真高亮 test_syntax_hl） |
| 13 | `ft fmt --check` CI 模式 | 与格式不一致则退出码 1 | |
| 14 | 性能微基准 `ft_bench/perf` | fib/sum/扫描 三后端耗时表 | |
| 15 | 内存/递归深度限制文档与可选栈深 | 栈溢出可读错误 | |

## 批次 B3 — 标准库与模块

| # | 事项 | 验收标准 | 状态 |
|---|---|---|---|
| 16 | JSON 读写 `JsonP`/`JsonS` | 自研或受限子集 | |
| 17 | 文件 IO：`Read`/`Write`/`Exist` | 文本文件读写 | |
| 18 | 正则或通配 `Match`/`Glob` | 至少 glob/简单匹配 | |
| 19 | 时间：`Now`/`Sleep`/`FmtTime` | 秒级时间戳 | |
| 20 | 模块可见性 + 循环依赖检测 | `I` 报错清晰 | |
| 21 | `ft pack` 把多文件打成单 .ft | 打包可 `run` | |
| 22 | 标准库版本策略与 `FtVer()` | 运行时可查版本 | ✅ FtVer + ft_version |

## 批次 B4 — 生成质量与 AI 集成

| # | 事项 | 验收标准 | 状态 |
|---|---|---|---|
| 23 | 短路修复后中等生成复测 | 重跑 med 首稿率 | |
| 24 | 40 个生成陷阱问答集 | 误用模式→正确写法 | ✅ PITFALLS.md 77 条（超 40，误用→正确） |
| 25 | `ft rename` 锚点改名工具 | `#id` 稳定重命名 | ✅ ft/rename.py + test_rename 18 |
| 26 | 代码动作：diff 友好规范 | 一行一节点约定+测试 | ✅ LSP `textDocument/codeAction`（lint L001–L018 快速修复 + source.fixAll，整文档替换编辑天然只产生最小文件 diff；test_lsp 6 项） |
| 27 | Agent 工作流示例（生成→check→fmt→run） | 一键脚本 | |

## 批次 B5 — 发布与文档

| # | 事项 | 验收标准 | 状态 |
|---|---|---|---|
| 28 | 官网式 README 快速开始（5 分钟） | 新人能跑通 | |
| 29 | 语言规范冻结 v1.2 + 变更日志 | SPEC 与实现一致 | |
| 30 | `acceptance.py` 扩到覆盖以上新能力 | 全绿+报告 | |

## 统筹规则

1. 每 3–6 项一批，派子任务并行
2. 子任务完成后统筹**亲自跑验收命令**
3. 不通过打回，不通过不勾
4. 全部完成后出 v1.2 发布结论
