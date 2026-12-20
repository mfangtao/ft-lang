# FT 项目进度（自动任务可读）

> 每次定时任务开始先读本文；结束前必须更新「当前进度」「下一步」并 `git commit` + `git push`。

## 当前进度（截至 2026-12-20）

- 版本：**1.4.7**，仓库 https://github.com/mfangtao/ft-lang
- 门禁：`acceptance2` **48/48**（含 `test_pipeline_lint`）· `run_all_evals` 97 题族 · multimodel **20 题**协议（gold 20/20）；
  `test_ft` **30 用例**（本轮 +11）
- 后端：Python VM · JS · buildc C99 · wasm freestanding（**9 程序 + 短 ASCII 字符串切片**）· native ftvm（fib22 ~10ms）
- **VM `_exec_tern` 扩形态（本轮）**——整函数体直线执行从 fib 三元推广到 4 类新形态，
  由新 `_exec_tern_s` 承载（shape 1 路径逐语句不动，仅头部 2 条指令分派）：
  - **shape 2** `[CALL1_CALL1_BINOP_RETURN]`：无三元 `f1(..) OP3 f2(..)` 尾返回
  - **shape 3** `[JIF, LNR, CALL1_RETURN]`：单调用三元 `c ? r : f(x OP c)`
  - **shape 4** `[LOAD_NAME, CALL1_BINOP_RETURN]`：无三元 `t OP3 f(..)` 尾返回
  - **shape 5** `[JIF, LNR, LOAD_NAME, CALL1_BINOP_RETURN]`：三元 + `t OP3 f(..)`
    （`n<1?n:n+s(n-1)` 累加器形态）
  - 语义与泛型 handler 逐分支对齐（int 快路径 / `apply_binop` 回退 / `name_cache`
    pin / `_dyn` 守卫 / 递归上限 / 非闭包 callee 帧复用）
- **call1 融合泛化（本轮）**：`SP_CALL1_RETURN` / `SP_CALL1_BINOP_RETURN` 改走
  `call1_at` 三形态（`f(x OP c)` / `f(x)` / `f(c)`，哨兵 -1），泛型 handler 与
  `_exec_tern_s` 同步支持哨兵；form 1 的 emit 与旧版逐字段一致。此后
  `return h(n)` / `return n+h(2)` 等尾返回也压成单条 superop（此前只融合
  `f(x OP c)` 形态）
- **融合 op 报错列精化（本轮）**：单调用 superop 元组尾随 `(a_ln, a_cn)`（实参名
  自身的行列），undefined-name 报错由 `e.locate` 先到先得定位到**实参名本体**
  （此前融合后落在组首列；`test_errors_matrix` 的 `O(nope)` 用例曾因此变红）。
  `SP_CALL1_NAME_CONST_BINOP` 同步加尾随位置；fn 名报错本就落在组首=自身位置，
  无需处理
- 回归（test_ft 新增 11 用例）：shape 2–5 金样、三形态哨兵（shape 3/4 + 泛型
  非 shape 体）、非 int 回退、闭包 callee 帧不回收、单递归深度上限、shape 识别
  断言（防静默回退泛型路径）、报错列精化 6 形态；fib22 median **~76ms 不变**
  （A/B 对照旧码 76.6ms），sum1e5 176ms（旧码 173ms，噪声带；历史记录 ~120ms
  为更早轮次机器状态，热路径本轮未触碰）
- **VM 调用路径再压缩（上轮）**——fib22 **98.5 → ~76ms（-23%）**，sum1e5 ~121ms 不变；
  三件套（都通用、线程安全）：
  - **exec_proto 序言瘦身**：`_Fast` 新增 consts/names/ncode/nparams/shape 与
    `u_*` 标志（按融合后 op 集合判断是否需要 binop/unop/index/field/call）——
    按需绑定省 4–6 次 bound-method 构造；`needs_stack` 为假时不分配操作数栈；
    `len()` 调用（`ncode`/`nparams` 预存）清零；`_dyn` 仍按 proto 读（REPL 可重绑）
  - **Frame 激活内复用**：每个 exec_proto 激活自带 `free` 子帧 LIFO 复用
    （激活局部 ⇒ 天然线程安全，Go 并发无忧）；仅回收 `fc.makes_closure == False`
    的 callee 帧（含 MAKE_LAMBDA/BUILD_FN 的原型不回收，闭包捕获不踩复用）；
    泛型 CALL 与 5 处 superop 内联调用点同策略，fib22 每激活只分配 1 个 Frame
  - **`_exec_tern`（`fc.shape==1`）**：整函数体识别 `c ? r : f1(x OP c) OP3 f2(y OP c2)`
    （fib/分治三元的 3 条融合 op），走直线代码免 opcode 循环；递归直调
    `_exec_tern` 免 dispatch 层（曾用 `_call1` 助手多套一层 Python 调用帧，反而慢 8%，已弃）；
    cond 真路径（叶子）零 Frame 分配。语义与泛型三 handler 逐分支对齐
    （int 快路径 / `apply_binop` 回退 / name_cache pin / `_dyn` 守卫 / 递归上限）
  - 回归：`test_ft` 新增 **7 用例**（fib22 金样、左右异 callee 帧重绑、三种 call1
    形态混合、非 int 条件+字符串拼接回退、闭包 callee 不回收、递归上限、
    泛型路径复用不泄漏 slots）+ 手工探针 23 项全过
- **VM superop：`SP_CALL1_CALL1_BINOP_RETURN`（上上轮）**——把 fib else 分支
  `fib(n-1)+fib(n-2)` 的 12 条指令（call+call+binop+return）融合为**单条 superop**。
  fib 函数体 fast ops 从 4 条降到 **3 条**（JIF / LOAD_NAME_RETURN / 融合双调用）：
  - `call1_at()` 通用匹配单参调用三形态：`f(x OP c)` / `f(x)` / `f(c)`（c/arg=-1 哨兵）；
    两段 call1 + BINOP + RETURN 即融合，左到右求值顺序与原字节码一致
  - 处理器内联两次调用机械（depth 守卫 / `_fc` 快路径 / `param_slots`），
    左值先算后右值，`left OP3 right` 直接 return（不再经 TOS push/pop）
  - dispatch 链按热度重排：JIF → 双调用融合 → NAME_NAME_STORE / NAME_CONST_STORE
    （sum1e5 热路径不动）→ LOAD_NAME_RETURN → 其余；`SP_CALL1_NAME_CONST_BINOP`
    降位（单侧调用仍走它）
  - **fib22 102.5 → 96.7ms（-5.7%）**；sum1e5 ~119ms（正常带）。回归探针覆盖：
    非交换 `-`、`/` 整除、lambda 调用、三形态混合（f(x) OP g(y-c) 等）、
    反序递归 `f(n-2)+f(n-1)`、TOS OP f(x OP c) 旧 7-op 路径
- **REPL 跨行 lambda 修复（上轮）**：`f=(a)=>a*2` 后下一行 `O(f(21))` 曾抛 `IndexError`。
  根因是 `Function` 只存 `proto_idx`、调用时查 `self.mod.protos[proto_idx]`，而 REPL 每行
  重新编译出全新 module。现改为 **`Function._proto` 创建时直接绑定 Proto 对象**，
  调用路径不再依赖当前 module 的 proto 表（`proto_idx` 只剩兼容回退）：
  - `MAKE_LAMBDA`/`BUILD_FN` 改查 `proto._mp`（编译期 stamp 的出生 module proto 表），
    跨 VM 执行时也能取到正确的 lambda proto
  - **附带修复编译器嵌套 lambda bug**：`mk=(f)=>(x)=>f(x-1)` 的外层 `MAKE_LAMBDA` 索引
    原先在编译完 body 后取 `len(protos)-1`（嵌套时指向内层 proto）；现捕获 `lp_idx`
    （与 `add_fn`/Guard thunk 一致）。单程序嵌套 lambda 此前同样报错，属既有 bug
  - REPL 会话改为**共享 globals Frame**（`VM(mod, globals)`）：早期闭包经共享帧看到
    重定义（`h=(x)=>g(x-1)` 后重定义 `g`，`h(5)` 走新 `g`）；失败行回滚 dict 保持
    「失败语句不改变会话」承诺
- **name cache 重构**：`name_cache` 改读 `_Fast.name_cache`（该字段本已存在但未用），
  守卫集改为 **`proto._dyn`**（编译期 stamp 的模块级 params∪STORE 目标，foreign proto
  自带出生模块的守卫集，闭包形参 `f` 不会被跨实例误 pin）；REPL 每行 `reset_name_cache`
  清 pin（覆盖重定义），`VM.__init__` 对复用 module 清一次。热路径比旧
  `self._ncache[proto._pi]` 更短，fib22 median 与改前持平（84.6→85.4ms，噪声带内）
- **test_repl.py 补 `__main__` runner**——原先门禁里 `python -m ft_tests.test_repl`
  静默通过、**实际一个测试都没跑**；现 21 个用例真实进闸，含 4 个本轮回归用例
- **VM 性能（多轮压缩）**：fib22 **145.7ms → 96.7ms**（上轮双调用融合后）→
  **本轮 ~76ms**；sum1e5 保持 ~118–121ms。手段：
  - **JUMP→RETURN 窥孔**：无条件 `JUMP` 指向 `RETURN` 时改写为 `RETURN`（栈上值已在），
    解锁后续 `BINOP+RETURN` / `LOAD_NAME+RETURN` 融合（原先被 jump-target 挡住）
  - **新增 superops**：`SP_LOAD_NAME_RETURN`（叶子返回）、`SP_CALL1_RETURN`、
    `SP_CALL1_BINOP_RETURN`（`f(n-2)+return`）、上轮 `SP_CALL1_CALL1_BINOP_RETURN`
    （else 分支 12 op → **1 op**）；fib 热路径 6 op → **3 op**
    （JIF / LOAD_NAME_RETURN / CALL1_CALL1_BINOP_RETURN）
  - **调用路径收紧**：`Function._fc` 缓存 `_Fast`；`exec_proto(proto, frame, fc)` 免二次
    `_fast_code`；`_bind_args` 用 `param_slots` 整数下标并返回 fc；1 参调用直接
    `sl[param_slots[0]]=arg`（免 zip/临时 list）
  - **Frame 槽位化 `__slots__`**（去掉 dataclass 生成 `__init__` 开销）
  - superop 分派按热度排序（JIF → CALL1 → NAME_NAME_STORE → …）
- **修复正确性 bug**（上上轮）：`name_cache` 陈旧缓存——`apply(f,x)=f(x-1)` 两次调用不同 `f` 时
  第二次错误复用首个 `f`；`make(k)=(x)=>k(x-1)` 同理。现由 `proto._dyn` 守卫
  （params ∪ STORE 目标永不 pin）
- wasm 字符串最小切片（更早落地）：`A.Str` 字面量 / `Sv`(`to_str`) / `C`·`+` 拼接 / `O` 打印 /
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
2. （可选）VM 继续：泛型调用点对 shape callee 直调 `_exec_tern`（`_call_inner` 与
   泛型 CALL 省一层 `exec_proto`）；`SP_CALL1_CALL1_BINOP_RETURN`（9 元组）未带
   `(a_ln, a_cn)`，双调用 superop 内实参名的 undefined 报错列仍为组首列（单调用
   superop 本轮已精化）；`_exec_tern` 扩形态再往后是微雕或 native 默认后端推广
3. （可选）L005 对 `V x in a..b` 进一步收成 `V x Rg(a,b)`——现输出 `V x a..b` 语法不合法
4. （既有）语句位裸列表字面量 `[a,b,c]` 解析失败（`expected ], got ','`）——
   `return [a,b,c]` / `r=[a,b,c]` 正常；可修 parser 或加 lint 规则
5. （既有）wasm 字符串后续：`Sp`/`J` 与 UTF-8 码点长度（需与 VM `len("中")=1` 对齐）——另立阶段
6. （小）REPL `_seen` 清缓存是 O(行数×protos)；长会话可换弱引用自清理（非紧急）
7. （小）`test_native_vm.test_fib22_under_20ms` 的 20ms 墙钟边界含进程启动/杀软
   扫描噪声，高负载偶发 FAIL（本轮门禁首跑中招、复跑 48/48；与 VM 改动无关，
   A/B 已证）——可改测子进程 CPU 时间（GetProcessTimes）或放宽边界

## 执行约定（定时任务）

1. 读本文件「下一步」取第一条可做项  
2. 实现/调研 + 跑门禁（至少 `python ft_bench/acceptance2.py` 或相关子集）  
3. 更新本文件「当前进度」「下一步」  
4. `git add` 相关文件 → `git commit` → `git push origin main`（失败重试一次）  
5. 不提交密钥；不改 `TAP_TOKEN`/API key 进仓库  

## 最近提交

- `auto: VM _exec_tern 扩形态 shape 2–5（call1 三形态融合 + 报错列精化）+ test_ft 30 用例`
- `auto: VM 调用路径压缩（序言瘦身+Frame 激活内复用+_exec_tern 整体特化）fib22 98.5→~76ms`
- `auto: SP_CALL1_CALL1_BINOP_RETURN 融合 else 分支 12 op → 1，fib22 102.5→96.7ms`
- `auto: 修复 REPL 跨行 lambda proto_idx 越界 + 嵌套 lambda MAKE_LAMBDA 索引 + fc.name_cache/_dyn`
- `auto: VM superop 融合再压缩 fib22 102–105ms（JUMP→RETURN + CALL1_BINOP_RETURN）+ Frame __slots__`
- `auto: VM Frame 槽位化 + 常量/调度下沉，fib22 145.7ms；修复 name_cache 陈旧缓存`
- `e4077d6` auto: wasm 字符串最小切片（字面量+Sv+C/++O/Z/==）+ acceptance2 48/48
- `ebb4f31` auto: multimodel 任务包扩到 20 题（t11–t20）+ acceptance2 48/48
- `43b078a` auto: lint --fix 扩规则 L010–L013 + acceptance2 48/48
