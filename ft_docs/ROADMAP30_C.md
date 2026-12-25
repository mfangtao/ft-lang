# FT 接下来 30 项（第三轮 · 补齐 / 深化 / 可协作）

与 ROADMAP30（B1–B5）、ROADMAP30_B（C1–C5）衔接。未完成项优先收口。

> 状态批量核实：**2026-12-25**（30 行逐项对照 live CLI/测试/文档勾选，**30 ✅ / 0 待**；证据见各状态格。#77 Wc/Head 于同日补齐）。

## 批次 D1 — 补齐上轮缺口（61–66）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 61 | Cookbook 扩到 30 例 | run_cookbook 30/30 | ✅ |
| 62 | `ft_docs/AGENT_CARD.md` | <8k 字符、site 链接有效 | ✅ 4575字 |
| 63 | `#` 注释与 SPEC 对齐（支持或改文档） | 实现/文档一致 | ✅ test_notes |
| 64 | `C(n,n)` 数字拼接语义澄清 | 文档+测试 | ✅ |
| 65 | 多返回与 fmt 对顶层脚本一致性 | fmt(脚本) 幂等 | ✅ props P1 + `test_fmt` 顶层多返回 3 项（裸脚本不包 main / a,b=g() 幂等+run 保持 / 交换与记录字段）；`test_multi_fmt_roundtrip` 覆盖 main 内多返回 |
| 66 | `acceptance2.py` 覆盖 B1+B2 新能力 | 全绿 | ✅ acceptance2 全绿（B1：test_ctrl / test_multi / test_guard / test_semdec_j1 / test_l2_lang；B2：test_toolchain `check --json`·`fmt --check`·`ft test` / test_lsp / test_vscode_ext·test_nvim_ext·test_syntax_hl / test_perf_gate / test_errors_matrix 递归上限） |

## 批次 D2 — 工具链收口（67–72）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 67 | `ft check --json` | 机器可读诊断 | ✅ |
| 68 | `ft fmt --check` | CI 退出码 | ✅ |
| 69 | `ft test` 断言运行器 | Assert 汇总 | ✅ |
| 70 | 诊断码表（E001…） | 文档+稳定字符串 | ✅ DIAG_CODES |
| 71 | `ft watch` 文件监听重跑 | 可选，超时可降级 | ✅ 2026-12-25 `ft/watch.py` 轮询 entry+I 导入闭包，test_watch 18 项 |
| 72 | Shell 补全脚本（可选） | bash/ps 各一份 | ✅ 2026-12-25 `ft completion bash/powershell`（生成器走 `build_parser()` 真源；`completions/ft.bash`+`ft.ps1` 检入 + 新鲜度测试；ps 处理 `ft`→Format-Table 别名冲突，`-Native` 注册；test_completion 29 项） |

## 批次 D3 — 库与 IO（73–78）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 73 | `Read`/`Write` 文本文件 | 三后端或 VM+C | ✅ `Read`/`Write`/`Exist` 内建（BUILTINS 在，四后端含 native；cli/logs.ft·wc.ft 真实示例；ROADMAP30 #17） |
| 74 | `JsonP`/`JsonS` 子集 | 数组/对象/字符串/数字 | ✅ `JsonP`/`JsonS`（VM/JS/C/native 对齐，test_floatbox + diff 套件；ROADMAP30 #16） |
| 75 | `Now`/`FmtTime` 时间 | 秒级 | ✅ `Now`/`Sleep`/`FmtTime`（test_io_time；ROADMAP30 #19） |
| 76 | `Match` 简单通配 `*`/`?` | 测试 | ✅ `Match(s,pat)` glob（t28 通配任务 gold；ROADMAP30 #18） |
| 77 | `Lines`/`Wc`/`Head` 文本助手 | cookbook 用 | ✅ `Wc(s)` 词数 + `Head(s,n)` 首 n 行四后端（VM/JS/C/native ftvm，142 内建）+ `test_wc_head` 15 项 + cookbook **45_text_head.ft**（run_cookbook 45/45）；顺修 C/native `Lines` lone-`\r` 尾段与 JS `Lines` 不剥 `\r` 的既有分歧 |
| 78 | 模块 `I` 循环依赖报错 | 负例测试 | ✅ `import cycle`（api.py，test_import_cycle_error；ROADMAP30 #20） |

## 批次 D4 — 生成与 AI 作业（79–84）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 79 | med 首稿率复测（短路+新语法后） | med_report_v2 | ✅ `ft_bench/med_report_v2.md` 在（med–med8 复测落盘，run_all_evals 97/97；ROADMAP30 #23） |
| 80 | 40 条陷阱→正确写法表 | 陷阱.md | ✅ `ft_docs/PITFALLS.md` **77 条**（误用→正确，超 40；ROADMAP30 #24） |
| 81 | `ft lint --fix` 最小 3 规则 | 如 T/? 混用 | ✅ L001–L018（test_lint_fix 69 项） |
| 82 | `ft translate py2ft` 3 题草稿 | 可跑 | ✅ `ft translate` **5 题**（test_translate 26 项，translate→run 与 Python stdout 逐字节一致；ROADMAP30_B #50） |
| 83 | 生成用「规格卡」协议 | 一页模板 | ✅ `ft_docs/SPEC_CARD.md` 一页模板 + 2 个填好的示例 |
| 84 | 差分测试 30 例 VM/JS/C | outputs 相同 | ✅ 差分 **50 例** VM/JS/C（test_diff_backend 151 passed，run_diff 50/50；ROADMAP30_B #45） |

## 批次 D5 — 发布与治理（85–90）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 85 | 5 分钟快速开始（README 顶部） | 新人路径 | ✅ |
| 86 | CHANGELOG 1.2.0 | 含 B1 特性 | ✅ `CHANGELOG.md` `## 1.2.0 — 2026-12-17` 段在（v1.2 发布，ROADMAP30_E F5 已验收；site blurb 列 break/continue·Fmt·Guard·check --json 等 B1 特性） |
| 87 | SPEC 冻结 v1.2 | 与实现一致抽查 | ✅ `ft_docs/SPEC.md` 随实现同步（正文引 FtVer 1.4.7；ROADMAP30 #29 已 ✅「与实现一致」） |
| 88 | 语义不变量清单（Invariants） | 20 条 | ✅ `ft_docs/INVARIANTS.md`「Twenty properties」20 条逐条映射测试 |
| 89 | 贡献/编辑约定（六处分发点） | CONTRIBUTING | ✅ `ft_docs/CONTRIBUTING.md`（六处分发点 PR checklist，1.2.0 起） |
| 90 | v1.2 总验收报告 ACCEPTANCE_V2 | 全表 | ✅ ROADMAP30_E #150 已 ✅（v1.2.0 发布验收，F5 批次「已验收 v1.2.0」）；现行总验收 = `ACCEPTANCE_ECOSYSTEM` E1–E10 + acceptance2 全绿 |


## 统筹

- 优先 61–66、67–69、73、79、85–90
- 子任务只做声明范围；统筹亲自跑命令
- 与在途任务冲突时小 diff、先测后合
