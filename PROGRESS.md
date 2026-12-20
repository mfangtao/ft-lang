# FT 项目进度（自动任务可读）

> 每次定时任务开始先读本文；结束前必须更新「当前进度」「下一步」并 `git commit` + `git push`。

## 当前进度（截至 2026-12-20）

- 版本：**1.4.7**，仓库 https://github.com/mfangtao/ft-lang
- 门禁：`acceptance2` **48/48**（含 `test_pipeline_lint`）· `run_all_evals` 97 题族 · multimodel **20 题**协议（gold 20/20）
- 后端：Python VM · JS · buildc C99 · wasm freestanding（**9 程序 + 短 ASCII 字符串切片**）· native ftvm（fib22 ~10ms）
- **VM 性能（本轮二次压缩）**：fib22 **145.7ms → 102–105ms**（9 次采样 best 102.25 / median 102.91），
  达成并越过 <120ms 目标；sum1e5 保持 ~118–121ms。手段：
  - **JUMP→RETURN 窥孔**：无条件 `JUMP` 指向 `RETURN` 时改写为 `RETURN`（栈上值已在），
    解锁后续 `BINOP+RETURN` / `LOAD_NAME+RETURN` 融合（原先被 jump-target 挡住）
  - **新增 superops**：`SP_LOAD_NAME_RETURN`（叶子返回）、`SP_CALL1_RETURN`、
    `SP_CALL1_BINOP_RETURN`（`f(n-2)+return`）；fib 热路径 6 op → **4 op**
    （JIF / LOAD_NAME_RETURN / CALL1 / CALL1_BINOP_RETURN）
  - **调用路径收紧**：`Function._fc` 缓存 `_Fast`；`exec_proto(proto, frame, fc)` 免二次
    `_fast_code`；`_bind_args` 用 `param_slots` 整数下标并返回 fc；1 参调用直接
    `sl[param_slots[0]]=arg`（免 zip/临时 list）
  - **Frame 槽位化 `__slots__`**（去掉 dataclass 生成 `__init__` 开销）
  - superop 分派按热度排序（JIF → CALL1 → NAME_NAME_STORE → …）
- **修复正确性 bug**（上轮）：`name_cache` 陈旧缓存——`apply(f,x)=f(x-1)` 两次调用不同 `f` 时
  第二次错误复用首个 `f`；`make(k)=(x)=>k(x-1)` 同理。现改为：槽名直读不进缓存 + 仅缓存
  「模块内永不当作 per-call 绑定的名字」（params ∪ STORE 目标之外），回归测试覆盖两者
- wasm 字符串最小切片（上上轮落地）：`A.Str` 字面量 / `Sv`(`to_str`) / `C`·`+` 拼接 / `O` 打印 /
  `Z`·`==`·`真值`；堆字符串头 + 字节池，与 VM 参考逐字节对齐（`test_wasm_strings_slice`）；
  **非 ASCII 字面量编译期拒绝**（码点 vs UTF-8 长度硬上限仍在，`Sp`/`J` 另立阶段）
- 任务包：`ft_bench/multimodel` 20 题（t11–t20 更接近真实开发）；prompt/expected/gold 齐备
- 生成：**AGENT_CARD + 生成 → lint → 评分 → 修复** 流水线（`scripts/gen_pipeline.py` / `pipeline_fix.py`）
  - lint 阶段已接入：raw `solutions/` 冻结 → `solutions_lint/` 进门禁；产物 `lint_report.json` / `results_lint.json`
  - 第三方：DeepSeek Pro / 豆包 2.0 Pro / evolving：首稿 8–9/10 → 修复后 **10/10**（lint 接入前的数据）
- `ft lint --fix`：**L001–L013**（含 L010–L013 伪关键字/形态修复，带 parse-guard）
- 发版：GitHub Release + 自动 bump Scoop/Homebrew（`TAP_TOKEN`）
- 文档：GEN_PIPELINE / RUNBOOK / AUDIT / INSTALL_VERIFY / ACCEPTANCE_ECOSYSTEM / WASM / PERF

## 下一步（按优先级）

1. **N≥20 多次采样**评测（Pro 档首稿率均值与方差）——需 `DEEPSEEK_API_KEY` / `ARK_API_KEY`
   （本轮环境未配置）
2. **REPL 跨行 lambda 的 proto_idx 越界**（既有 bug）：`f=(a)=>a*2` 后下一行
   `O(f(21))` 抛 `IndexError`——lambda 的 proto_idx 指向上一行模块；需在 repl 拷贝
   globals 时重建 Function 或按名字重绑。单独一轮修
3. **VM 继续压性能（可选）**：fib22 已 102–105ms；若还要再压可试
   「SP_CALL1_CALL1_BINOP_RETURN」整段 else 分支融合，或 native 默认后端推广
4. （可选）L005 对 `V x in a..b` 进一步收成 `V x Rg(a,b)`——现输出 `V x a..b` 语法不合法
5. （新发现）语句位裸列表字面量 `[a,b,c]` 解析失败（`expected ], got ','`）——
   `return [a,b,c]` / `r=[a,b,c]` 正常；可修 parser 或加 lint 规则
6. （新）wasm 字符串后续：`Sp`/`J` 与 UTF-8 码点长度（需与 VM `len("中")=1` 对齐）——另立阶段

## 执行约定（定时任务）

1. 读本文件「下一步」取第一条可做项  
2. 实现/调研 + 跑门禁（至少 `python ft_bench/acceptance2.py` 或相关子集）  
3. 更新本文件「当前进度」「下一步」  
4. `git add` 相关文件 → `git commit` → `git push origin main`（失败重试一次）  
5. 不提交密钥；不改 `TAP_TOKEN`/API key 进仓库  

## 最近提交

- `auto: VM superop 融合再压缩 fib22 102–105ms（JUMP→RETURN + CALL1_BINOP_RETURN）+ Frame __slots__`
- `auto: VM Frame 槽位化 + 常量/调度下沉，fib22 145.7ms；修复 name_cache 陈旧缓存`
- `e4077d6` auto: wasm 字符串最小切片（字面量+Sv+C/++O/Z/==）+ acceptance2 48/48
- `ebb4f31` auto: multimodel 任务包扩到 20 题（t11–t20）+ acceptance2 48/48
- `43b078a` auto: lint --fix 扩规则 L010–L013 + acceptance2 48/48
- `42724c7` auto: lint --fix 接入生成流水线 + acceptance2 48
