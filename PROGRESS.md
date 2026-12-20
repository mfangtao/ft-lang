# FT 项目进度（自动任务可读）

> 每次定时任务开始先读本文；结束前必须更新「当前进度」「下一步」并 `git commit` + `git push`。

## 当前进度（截至 2026-12-20）

- 版本：**1.4.7**，仓库 https://github.com/mfangtao/ft-lang
- 门禁：`acceptance2` **48/48**（含 `test_pipeline_lint`）· `run_all_evals` 97 题族 · multimodel **20 题**协议（gold 20/20）
- 后端：Python VM · JS · buildc C99 · wasm freestanding（**9 程序 + 短 ASCII 字符串切片**）· native ftvm（fib22 ~10ms）
- wasm 字符串最小切片（本轮落地）：`A.Str` 字面量 / `Sv`(`to_str`) / `C`·`+` 拼接 / `O` 打印 /
  `Z`·`==`·真值；堆字符串头 + 字节池，与 VM 参考逐字节对齐（`test_wasm_strings_slice`）；
  **非 ASCII 字面量编译期拒绝**（码点 vs UTF-8 长度硬上限仍在，`Sp`/`J` 另立阶段）
- 任务包：`ft_bench/multimodel` 已从 10 题扩到 **20 题**（t11–t20 更接近真实开发：
  CSV 销售聚合、todo 切换报告、罗马数字编解码、贪心折行、账本余额追踪、RPN+Guard、
  BFS 洪泛填充、`{{key}}` 模板渲染、日历运算、记录校验报告）；prompt/expected/gold 齐备
- 生成：**AGENT_CARD + 生成 → lint → 评分 → 修复** 流水线（`scripts/gen_pipeline.py` / `pipeline_fix.py`）
  - lint 阶段已接入：raw `solutions/` 冻结（诚实首稿）→ `solutions_lint/` 进门禁 → 修复输出也再 lint；`--no-lint` 回退旧序
  - 产物新增 `lint_report.json` / `results_lint.json`；REPORT_LINE 三段数：raw → lint → 修复
  - 第三方：DeepSeek Pro / 豆包 2.0 Pro / evolving：首稿 8–9/10 → 修复后 **10/10**（lint 接入前的数据）
- `ft lint --fix`：**L001–L013**（围栏、`V x in`、`while`、`Print`/`Len`、`RETURN`；
  **L010** `F f()=c?x:{` block-else → `T` 体、**L011** 伪关键字 `W cond {` → `~`、
  **L012** 伪关键字 `If`/`if`（含 `else`/`else if`）→ `T`、**L013** 两参 `W(a,b)` → `Write(a,b)`。
  L010–L012 带语法 parse-guard（原 span 失败且重写成功才改），map-else / 并置 `W x {a:1}` / 两参 `If(a,b)` 安全跳过；
  规则链不动点迭代以处理嵌套伪关键字）
- 发版：GitHub Release + 自动 bump Scoop/Homebrew（`TAP_TOKEN`）
- 文档：GEN_PIPELINE（含 lint 阶段）/ RUNBOOK / AUDIT / INSTALL_VERIFY / ACCEPTANCE_ECOSYSTEM / WASM（字符串切片决策）

## 下一步（按优先级）

1. **N≥20 多次采样**评测（Pro 档首稿率均值与方差）——需 `DEEPSEEK_API_KEY` / `ARK_API_KEY`
   （本轮环境未配置，故跳到原第 3 项）
2. ~~**`ft lint --fix` 扩规则**（`F f()=cond?x:{` 形态、伪关键字 `W`/`If`）~~ ✅ 已完成（L010–L013）
3. ~~**任务包扩到 20–30 题**~~ ✅ 本轮完成（t11–t20，现共 20 题；后续可再扩 10 题）
4. ~~**wasm 字符串最小切片**（`Sv`/`O` 打印）~~ ✅ 本轮完成（字面量+Sv+C/++O/Z/==，ASCII-only）
5. **性能**：VM Frame/槽位化（fib22 目标 <150ms）或推广 native 默认
6. （可选）L005 对 `V x in a..b` 进一步收成 `V x Rg(a,b)`——现输出 `V x a..b` 语法不合法，
   既有测试只断言文本未解析；单独一轮再修
7. （新发现）语句位裸列表字面量 `[a,b,c]` 解析失败（`expected ], got ','`）——
   `return [a,b,c]` / `r=[a,b,c]` 正常；可修 parser 或加 lint 规则，t13/t17/t19 prompt 已注明
8. （新）wasm 字符串后续：`Sp`/`J` 与 UTF-8 码点长度（需与 VM `len("中")=1` 对齐）——
   另立阶段，勿与 ASCII 切片混改

## 执行约定（定时任务）

1. 读本文件「下一步」取第一条可做项  
2. 实现/调研 + 跑门禁（至少 `python ft_bench/acceptance2.py` 或相关子集）  
3. 更新本文件「当前进度」「下一步」  
4. `git add` 相关文件 → `git commit` → `git push origin main`（失败重试一次）  
5. 不提交密钥；不改 `TAP_TOKEN`/API key 进仓库  

## 最近提交

- `e4077d6` auto: wasm 字符串最小切片（字面量+Sv+C/++O/Z/==）+ acceptance2 48/48
- `ebb4f31` auto: multimodel 任务包扩到 20 题（t11–t20）+ acceptance2 48/48
- `43b078a` auto: lint --fix 扩规则 L010–L013 + acceptance2 48/48
- `42724c7` auto: lint --fix 接入生成流水线 + acceptance2 48  
- `2df12ef` lint L004–L009 + acceptance2 47  
- `02b068b` GEN_PIPELINE 协议与 10/10 修复成绩  
