# FT 项目进度（自动任务可读）

> 每次定时任务开始先读本文；结束前必须更新「当前进度」「下一步」并 `git commit` + `git push`。

## 当前进度（截至 2026-12-22）

- 版本：**1.4.7** · https://github.com/mfangtao/ft-lang
- 门禁：`acceptance2` **58/58** · multimodel **30 题** · 生成流水线 **卡→lint→评分→修复**
- 后端：VM · JS · buildc · wasm（9 程序+ASCII 字符串切片）· native ftvm（fib22 ~7ms）
- VM 已多轮优化至 fib22 **~45ms**（superop、Frame 复用、free 池下穿、`_exec_tern` 行列延迟/slots 复用等）
- 第三方评测：DeepSeek Pro / 豆包 2.0 Pro / evolving 首稿 **8–9/10**，修复后 **10/10**
- `ft lint --fix` L001–L018；发版自动 bump Scoop/Homebrew
- **语句位裸列表字面量**：`[a,b,c]` 可作语句（parser 对 `[` 同 `(` 打断粘连）；AGENT_CARD 已注明
- **L005 范围形态**：`V x in a..b` → `V x Rg(a,b)`（`0..b`→`Rg(b)`），不再输出非法 `V x a..b`；parse-oracle 门控
- **CLI 真实示例（形态一）**：`ft_examples/cli/todo.ft`（列表记录 + Argv 分发 / `Guard(JsonP)` / `Exit(n)` / JSON 持久化）；`ft_tests/test_cli_todo.py` 6 项；AGENT_CARD「CLI tool pattern」
- **生成流水线 5 步上手**：README / README.en 增「生成流水线：5 步上手」；GEN_PIPELINE.md 增 §0 Five steps（备任务→只给卡→一条命令→读三数→本地收尾）
- **任务包 t21–t25**：Vigenère 密码 / INI 解析 / Morse 编解码 / CSV 引号状态机 / 表达式词法分析（字符串/解析/状态机类）；multimodel 扩至 25 题，gold 25/25 全绿
- **任务包 t26–t30**：购物清单合并计价 / JSON 销售聚合 / INI 覆盖合并 / 通配符 `*`/`?` 匹配 / 1224 排名+统计；multimodel 扩至 **30 题**，gold **30/30** 全绿，acceptance2 **51/51**（gate 标签改 multimodel_30）
- **站点生成流水线专章**：`site/docs.html` 第 6 章（generate→lint→grade→repair 四阶段表 / 任务目录 / 一条命令 / 本地收尾）；index 文档链补 GEN_PIPELINE；tutorial 8 课 README 与第 8 课「下一步」接入协议入口
- **ADOPTION 接入样例**：可复制任务目录 `examples/gentask/`（prompt/expected/gold/README）；`docs/ADOPTION.md` 增「Copy-paste starter kit」（任务目录 + GitHub Actions CI 片段 + pre-commit）；`ft_tests/test_gentask.py` 3 项契约测试挂进 acceptance2
- **站点接入样例页**：`site/docs.html` 增 6.4「starter kit + CI 片段」（①任务目录 `examples/gentask` ②GitHub Actions 门禁 ③pre-commit）；`ft_docs/CI.md` 增「接入方门禁」交叉链 ADOPTION；acceptance2 **50/50**
- **Cookbook CLI 模式 2 例**：`41_cli_dispatch.ft`（Argv 子命令分发 + rc）/ `42_guard_json.ft`（`Guard(JsonP)` 容错 + loadCfg 形状校验）；cookbook **42/42**；CI/site/ROADMAP/ACCEPTANCE/CONTRIBUTING 口径同步 42
- **JSON 持久化迷你应用**：`ft_docs/cookbook/43_json_store.ft`（Read/Write + `Guard(JsonP)` + 形状校验，幂等可重跑）；`ft_tests/test_json_store.py` 6 项契约（缺文件/存取往返/坏 JSON/错形状/缺键/配方对 expect）；AGENT_CARD 增「JSON store pattern」；cookbook **43/43**；acceptance2 **51/51**
- **CLI 真实示例（形态二 · 库存）**：`ft_examples/cli/inv.ft`（map 键控存储 + 数值字段 qty/price + 聚合 value/stats/low + 逐项形状校验 `okItem`）；`ft_tests/test_cli_inv.py` **8 项**契约（往返/出入库/低库存聚合/rm/存储形状/错误路径与退出码/坏文件恢复/坏条目回退）挂进 acceptance2；`ft_examples/cli/README.md` 增 inv.ft 一节；AGENT_CARD CLI 模式改为双形态引用；acceptance2 **52/52**
- **CLI 双形态挂进示例导航**：`site/docs.html` 增「真实应用 / Real-world CLI apps」一节（todo/inv 对照表 + 契约测试链接 + `#apps` 锚点），「下一步」列表链 `ft_examples/cli/README.md`；`docs/tutorial/README.md` 学后路径链双形态 + 站点锚点
- **N≥20 Pro 档首稿采样评测**：`ft_bench/multimodel/sample_eval.py`（N 样本×30 题、断点续跑、均值/样本方差/std + 逐题通过率）；`vendors/ark_dsv4pro_n20/`（deepseek-v4-pro-ga-260813，T=0.2，带卡，**20 样本 mean 26.2/30=87.3%、var 2.17、std 1.47、23–28**，600 解零 API 错）；掉分主力 t19_cal 5% / t20_records 20% / t30_rank_stats 35%
- **CLI 真实示例（形态三 · 笔记标签）**：`ft_examples/cli/notes.ft`（列表记录 + 嵌套 `tags` 子列表 + `Cn` 成员过滤 `list <tag>` + 标签频次 `tags`/`stats` + `tag`/`untag`）；`ft_tests/test_cli_notes.py` **9 项**契约（往返+标签/list 过滤/tag·untag/rm·空店/tags·stats 聚合/存储形状/错误路径/坏文件恢复/坏条目回退）挂进 acceptance2；cli README / AGENT_CARD / site `#apps` 三形态表 / tutorial 学后路径同步；acceptance2 **53/53**
- **掉分题机械错误固化为 lint L014–L017**（依据 `vendors/ark_dsv4pro_n20` 62 个失败样本诊断）：L014 裸 map 键→串键（AST 定位 + `["k"]` 证据门控，救 t27 **8/8**）、L015 表达式位 `T` 删除（错误类门控，救 t30×2）、L016 解析器拒绝的多余括号删除（错误类+位置字符门控，救 t25×2）、L017 `C(a,b,c)` 左嵌套（二元内置，救 t25×1）；真实 `lint_source` 复测 **13/62 救回**，新增 11 项测试挂进 test_lint_fix（64/64），acceptance2 **53/53**；t19/t20 剩余为逻辑错误（分支极性/去重）属 repair 阶段，lint 不可机械修复
- **CLI 真实示例（形态四 · 日志轮转）**：`ft_examples/cli/logs.ft`（**纯文本无 JSON**：`Read`/`App`/`Lines`/`Exist`；`log`/`show [n]`/`lines`/`rotate`（KEEP=3，编号文件下移覆盖丢最旧、无需删除原语）/`auto [max]` 阈值轮转/`stats`（Exist 探测 rotations + 跨文件行数折叠 stored）；无尾换行手改文件自动补换行）；`ft_tests/test_cli_logs.py` **10 项**契约（往返/追加顺序/缺换行追加/4 代轮转丢最旧/空日志 no-op/auto 阈值/show 错误路径/stats 计数/错误路径/原始文件布局）挂进 acceptance2；cli README / AGENT_CARD / site `#apps` 四形态表 / tutorial 学后路径同步；acceptance2 **54/54**
- **CLI 真实示例（形态五 · 词频语料）**：`ft_examples/cli/wc.ft`（**派生词频 map**：`add` 追加 `corpus.txt` 纯文本语句，`count`/`top`/`uniq`/`stats` 每次查询现场 tokenize+fold；tokenizer `Lwr`+标点置空+`Sp` 分词，`count` 查询同 tokenizer；`top` 用 `Srt` 字母序 + 稳定 `SrtK(0-count)` → 计数降序、同数按词典序；缺尾换行手改文件自动补换行；与一次性 `examples/wordtool` 互补）；`ft_tests/test_cli_wc.py` **11 项**契约（往返+stats/大小写不敏感 count/标点分词/top 排序与平局/top 截断/top 错误路径/空语料路径/缺换行追加/uniq/错误路径与退出码/原始文件布局）挂进 acceptance2；cli README / AGENT_CARD CLI 模式 / site `#apps` 五形态表 / tutorial 学后路径同步；acceptance2 **55/55**
- **repair 阶段治理 t19/t20 逻辑题**：诊断 n20 失败样本（t19 分支极性 19 失败 / t20 email 双 push 16 失败）→ `pipeline_fix.py` repair 提示升级为**证据+诊断先行**（行级 `line_diff` + 实际 stdout + 逐步求值 checklist，要求先写 diagnosis 再交程序）+ `extract_ft_repair`（多 fence 时优先含 `F main` 的块，修 diagnosis-first 引入的片段 fence 提取错误）；新增 `repair_eval.py` 离线复测 + `ft_tests/test_repair_prompt.py` **9 项**（diff/提示词契约/多 fence 提取）；N=20 失败样本 35 个复测：**救回 31/35=88.6%**（t19 15/19、t20 16/16，旧提示 16/35）；acceptance2 **55/55**
- **repair pass-2 反证提示（stuck 轮）**：`repair_user_message(..., stuck=True)` 追加 `REPAIR_COUNTER`（上轮 repair 输出与输入**逐字节相同**时启用：反证「重发同一程序必然同样失败」+ 强制对 diff 首行具体输入逐操作数求值、源码算术胜过领域记忆）；`pipeline_fix` 记录 prev_in/prev_out 自动判定 stuck，`repair_eval.py` 支持 `--max-repairs 2`（pass-1 证据提示 → pass-2 卡死样本反证）；N=20 失败样本 35 个复测（deepseek-v4-pro）：pass-1 **34/35**，唯一卡死 t19_cal s15（`leap_1900:true` 错误信念、输出与输入相同）pass-2 反证救回 → **35/35=100%**（上轮 31/35）；`test_repair_prompt` 扩至 **14 项**并首次挂进 acceptance2 → **56/56**
- **repair 端到端 N≥20 复测（②）**：`pipeline_n.py`（冻结首稿样本逐个 `pipeline_fix --skip-generate` → lint→grade→repair×2 → 跨样本聚合，resume-safe）；`ark_dsv4pro_n20_e2e` 20×30 全流水线：first **26.2** → lint **26.85** → repair **29.85/30**（min 29 / max 30，600 解 597 过，仅残 3 败：s11 t19_cal / s02 t25_tokenize / s08 t28_ini_merge）；首稿均值与 sample_summary 26.2 逐点吻合（交叉校验）；lint +13（t27 12→20 L014、t30 7→9、t25 14→17），repair +60（t19 1→19、t20 4→20、t30 9→20）；`test_pipeline_n` 7 项挂进 acceptance2 → **57/57**
- **端到端残余 3 败治理 → 30/30**：诊断三根因——s02/t25 多余 `}` 令 `~i<n` 提前闭合（`i=i+1` 逃逸，L016 误删 main 合法闭括号）、s08/t28 `merged=bm` 共享存储致 `Z(K(bm))` 计数漂移、s11/t19 两臂字面量互换；治理 = **lint L018**（循环增量逃逸，整文件 parse-oracle，排 L016 前）+ **AGENT_CARD 陷阱 22**（map/list 赋值共享存储）+ repair checklist 三 bullet（Swapped arm literals / Aliased count / Unflushed buffer）；`residual_fix.py` 定向复测（只重修 3 对，597 通过结果不动）→ **3/3 救回**（s11 pass1、s02/s08 pass2），e2e repair **29.85 → 30.0（600/600）**；L018 全量扫描 600 首稿仅命中 s02/t25；test_lint_fix **69/69**、test_repair_prompt **18/18**，acceptance2 **57/57**
- **wasm Sp/J（freestanding 子集补齐）**：`ft/wasm_min.py` 增 `ft_split`/`ft_join`（Python `str.split`/`str.join` 语义：空 sep 逐字符、sep/元素 `to_str`、子串共享源串字节池 offset 零拷贝；join **先物化非串元素再开 join 区**，避免 `to_str` 草稿字节落入 `[start,ft_sp)` 致结果双计——本地诊断 `J([1,2,3],"")` 曾输出 `112233`）；`Sp`/`split`/`J`/`join` 接线 + 1 参默认分隔符（`" "`/`""`）；`test_wasm_more` 增 `test_wasm_sp_j`（12 输出用例：默认/自定义/空 sep、前后及连续逗号、join 空表/整数/round-trip、别名，wasm vs VM 逐字节对齐）；acceptance2 **57/57**
- **native 默认叙事再润色（性能口径刷新）**：实测 fib22 进程内 VM **75.1/77.1/74.5ms**、native **9.7ms**（约 8×），sum1e5 VM ~119ms / native ~8ms（约 15×），`python -m ft run` 子进程 ~210ms——README/README.en/ADOPTION/tutorial08/SHOWCASE 的过时 **171ms/17×** 与 ROADMAP/NATIVE_VM 的 **380ms** 全量刷新为 75ms/8×（历史 CHANGELOG/1.4.2 博客保留原值）；AUDIT 性能表改实测双列（native sum1e5 补 ~8ms）+ `ft run` 子进程口径脚注 + 差距根因注明 12-19 旧值已因 superop/Frame 优化过时；另补提交上轮遗漏的 12 个再生成 wasm C 产物（`ft_split`/`ft_join` 运行时）；acceptance2 **57/57**
- **VM 微雕：child-frame 池沿递归下穿**：`_exec_tern`/`_exec_tern_s` 的子 frame `free` 列表由「每次激活本地」改为「沿嵌套 shape 调用下穿」——同一激活链共享一个 LIFO（首入时创建、纯局部变量、天然不跨线程，`Go` 线程各自新建），复用帧清 `locals`、`nslots==0` 复位 `slot_of/slots`（防跨 proto 旧映射遮蔽）；fib22 进程内 VM **75.3→67.6ms（-10%）**（Frame 创建 28659→约峰值深度 次/轮），文档口径 **75ms/8×→68ms/7×** 八处同步（README×2/ADOPTION/tutorial08/SHOWCASE/AUDIT/ROADMAP/NATIVE_VM，历史 CHANGELOG/博客不动）；acceptance2 **57/57**
- **VM 微雕：shape-1 行列延迟 + 子 frame slots 复用**：`_exec_tern` op1/op2 行列同步延迟到唯一可抛错点（`frame_get`/`apply_binop` 兜底前；整数比较不抛错——镜像 exec_proto 的 code_syncs「仅同步可抛错 op」规则）+ op3 对 shape 子调用复用 free 池帧的 slots 列表（shape 体无 STORE_NAME、op3 强制 nparams=1 ⇒ nslots=1，只重写参数槽即全量初始化，免 `[_MISSING]*n` 每次分配）；fib22 同机 A/B **53.1→45.5ms（-14%）**、sum1e5 持平 ~95ms，错误定位 A/B 仅一处且新版更准（base-case 残留行 → 真实出错行 3:5），文档口径 **68ms/7×→45ms/5×**、sum1e5 **119→95ms/15×→12×** 八处同步（README×2/ADOPTION/tutorial08/SHOWCASE/AUDIT/ROADMAP/NATIVE_VM）；acceptance2 **57/57**
- **VM 微雕：`_exec_tern` setup/深度记账下沉**：cProfile 定位 `_exec_tern` tottime 占比 >97% → 四处低风险下沉——① **op3 深度记账整块一次**（原每个子调用各 inc/dec；f1/f2 串行 ⇒ 链上最大深度与每个 `MAX_CALL_DEPTH` 触发点完全等价，测试只断言 `recursion limit`）② `name_cache/mutable/binop/call/exec_proto/apply_binop` 六项绑定从 setup 下沉到 op3（op1 基例仅非 int 兜底走 `_apply_binop(self.binop,…)`）③ `frame_get`/`frame_locals` 下沉到 miss 路径（基例从不触发，免每调用建绑定方法）④ `lines/cols/cur_line/cur_col` 下沉到 6 个同步块内联 `fc.lines[i]`/`self.cur_line`（基例不抛错即零成本）；同会话 A/B fib22 **58.5→46.8ms（-20%）**、sum1e5 持平 ~118ms，错误定位/递归上限/闭包帧语义不变；文档绝对口径 ~45ms 仍在噪声内不动；acceptance2 **57/57**
- **VM 微雕：`_exec_tern_s`（shape 2–5）同款下沉**：四处同款移植——① **shape-2 深度记账整块一次**（两串行调用共用一次 inc/try/finally，nparams 早 raise 由 finally 统一减）② 六项调用绑定从函数 setup 下沉到各形态调用段（shape3/5 基例不再付 `name_cache/binop/call/exec_proto` 等绑定）③ `frame_get`/`frame_locals` 下沉到 miss 路径内联 `frame.get`/`frame.locals.get` ④ `lines/cols/cur_line/cur_col` setup 绑定移除、同步块内联 `fc.lines[i]`/`self.cur_line`，op1/op2/TOS 行列同步延迟到唯一可抛错点（frame_get/apply_binop 兜底前；整数比较与 slot 命中不抛错不同步）；另补三处子帧 **slots 复用**（shape 子调用 `ffc.shape && slot_of 同一` 时只重写参数槽，免 `[_MISSING]*n` 分配）；微基准同机 best-of-5：shape3 基例 153.7→141.5ms（**-7.9%**）、shape2 17.1→15.6ms（**-8.9%**）、shape4 336.7→324.1ms（**-3.7%**）、shape3 递归 14.7→14.0ms、fib22 持平 ~47ms；错误定位/递归上限/闭包帧测试全过，acceptance2 **57/57**
- **REPL `_seen` → `_PINNED` 脏集合**：cProfile 定位 REPL 单行成本随时长线性涨（188→384→622µs，`reset_name_cache` 200 行 100 万次调用）——根因 `_seen` 每行 `extend(mod.protos)` 无限增长且全量 reset（O(行²)）；治理 = vm.py 增 **`_PINNED` 脏集合**（10 个 SP_CALL1 pin 写入点登记 `_PINNED.add(fc)`）+ **`flush_name_pins()`**（pop-loop 清空，O(pins)）取代 `reset_name_cache`，`VM.__init__` 构造时 flush（复用模块/REPL 行界同一收口），repl.py **删除 `_seen`**（reset 循环 + extend + `:clear` 清理全去，`:clear` 改 flush）；REPL 基准 400 行×3 批 **188/384/622 → 73/72/116µs**（平坦不再随时长涨，最快批 **-61%**）；fib22 best-of-5 **34.5ms 持平**（pin 写入仅 cache-miss 路径）；test_repl **21/21**，acceptance2 **57/57**
- **native 帧池（Frame/Bind 线程本地自由链）**：诊断 fib22 native 子进程 best ~17ms（20ms 边界仅 15% 余量；`call_value` 每次调用 `frame_new`+`frame_define` 各一次 malloc，fib22 ≈57k 调用 ≈11.5 万次分配）→ `frame_acquire`/`frame_release` TLS 自由链 + binds 回收进 `spare` 免二次 malloc；**闭包捕获帧 `pinned` 不入池**（去 pin 复现验证：逃逸帧被复用成自己子调用的父帧 → `frame_get` 父链成环死循环）；同机交错 A/B fib22 子进程 best **10.1→6.9ms（-32%）**、进程内 9.7→7.55ms，20ms 边界余量 15%→~65%；新增 `closure_escape` 奇偶回归用例（`mk(5)/mk(9)/mk(7)` 后闭包仍各持其值）；文档口径 **~10ms/~5× → ~7ms/~6×** 共 13 处（README×2/ADOPTION/AUDIT/ROADMAP/SHOWCASE/tutorial08/NATIVE_VM+帧池注记/index.html；历史 CHANGELOG/1.4.2 博客不动）；acceptance2 **57/57**
- **JS `JsonP` 数值装箱对齐 VM/C（ROADMAP P0 残留）**：诊断两处 JS 后端 `JsonP` 与参考语义（VM/native/C）分歧——① `Y(JsonP("2.0"))`/`1e2`/`-0.5` 给 `n`（`JSON.parse` 把 `2.0` 塌成 `2`，`FT_jfix` 只按 `!Number.isInteger` 装箱）② `JsonP("NaN")`/`"Infinity"`/`"-Infinity"` 直接抛 invalid JSON（`JSON.parse` 拒非常量，VM/C/native 均接受且 `Y=f`）→ codegen_js 运行时增 **`FT_jpre` 预扫描**（跟踪字符串/转义 + `{[`:,` 结构状态机，仅值位改写：float 形态数 token 与 NaN/Infinity 包成 `\x01` 标记串，键位/字符串内不动、非法 JSON 仍抛）+ `FT_jfix` 解标记还原 `FT_fl(parseFloat/NaN/Infinity)`；探针 26 例 VM↔JS 全对齐（含嵌套、字符串值 `"2.0"` 不误装、`02`/`2.`/`{bad` 仍报错、`+Infinity` 仍报错）；`test_floatbox` 增 4 组 JsonP 装箱回归 → **24/24**；acceptance2 **57/57**；剩余 VM≠JS 仅 `true`/`1` 键折叠（LIMITS L1 已文档化 VM Python-dict quirk，不修）
- **公开状态刷新：JS/C 语义对齐（ROADMAP P0 / LIMITS L2·L3·L6·L7）**：cProfile 复测 fib22 无新子热点（`_exec_tern` tottime ~89%，pop/append 外零子热点，best 35.0ms 持平）→ 按第 1 项自带条件顺延 → 「确认更高价值用户可见缺口」发现**公开文档失真**：ROADMAP P0「JS numeric boxing + map-key folding」与多厂商评测均已实际完成，LIMITS L2/L3/L6/L7、C_LIMITS §2·§3 仍标 open/分歧 → **31 例 VM↔JS + 6 例 C 探针 0 分歧**证实已修（`FT_map`→`new Map`+`ft_eq`、`FT_fl` 装箱、缺键三后端均抛 `key not found`、C 137/137）→ 刷新 ROADMAP（P0 两项移入 Done、状态 1.4.7 / acceptance2 57/57 / 91 例）+ LIMITS（L2/L3/L6 标 FIXED、L7 三后端一致、示例清单 43+13+5+30=91）+ C_LIMITS §2·§3 + ACCEPTANCE_ECOSYSTEM 残留 6 + 1.4 博客 Limits 两 bullet；**固化**：diff 集增 `mapkey_float`（40→41，VM/JS/C 键类型+浮点装箱三后端对齐）+ `test_c_mapkey_strict_and_miss_throw_parity`（C 缺键抛错专项，vcvars 感知）；acceptance2 **57/57**
- **`ft doc` API 文档生成（ROADMAP P1 / #408）**：cProfile 复测 fib22 无新子热点（`_exec_tern` tottime ~89%，除 pop/append 零子热点）按第 1 项自带条件顺延 → 确认更高价值用户可见缺口为 P1 `ft doc`（ACCEPTANCE X2 #408 标未落）→ `ft/doc.py`（`collect_modules` 遍历入口+传递 import → 公开 `F`/`R` 声明 + 紧邻上方 `//`/`#` 文档注释（空行截断）+ `ft.pkg`/`ft.json` 标题/描述；MD/HTML 双渲染，HTML 全量转义）+ CLI `ft doc [entry] [--format md|html] [-o] [--all]`（默认入口 ft.json entry→main.ft）+ `ft_tests/test_doc.py` **10 项**挂进 acceptance2 → **58/58**；文档同步：TOOLCHAIN 命令表、ROADMAP Done（Toolchain 加 `doc`、移除 P1「Module visibility + ft doc」行）、ACCEPTANCE X2 #408 ✅ / X4 #423 可见性 ✅（E202 本就已落）、DIAG_CODES 补 E202 行（修 visibility.py 悬空引用）
- **CI pages artifact 竞态修复**：首轮 push 后 run 51066809974 的 pages job 两次失败（①上传后 API 滞后 `Found 0 artifact(s)` ②`--failed` 重跑后同 run 残留旧 artifact `Found 2`）→ ci.yml pages job 增两步：上传前 `gh api` 清本 run 旧 `github-pages` artifact（permissions 补 `actions: write`）+ 上传后轮询等待恰 1 个可见再 `deploy-pages`；修复 push 后 run **51068779420 三 job 全绿（success）**
- **渐进类型检查器 v3（环境类型 + E203/E204）**：cProfile 复测 fib22 `_exec_tern` tottime ~87%、pop/append 外零新子热点按第 1 项自带条件顺延 → 「更高价值用户可见缺口」命中 ROADMAP P1「Stronger gradual type checker」→ checker 增**函数级环境类型**（`x=expr` 绑定 / 参数标注 n·s·b·l·m·f·u / `V x 同型字面量列表·串` 循环变量；重绑为未知即清除，函数作用域与运行时一致，Lambda/嵌套 FnDef 环境隔离）+ **E203 not callable**（`x=5; x(1)`、`5(1)`、`"x"()`）+ **E204 not indexable**（int/float/bool/null/record/func 索引）+ **E201 扩展**（bool/null/map/list/record/func 参与 `+`、bool/null/record/func 参与 `-* /%`，即运行期 `not a number` 的对提前静态报出）+ W201 实参/尾表达式改用环境类型；全仓 909 个 .ft 扫描新码 **0 误报**，test_checker_v2 扩至 **34 项**，acceptance2 **58/58**；DIAG_CODES / AGENT_CARD Checker tip 同步
- **渐进类型检查器 v4（跨函数返回类型推断）**：cProfile 复测 fib22 `_exec_tern` tottime ~96%、pop/append 外零新子热点按第 1 项自带条件顺延 → P1 type checker 后续增量（上轮记录「跨函数返回类型推断」）→ checker 增 **`fn_ret`**（顶层用户函数：返回标注 `F f() n = …` 优先；否则尾表达式+全部 `return` 值的公共已知类型，多路径不一致/任一未知即 unknown；未标注调用链 8 轮 fixpoint 解析；局部变量遮蔽同名函数仍 unknown）→ 调用结果喂入 **E201**（`f()+"x"` f 返回 num）、**E203**（`f()()`）、**E204**（`f()[0]`，num 伪类型补进索引检查）、**W201**（调用实参为调用结果）；全仓扫描与改前基线**逐字节一致**（397 diags、0 新增 = 0 误报），test_checker_v2 扩至 **42 项**，acceptance2 **58/58**；DIAG_CODES v2 说明 / AGENT_CARD Checker tip 同步
- **渐进类型检查器 v5（内建返回类型 + E205 索引键 + `/` 整除修正）**：cProfile 复测 fib22 `_exec_tern` tottime ~96%、pop/append 外零新子热点按第 1 项自带条件顺延 → 按上轮记录 P1 剩余增量做「内建返回类型、索引键类型」→ ① builtins.py 增 **`BUILTIN_RET`** 表（`Z`/`Floor`/`Now`→int、`Lwr`/`Sv`/`Fmt`→str、`H`/`Exist`/`Write`→bool、`Rg`/`Sp`/`Lines`/`Srt`→list、`Sm`/`Pow`→num、`O`/`Assert`/`Sleep`→null 等 100+ 固定返回）+ checker `_builtin_ret` 参数相关推断（`C`/`P`/`S`/`Sl`/`D`/`Or`/`Ab`/`min`/`max`/`clamp` 按实参已知类型，遮蔽时仍 unknown）→ 喂入 E201/E203/E204/W201（`Z([1])+"x"`→E201、`Z([1])[0]`→E204、`g(Z([1]))` 标注 s→W201）② **E205 索引键类型**：list/str 用 str/null/float/list/map/record/func 键索引（get+set 均查，运行期必 TypeError）；bool 键合法（`True==1`）、`num` 可能为 int 不触发、map 任意键不触发 ③ 修 **`/` 类型推断**（原一律 float vs VM/JS `int//int`→int）：首轮 E205 曾误报 400 处全因 `mid=n/2` 被推成 float → int/int→int、带 float→float、num 参与→unknown；全仓扫描与基线**逐字节一致**（397 diags、0 新增 = 0 误报），test_checker_v2 扩至 **54 项**，acceptance2 **58/58**；DIAG_CODES（E205 行 + v2 说明重写）/ AGENT_CARD Checker tip 同步
- **渐进类型检查器 v6（记录字段类型 + 多赋值解构元素类型）**：cProfile 复测 fib22 `_exec_tern` tottime ~96%、pop/append 外零新子热点按第 1 项自带条件顺延 → 按上轮记录 P1 剩余增量做「记录字段类型、多赋值解构元素类型」→ ① **记录字段类型**：`rec_fields`/`rec_ann`（字段标注 `x:n`、`inner:Pt`→record；无标注字段全程序 RecLit 同型字面量推断——记录不可变、任一构造点未知即阻断）+ `env_rec`/`fn_rec` 记录身份追踪（标注参数 `p:Pt` / RecLit 绑定 / `F mk() Pt` 返回，嵌套 `b.inner.x` 链式解析）→ `type_of(Field)` 喂 E201/E203/E204/E205/W201（`p.x+"a"`→E201、`p.x[0]`→E204、`p.xs["a"]`→E205）+ **E003 已知记录缺字段**（`p.z`）+ **W201 RecLit 值 vs 字段标注**（`Pt{x:"s"}`）+ 记录名标注不再 W103 ② **多赋值解构**：`a,b=1,2`（ListLit 同型）/ `a,b="hi"` → 各名记元素类型，混合/未知保持 unknown ③ **`V x 容器变量`**：`env_elem` 记录 ListLit 绑定的元素类型（`xs=[1,2]; V x xs`→x:num、串别名同）；全仓扫描 2931 文件与基线**逐字节一致**（397 diags、0 新增 = 0 误报），test_checker_v2 扩至 **65 项**，acceptance2 **58/58**；DIAG_CODES（v2 说明记录字段/多赋值两节 + W201 示例）/ AGENT_CARD Checker tip 同步
- **渐进类型检查器 v7（E206 非 record 字段访问）**：cProfile 复测 fib22 `_exec_tern` tottime ~96%、pop/append 外零新子热点按第 1 项自带条件顺延 → 按上轮记录的可选增量做「字段访问对象已知非 record 时报错需新诊断码」→ 先探运行时语义（`field on int/float/str/bool/NoneType/list/Function` 必错、**map 字段访问返回 null 合法**、Result `.v` 合法）→ checker 增 **E206**（`_NOT_FIELD={str,list,bool,null,func}` ∪ 数值类型；`x=5; x.y`、`s.foo`、`xs.foo`、`Z([1]).foo`、`p.x.foo`（字段已知 int）、`f().foo`（f 返回 n）、标注参数/`V x` 元素类型均触发；map/record/Result/unknown 永不触发，已知记录缺字段仍走 E003）；18 例正/负探针全过，全仓扫描与改前基线**逐字节一致**（253 diags、0 新增 = 0 误报），test_checker_v2 扩至 **68 项**，acceptance2 **58/58**；DIAG_CODES（E206 行 + v2 说明）/ AGENT_CARD Checker tip 同步

## 下一步（按优先级 · 自动任务请按此顺序）

**清单高位项已清空；以下均为可选打磨项，做前先确认没有更高价值的用户可见缺口。**

1. （可选）VM 微雕（fib22 ~45ms 再压，仅低风险热点；wasm Sp/J、native 叙事、行列延迟/slots 复用、`_exec_tern` setup/深度下沉、`_exec_tern_s` 同款下沉均已完成；**暂无明确热点，cProfile 再定位后才做**——2026-12-22 复测 `_exec_tern` tottime 96% 但内部已无新子热点（pop/append 合计 3.5%，py3.11+ try/except 零成本））

> 已完成：`任务包/真实示例 … 或 1 个 CLI 应用`（2026-12-20 取 CLI 应用分支）。
> 已完成：`文档：生成流水线 5 步上手`（2026-12-20）。
> 已完成：`任务包再 +2–5 题（t21–t25）`（2026-12-20）。
> 已完成：`站点/tutorial 补生成流水线一节`（2026-12-20 site/docs.html 第 6 章）。
> 已完成：`ADOPTION 接入样例补全（gen_pipeline 任务目录 + CI 片段）`（2026-12-20 examples/gentask + ADOPTION starter kit）。
> 已完成：`站点接入样例页`（2026-12-21 site/docs.html 6.4 + CI.md 接入方门禁交叉链）。
> 已完成：`Cookbook/示例补 CLI 模式 2 例（Argv 分发 / Guard(JsonP) 容错）`（2026-12-21 41_cli_dispatch + 42_guard_json）。
> 已完成：`示例/文档补 JSON 持久化迷你应用`（2026-12-21 cookbook 43_json_store + test_json_store 6 项）。
> 已完成：`任务包 t26–t30`（2026-12-21 multimodel 30 题 gold 30/30）；本行因方向纠偏不改变下一步优先级。
> 已完成：`真实应用补全第二形态（库存迷你 CLI）`（2026-12-21 inv.ft + test_cli_inv 8 项）；第 1 项无 API key 顺延。
> 已完成：`CLI 双形态挂进站点/教程示例导航`（2026-12-21 site/docs.html 真实应用一节 + tutorial README 双形态链接）；第 1 项无 API key 顺延。
> 已完成：`N≥20 Pro 档首稿采样评测`（2026-12-21 sample_eval.py + ark_dsv4pro_n20 20 样本 mean 26.2/30 std 1.47）；API key 本轮可用，第 1 项直接做。
> 已完成：`真实应用补全第三形态（笔记标签 CLI）`（2026-12-21 notes.ft + test_cli_notes 9 项 + 三形态文档）。
> 已完成：`掉分题机械错误固化为 lint L014–L017`（2026-12-21 诊断 62 失败样本 → 4 条规则救回 13，test_lint_fix 64/64，acceptance2 53/53）；t19/t20 逻辑错误归 repair 阶段（流水线已具备），清单第 1 项完成。
> 已完成：`真实应用补全第四形态（日志轮转 CLI）`（2026-12-21 logs.ft 纯文本轮转 + test_cli_logs 10 项 + 四形态文档）。
> 已完成：`真实应用补全第五形态（词频语料 CLI）`（2026-12-21 wc.ft 派生词频 map + test_cli_wc 11 项 + 五形态文档；acceptance2 55/55）；清单第 1 项完成。
> 已完成：`repair 阶段治理 t19/t20 掉分逻辑题`（2026-12-21 repair 提示证据化+诊断先行 + extract_ft_repair；N=20 失败样本 35 个复测救回 31/35=88.6%（t19 15/19、t20 16/16）；test_repair_prompt 9 项；acceptance2 55/55）。
> 已完成：`repair pass-2 反证提示（stuck 轮）`（2026-12-21 REPAIR_COUNTER + pipeline_fix prev_in/prev_out stuck 判定 + repair_eval --max-repairs 2；35 个失败样本复测 **35/35=100%**（pass-1 34 + pass-2 卡死样本反证救回 1）；test_repair_prompt 扩至 14 项并挂进 acceptance2 → **56/56**）；清单第 1 项剩 ② 端到端 N≥20 复测。
> 已完成：`repair 阶段端到端 N≥20 复测`（2026-12-21 pipeline_n.py 冻结首稿逐样本跑完整 lint→grade→repair×2；20×30：first 26.2 → lint 26.85 → **repair 29.85/30**（残 3 败）；test_pipeline_n 7 项 → acceptance2 **57/57**）；清单第 1 项 ①② 全部完成，新首项改为残余 3 败治理。
> 已完成：`端到端残余 3 败治理`（2026-12-21 诊断三根因 → lint L018 循环增量逃逸 + AGENT_CARD 陷阱 22 赋值共享 + repair checklist 三 bullet；residual_fix.py 定向复测 3/3 救回，e2e repair **29.85→30.0（600/600）**；test_lint_fix 69、test_repair_prompt 18，acceptance2 57/57）；清单第 1 项完成，剩余均为可选打磨项。
> 已完成：`wasm Sp/J（freestanding 子集）`（2026-12-22 ft_split/ft_join + Sp/J 接线 + test_wasm_sp_j 12 用例 wasm↔VM 对齐；acceptance2 57/57）；清单第 1 项子项完成，剩 VM 微雕 / native 叙事。
> 已完成：`native 默认叙事再润色`（2026-12-22 实测 fib22 VM 75ms/native 10ms≈8×、sum1e5 ≈15×，README×2/ADOPTION/tutorial08/SHOWCASE 171ms·17×→75ms·8×，ROADMAP/NATIVE_VM 380→75，AUDIT 双列+`ft run` 子进程口径；acceptance2 57/57）；清单第 1 项子项完成，剩 VM 微雕。
> 已完成：`VM 微雕 free 池下穿`（2026-12-22 `_exec_tern`/`_exec_tern_s` 递归共享子 frame LIFO + 复用清 locals/复位 slot，fib22 75.3→67.6ms **-10%**，文档口径 75/8→68/7 八处同步；acceptance2 57/57）；清单第 1 项子项完成。
> 已完成：`VM 微雕 shape-1 行列延迟 + slots 复用`（2026-12-22 op1/op2 同步延迟到可抛错点 + shape 子帧 slots 复用免每次分配，fib22 同机 53.1→45.5ms **-14%**，错误定位 A/B 仅一处更准，文档口径 68/7→45/5、sum1e5 119→95/15→12 八处同步；acceptance2 57/57）；清单第 1 项子项完成。
> 已完成：`VM 微雕 _exec_tern setup/深度下沉`（2026-12-22 深度整块一次 + op3 专属绑定 + miss 路径 frame_get + 同步块内联，fib22 同会话 58.5→46.8ms **-20%**；acceptance2 57/57）；清单第 1 项子项完成，剩 `_exec_tern_s`（shape 2–5）。
> 已完成：`VM 微雕 _exec_tern_s 同款下沉`（2026-12-22 shape-2 深度整块一次 + 六项绑定下沉 + frame_get/locals miss 内联 + 行列延迟到抛错点 + 三处子帧 slots 复用；shape3 基例 **-7.9%**、shape2 **-8.9%**、shape4 **-3.7%**，fib22 持平；acceptance2 57/57）；清单第 1 项子项完成，VM 微雕已无明确热点。
> 已完成：`REPL _seen → _PINNED 脏集合`（2026-12-22 10 个 pin 写入点登记 + flush_name_pins O(pins) + VM.__init__ 收口 + repl 删 _seen；REPL 基准 188/384/622→73/72/116µs 平坦、fib22 34.5ms 持平，acceptance2 57/57）；清单第 2 项 REPL 部分完成，剩 native 20ms 边界调优。
> 已完成：`native 20ms 边界调优（帧池）`（2026-12-22 第 1 项 cProfile 无新子热点按规则顺延 → `call_value` Frame/Bind TLS 自由链 + 闭包 pin；同机 A/B fib22 子进程 best **10.1→6.9ms（-32%）**、20ms 边界余量 15%→~65%，closure_escape 回归用例，文档 13 处 ~10ms/~5×→~7ms/~6×；acceptance2 57/57）；清单第 2 项完成，剩第 1 项 VM 微雕（cProfile 无明确热点）。
> 已完成：`JS JsonP 数值装箱对齐 VM/C`（2026-12-22 第 1 项 cProfile 复测仍无新热点按规则顺延 → 「确认更高价值用户可见缺口」发现 ROADMAP P0 残留：JS `Y(JsonP("2.0"))`=`n`/`NaN` 抛错 vs VM `f`/接受；`FT_jpre` 结构状态机预扫描 + `FT_jfix` 解标记，26 探针 VM↔JS 全对齐，test_floatbox 24/24，acceptance2 57/57）；剩余 VM≠JS 仅 L1 已文档化 quirk。
> 已完成：`公开状态刷新（JS/C 语义对齐 P0/L2/L3/L6/L7 文档+固化）`（2026-12-22 第 1 项 cProfile 无新热点顺延 → 31+6 探针 0 分歧证实 ROADMAP P0/LIMITS 多项已修但文档标 open → ROADMAP/LIMITS/C_LIMITS/ACCEPTANCE_ECOSYSTEM/博客刷新 + diff 41 例 + C 缺键抛错专项；acceptance2 57/57）；清单第 1 项 cProfile 无热点继续顺延。
> 已完成：`ft doc API 文档生成`（2026-12-22 第 1 项 cProfile 无新热点顺延 → P1/#408 用户可见缺口；ft/doc.py + CLI + test_doc 10 项 → acceptance2 **58/58**；TOOLCHAIN/ROADMAP/ACCEPTANCE/DIAG_CODES 同步）；清单第 1 项 cProfile 无热点继续顺延。
> 已完成：`渐进类型检查器 v3（环境类型 + E203/E204）`（2026-12-22 第 1 项 cProfile 无新热点顺延 → ROADMAP P1 type checker；函数级 env + not callable/not indexable + E201 扩展，909 文件 0 误报，test_checker_v2 34 项，acceptance2 **58/58**）；清单第 1 项 cProfile 无热点继续顺延，type checker P1 尚有后续增量（跨函数返回类型推断、索引键类型等）。
> 已完成：`渐进类型检查器 v4（跨函数返回类型推断）`（2026-12-22 第 1 项 cProfile 无新热点顺延 → P1 type checker 后续增量；`fn_ret` 注解优先+尾/return 公共类型+fixpoint，调用结果喂 E201/E203/E204/W201，全仓扫描与基线逐字节一致 0 新增误报，test_checker_v2 42 项，acceptance2 **58/58**）；清单第 1 项 cProfile 无热点继续顺延，type checker P1 剩余增量（索引键类型、内建返回类型如 Len→int/Lwr→str 等）。
> 已完成：`渐进类型检查器 v5 内建返回类型 + E205 索引键 + / 整除修正`（2026-12-22 第 1 项 cProfile 无新热点顺延 → 上轮记录的 P1 剩余增量；`BUILTIN_RET` 表 + `_builtin_ret` 参数相关推断 + E205（list/str 坏键 get/set）+ `/` int//int→int 修正（首轮 400 个 E205 误报全因此）；全仓扫描与基线逐字节一致 397 diags 0 新增，test_checker_v2 54 项，acceptance2 **58/58**）；清单第 1 项 cProfile 无热点继续顺延，type checker P1 剩余增量（记录字段类型、多赋值解构元素类型）。
> 已完成：`渐进类型检查器 v6 记录字段类型 + 多赋值解构元素类型`（2026-12-22 第 1 项 cProfile 复测 `_exec_tern` tottime ~96% 零新子热点顺延 → 上轮记录的 P1 剩余增量；`rec_fields`/`env_rec`/`fn_rec` 记录身份追踪 → `p.x` 喂 E201/E203/E204/E205 + E003 已知记录缺字段 + W201 RecLit 值 vs 字段标注 + 记录名标注免 W103 + 嵌套字段链；`a,b=1,2`/`a,b="hi"` 解构元素类型 + `env_elem` 让 `V x xs` 拿到元素类型；全仓 2931 文件与基线逐字节一致 397 diags 0 新增误报，test_checker_v2 **65 项**，acceptance2 **58/58**）；清单第 1 项 cProfile 无热点继续顺延，type checker 可选增量（字段访问对象已知非 record 时报错需新诊断码）。
> 已完成：`渐进类型检查器 v7 E206 非 record 字段访问`（2026-12-22 第 1 项 cProfile 复测零新子热点顺延 → 上轮记录的可选增量；探运行时语义（map 字段访问返回 null 合法）后增 E206：`_NOT_FIELD`∪ 数值类型上的字段访问静态报出，18 例正/负探针全过，全仓与基线逐字节一致 253 diags 0 新增误报，test_checker_v2 **68 项**，acceptance2 **58/58**）；清单第 1 项 cProfile 无热点继续顺延，type checker 已记录增量全部完成。

## 方向纠偏（2026-12-21 · t26–t30 轮）

- 本轮按幻觉的「下一步=t26–t30」做了评测扩题，**跳过了真实第一可做项「真实应用补全第二形态」**——属「跳过更高优先级」偏航信号。
- **降权**：评测再扩题（t31+）从默认动作降为「1–2 均不可做才考虑」；**置顶**：真实应用第二形态（notes/库存 CLI）。
- t26–t30 本身属「评测」对齐面且 gold 30/30 / acceptance2 51/51 全绿，保留不回滚；后续不得再以任务包连续替代清单首项。

## 方向判对（每轮记录）

| 轮次 | 判定 | 说明 | 纠偏动作 |
|---|---|---|---|
| 2026-12-20 parser list-stmt | OK | 按优先级做第 2 项（第 1 项无 API key 顺延）；解析/语句位可用性，对齐「AI 生成好用」 | — |
| 2026-12-20 L005 range | OK | 按优先级做 lint 修复（第 1 项无 API key 顺延）；生成流水线 lint 关卡产出合法 FT，对齐「AI 生成好用」 | — |
| 2026-12-20 CLI todo.ft | OK | 按优先级做第 2 项（第 1 项无 API key 顺延）；用户可见真实示例 + AGENT_CARD CLI 模式，对齐「生态级/可开发/AI 好用」 | — |
| 2026-12-20 生成流水线 5 步文档 | OK | 按优先级做第 2 项（第 1 项无 API key 顺延）；README/GEN_PIPELINE 上手文档，对齐「AI 生成好用 + 生态级」 | — |
| 2026-12-20 任务包 t21–t25 | OK | 按优先级做第 2 项（第 1 项无 API key 顺延）；字符串/解析/状态机 5 题扩评测面，对齐「AI 生成好用 + 生态级」 | — |
| 2026-12-20 站点生成流水线专章 | OK | 按优先级做第 2 项（第 1 项无 API key 顺延）；站点第 6 章 + tutorial 路径，生态可见文档，对齐「生态级 + AI 生成好用」 | — |
| 2026-12-20 ADOPTION starter kit | OK | 按优先级做第 2 项（第 1 项无 API key 顺延）；可复制任务目录 + CI 片段，生态接入成本直接可见，对齐「生态级 + 可开发」 | — |
| 2026-12-21 站点接入样例页 | OK | 按优先级做第 2 项（第 1 项无 API key 顺延）；站点 6.4 + CI.md 交叉链把接入路径铺到教程/CI 文档，对齐「生态级 + 可开发」 | — |
| 2026-12-21 Cookbook CLI 2 例 | OK | 按优先级做第 2 项（第 1 项无 API key 顺延）；Argv 分发 / Guard(JsonP) 可复制 CLI 模式，用户可见示例生态，对齐「可开发好用 + 生态级」 | — |
| 2026-12-21 JSON store 迷你应用 | OK | 按优先级做第 2 项（第 1 项无 API key 顺延）；cookbook 43 + 6 项契约测试补齐持久化模式，对齐「可开发好用 + 生态级」 | — |
| 2026-12-21 任务包 t26–t30 | **fix** | 误认下一步为评测扩题，跳过清单第 1 可做项「真实应用补全第二形态」；产出本身对齐「评测」且全绿保留 | 评测扩题降权、真实应用形态置顶；commit 标 direction-fix |
| 2026-12-21 CLI 形态二 inv.ft | OK | 按优先级做第 2 项（第 1 项无 API key 顺延），正是上轮纠偏置顶项；map 键控库存 CLI + 8 项契约 + 双形态文档，对齐「可开发好用 + 生态级 + AI 好用」 | — |
| 2026-12-21 CLI 双形态导航 | OK | 按优先级做第 2 项（第 1 项无 API key 顺延）；站点真实应用一节 + tutorial 学后路径把双形态铺进示例导航，对齐「生态级 + 可开发好用」 | — |
| 2026-12-21 N≥20 采样评测 | OK | 按优先级做第 1 项（API key 本轮可用，未顺延）；N=20 首稿均值/方差给评测协议提供多次平均证据，掉分题直接指向后续 lint/repair 治理，对齐「AI 生成好用 + 生态级」 | — |
| 2026-12-21 CLI 形态三 notes.ft | OK | 按优先级做清单第 1 项（真实应用第三形态）；嵌套 tags + 成员过滤 + 标签频次聚合，9 项契约挂 acceptance2，三形态文档同步，对齐「生态级 + 可开发好用」 | — |
| 2026-12-21 lint L014–L017 | OK | 按优先级做清单第 1 项（掉分题治理的 lint 半边）；诊断 N=20 的 62 个失败样本，4 条错误类门控规则机械救回 13 个（t27 全数），剩余 t19/t20 为逻辑错误归既有 repair 阶段，对齐「AI 生成好用 + 生态级」 | — |
| 2026-12-21 CLI 形态四 logs.ft | OK | 按优先级做清单第 1 项（真实应用第四形态）；纯文本日志轮转 CLI（无 JSON，Read/App/Lines/Exist + 编号文件覆盖轮转）+ 10 项契约挂 acceptance2 + 四形态文档同步，对齐「生态级 + 可开发好用 + AI 好用」 | — |
| 2026-12-21 CLI 形态五 wc.ft | OK | 按优先级做清单第 1 项（真实应用第五形态·词频/统计类）；追加式语料 → 派生词频 map（tokenize+fold+SrtK top-N）+ 11 项契约挂 acceptance2 + 五形态文档同步，对齐「生态级 + 可开发好用 + AI 好用」 | — |
| 2026-12-21 repair 治理 t19/t20 | OK | 按优先级做清单第 1 项（repair 阶段治理，API key 本轮可用未顺延）；诊断→提示证据化+诊断先行→N=20 失败样本复测 31/35 救回，直接提升生成流水线 repair 关卡，对齐「AI 生成好用 + 生态级」 | — |
| 2026-12-21 repair pass-2 反证 | OK | 按优先级做清单第 1 项的 ①（API key 可用未顺延）；对上轮输出与输入逐字节相同的卡死样本追加反证提示，N=20 失败样本复测 **35/35=100%**（上轮 31/35），test_repair_prompt 14 项挂进 acceptance2（56/56），直接提升 repair 关卡，对齐「AI 生成好用 + 生态级」 | — |
| 2026-12-21 repair 端到端 N≥20 | OK | 按优先级做清单第 1 项的 ②（API key 可用未顺延）；冻结首稿复用为 generate 阶段、逐样本跑完整 lint→grade→repair×2，端到端均值 **29.85/30**（first 26.2→lint 26.85→repair）直接量化「AI 生成好用」，残 3 败已立为新首项 | — |
| 2026-12-21 残余 3 败治理 | OK | 按优先级做清单第 1 项（API key 可用未顺延）；诊断三根因（L016 误删/赋值共享/臂字面量互换）→ lint L018 + AGENT_CARD 陷阱 22 + repair checklist 三 bullet，`residual_fix.py` 定向复测 3/3 救回（597 通过结果不动），端到端 repair **29.85→30.0（600/600）**，acceptance2 57/57，直接对齐「AI 生成好用 + 生态级」 | — |
| 2026-12-22 wasm Sp/J | OK | 按优先级做清单第 1 项子项（wasm Sp/J，可选打磨首项内，非默认 VM 微优化）；freestanding wasm 后端补齐 split/join 与 VM 逐字节对齐（E4 运行时子集更完整），对齐「生态级 + AI 好用」 | — |
| 2026-12-22 native 默认叙事润色 | OK | 按优先级做清单第 1 项子项（native 叙事，非 VM 默认微优化）；诊断出文档性能口径停留在 12-19 的 171ms/17×（VM 其后三轮优化至 75ms），实测刷新 README×2/ADOPTION/tutorial08/SHOWCASE/AUDIT/ROADMAP/NATIVE_VM 七处并补 `ft run` 子进程口径，文档可信度对齐「生态级 + 可开发」 | — |
| 2026-12-22 VM 微雕 free 池下穿 | OK | 按优先级做清单第 1 项（列表首项即 VM 微雕，属「该项就是列表第一项」豁免）；微基准定位子 frame 分配/池化热点 → 低风险改法（free 沿递归下穿、纯局部不跨线程），fib22 **-10%** 直接提速开发迭代，文档口径同步八处，acceptance2 57/57，对齐「可开发 + 生态级」 | — |
| 2026-12-22 VM 微雕 shape-1 行列延迟+slots 复用 | OK | 按优先级做清单第 1 项（列表首项即 VM 微雕，豁免）；cProfile 定位 `_exec_tern` tottime 占比 >90% → 两处低风险改法（行列同步延迟到可抛错点、shape 子帧 slots 复用），fib22 同机 **-14%**，错误定位 A/B 验证仅一处且更准，文档口径八处同步，acceptance2 57/57，对齐「可开发 + 生态级」 | — |
| 2026-12-22 VM 微雕 setup/深度下沉 | OK | 按优先级做清单第 1 项（列表首项即 VM 微雕，豁免）；cProfile 定位 `_exec_tern` tottime >97% → 四处低风险下沉（深度整块一次语义等价 / op3 专属绑定 / miss 路径绑定 / 同步块内联），同会话 fib22 **-20%**，错误定位与递归上限测试全过、acceptance2 57/57，对齐「可开发 + 生态级」 | — |
| 2026-12-22 VM 微雕 _exec_tern_s 同款下沉 | OK | 按优先级做清单第 1 项（列表首项即 VM 微雕，该项明列 `_exec_tern_s` 同款下沉，豁免）；四处同款移植 + 三处 slots 复用，shape3 基例 **-7.9%** / shape2 **-8.9%** / shape4 **-3.7%**、fib22 持平无回归，错误定位/递归上限/闭包帧测试全过、acceptance2 57/57，对齐「可开发 + 生态级」 | — |
| 2026-12-22 REPL _seen → _PINNED | OK | 按优先级做清单第 2 项（第 1 项 cProfile 无新热点顺延；REPL `_seen` 正是清单点名项，非默认 VM 微优化）；cProfile 定位 REPL 单行成本 O(行²) 增长 → pin 写入点登记脏集合 + flush O(pins)，REPL 基准平坦化 **-61%**、fib22 零回归、acceptance2 57/57，对齐「可开发 + 生态级」 | — |
| 2026-12-22 native 帧池边界调优 | OK | 按优先级做清单第 2 项（第 1 项 cProfile 复测无新子热点，按该项自带条件顺延）；`call_value` 每调用 2 次 malloc → Frame/Bind TLS 池化 + 闭包 pin，fib22 同机 A/B **-32%**、20ms 边界余量 15%→~65%，closure_escape 回归守住逃逸帧语义，文档 13 处口径同步，对齐「可开发 + 生态级」 | — |
| 2026-12-22 JS JsonP 数值装箱对齐 | OK | 按优先级做清单第 1 项（cProfile 复测无新热点，按该项自带条件顺延）→ 按「确认更高价值用户可见缺口」发现 ROADMAP P0 残留：JS 后端 `JsonP("2.0")` 丢 float 标签、`JsonP("NaN")` 抛错（VM/C/native 均 `f`/接受）；`FT_jpre` 预扫描 + `FT_jfix` 解标记使 JS 与参考语义对齐，26 探针全对齐、test_floatbox 24/24、acceptance2 57/57，直接对齐「生态级 + AI 好用」（跨后端 JSON 语义一致） | — |
| 2026-12-22 公开状态刷新（JS/C 语义对齐文档） | OK | 第 1 项 cProfile 无新热点按自带条件顺延 → 「确认更高价值用户可见缺口」发现 ROADMAP 两个 P0 与 LIMITS L2/L3/L6/L7、C_LIMITS §2·§3 均标 open/分歧但实测已修（31 例 VM↔JS + 6 例 C 探针 0 分歧），公开状态失真会误导贡献者与读文档的生成器；刷新 5 处文档 + 2 处测试固化（diff 41 例三后端 + C 缺键抛错专项），acceptance2 57/57，对齐「生态级 + AI 好用」 | — |
| 2026-12-22 `ft doc` API 文档生成 | OK | 第 1 项 cProfile 复测无新热点按自带条件顺延 → 「确认更高价值用户可见缺口」命中 ROADMAP P1 / ACCEPTANCE X2 #408 `ft doc`（包生态公开缺口）；MD/HTML 双格式 + 文档注释提取 + 私有边界（E202 同源 `_` 约定），test_doc 10 项挂 acceptance2 → **58/58**，直接对齐「生态级 + 可开发」（包作者一键出 API 文档） | — |
| 2026-12-22 渐进类型检查器 v3 | OK | 第 1 项 cProfile 复测无新热点按自带条件顺延 → 「更高价值用户可见缺口」命中 ROADMAP P1「Stronger gradual type checker」；函数级环境类型 + E203 not callable + E204 not indexable + E201 扩展到运行期必错对，909 个 .ft 0 误报、test_checker_v2 34 项、acceptance2 58/58，直接对齐「AI 生成好用 + 可开发」（静态阶段拦住调用/索引/算术三类必错代码） | — |
| 2026-12-22 渐进类型检查器 v4 跨函数返回推断 | OK | 第 1 项 cProfile 复测无新热点按自带条件顺延 → 按上轮记录的 P1 type checker 后续增量做「跨函数返回类型推断」；`fn_ret`（注解优先 + 尾/return 公共类型 + fixpoint 链）让调用结果进入 E201/E203/E204/W201 判定，全仓扫描与基线逐字节一致（0 新增误报）、test_checker_v2 42 项、acceptance2 58/58，直接对齐「AI 生成好用 + 可开发」（跨函数的调用/索引/拼接必错在静态阶段报出） | — |
| 2026-12-22 渐进类型检查器 v5 内建返回+E205 | OK | 第 1 项 cProfile 复测无新热点按自带条件顺延 → 按上轮记录的 P1 剩余增量做「内建返回类型、索引键类型」；`BUILTIN_RET`+参数相关推断让 `Z`/`Lwr`/`Write` 等 100+ 内建结果进入 E201/E203/E204/W201，E205 拦 list/str 坏键索引（运行期必 TypeError），顺带修正 `/` int//int→int（首轮 400 误报根因）；全仓扫描与基线逐字节一致 0 新增误报、test_checker_v2 54 项、acceptance2 58/58，直接对齐「AI 生成好用 + 可开发」（静态阶段拦住内建结果拼接/索引与坏键访问三类必错代码） | — |
| 2026-12-22 渐进类型检查器 v6 记录字段+解构元素 | OK | 第 1 项 cProfile 复测 `_exec_tern` tottime ~96% 零新子热点按自带条件顺延 → 按上轮记录的 P1 剩余增量做「记录字段类型、多赋值解构元素类型」；`rec_fields`/`env_rec`/`fn_rec` 让 `p.x`/`mk().x`/`b.inner.x` 进入 E201/E203/E204/E205 判定并新增 E003 缺字段与 W201 字段值冲突，解构/`V x xs` 元素类型同补齐；全仓 2931 文件与基线逐字节一致 0 新增误报、test_checker_v2 65 项、acceptance2 58/58，直接对齐「AI 生成好用 + 可开发」（静态阶段拦住记录字段访问/拼接与解构误用） | — |
| 2026-12-22 渐进类型检查器 v7 E206 | OK | 第 1 项 cProfile 复测零新子热点按自带条件顺延 → 按上轮记录的可选增量做「字段访问对象已知非 record 时报错」；先探运行时（map 字段访问返回 null 合法、Result `.v` 合法），E206 只拦必错类型（int/float/num/str/bool/null/list/func），18 例正/负探针全过、全仓与基线逐字节一致 0 新增误报、test_checker_v2 68 项、acceptance2 58/58，直接对齐「AI 生成好用 + 可开发」（静态阶段拦住字段访问误用第四类必错代码） | — |


## 执行约定（定时任务）

1. 读「下一步」，**从上到下**找第一项可做项；只有当该项明确需要 API key/外部资源且不可用时才顺延
2. 一轮只做 **一个** 明确增量；禁止无限堆 VM 窥孔优化除非该项就是列表第一项
3. 跑相关测试，尽量 `python ft_bench/acceptance2.py` 全绿
4. 更新本文件「当前进度」（简短）与「下一步」
5. `git add` 相关文件（勿密钥）→ `git commit -m "auto: ..."` → `git push origin main`，push 失败重试一次
6. **方向判对**：对照「生态级 + AI 好用 + 可开发」；偏航则写「方向纠偏」并调优先级
7. **CI 硬门禁**：push 后必须用 `.tools/gh/bin/gh.exe`（或 PATH 的 gh）`run list` / `run watch <id> --exit-status` 确认 **conclusion=success** 才算完成。失败则 `run view --log-failed` 本地修复再 push，直到绿；连续 2 轮修不好则 revert 本轮 commit。**CI 红/in_progress 时禁止结束任务**
8. 用 3–6 句总结：做了什么、门禁数字、**CI run id 与结果**、方向 ok/fix、下一步第一项

## 最近提交（示例）

- `6cf0369` fix(ci): 2^64 literal gcc may compile
- `3491863` fix(ci): native_vm fib22 CI threshold
- `40b563c` fix(ci): gnu99+_GNU_SOURCE for gcc pthread
- `f4078f8` fix(ci): CLI tests utf-8 + gentask pytest stub
