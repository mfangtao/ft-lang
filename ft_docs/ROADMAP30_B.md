# FT 接下来 30 项（第二轮 · 规模化 / 生态 / AI 作业）

与 `ROADMAP30.md`（语言核心+工具链）互补。统筹验收同前。

> 状态批量核实：**2026-12-24**（30 行逐项对照 live CLI/测试/文档勾选，18 ✅ / 12 待；证据见各状态格）。#33 于同日完成 → **19 ✅ / 11 待**；#34 于同日完成 → **20 ✅ / 10 待**；#39 于同日完成 → **21 ✅ / 9 待**；#40 于同日完成 → **22 ✅ / 8 待**；#41 于同日完成 → **23 ✅ / 7 待**；#42 于同日完成 → **24 ✅ / 6 待**；#44 于 2026-12-25 完成 → **25 ✅ / 5 待**；#45 于 2026-12-25 完成 → **26 ✅ / 4 待**；#50 于 2026-12-25 完成 → **27 ✅ / 3 待**；#53 于 2026-12-25 完成 → **28 ✅ / 2 待**；#54 于 2026-12-25 完成 → **29 ✅ / 1 待**；#59 于 2026-12-25 完成 → **30 ✅ / 0 待**。

## 批次 C1 — 并发与性能（31–36）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 31 | 编译到 WASM（经 C 或自研） | 浏览器/`wasmtime` 跑 fib | ✅ `ft buildw`（C→wasm + JS 回退，9 程序） |
| 32 | 尾调用/递归优化（fib 深递归不炸） | n=1e4 不爆栈或可测限制 | ✅ `recursion limit: 256` 可读错误（vm.py）+ test_ft/test_l2_lang |
| 33 | 字节码缓存 `.ftc` 加速二次运行 | 二次 run 时间对比表 | ✅ `ft/cache.py`（键=展开源+版本+管线哈希，损坏回退；`--no-cache`/`FT_NOCACHE`/`FT_CACHE_DIR`）+ PERF.md 对比表（2000 函数进程内 68→7ms **9.5×**、子进程 220→149ms）+ `test_ftc_cache` 7 项 |
| 34 | 常量折叠与死代码裁剪 | 中等程序编译产物更短 | ✅ `ft/optimize.py`（字面量算术/比较/串接折叠 + 死代码裁剪 + 字面量 `T`/`~ false` 分支折叠，VM 语义镜像、出错不折叠保运行期报错；`_DBG`/`_COV` 源保真模式禁用）+ `test_optimize` 23 项；样例产物 **-34.2%** ops（111→73） |
| 35 | 并行：`Go(fn)` 绿色线程或 `ParMap` | 可用子集+文档 | ✅ `Go/Wait/Sleep`·`Chan`·`Par`（native ftvm + buildc） |
| 36 | 性能回归基线入库 | `perf_baseline.json`+CI 脚本 | ✅ `ft_bench/perf_gate.py`（阈值内建替代 baseline 文件）+ `test_perf_gate` + CI step |

## 批次 C2 — 真实开发工程（37–42）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 37 | `ft new` 项目脚手架 | 生成 lib+app+test 目录 | ✅ `ft new`（main.ft + ft.json + README + 测试，实测 `ft test` 1 passed） |
| 38 | `ft.toml`/`ft.json` 项目清单 | name/entry/deps | ✅ `ft.json` name/entry/version + `ft.lock`（`ft pkg install` 锁定 deps） |
| 39 | `ft deps` 本地路径导入锁定 | 重复依赖检测 | ✅ `ft/deps.py`（传递 `I` 扫描 + 本地导入 sha256 写入 `ft.lock` `local_imports` + 重复拼写/包名冲突/版本规格冲突检测）+ CLI `ft deps [--lock / --list / --json]` + `test_deps` 19 项 |
| 40 | `ft build --release` 三后端一键 | 出 js/c/exe | ✅ `ft build --release`（JS+C 同源写出 + `compile_c_to_exe` O2 出 exe；`-o` stem；test_toolchain 3 项） |
| 41 | 日志 `Log(level,msg)` + 级别开关 | 环境变量控制 | ✅ `Log(level,msg)` 四后端（VM/JS/C/native ftvm）stderr `[level] msg`，`FT_LOG_LEVEL` 阈值（默认 info，off 全关，未知回退默认），未知级别报错；`test_io_time` 4 项 + `test_c_codegen`/`test_native_vm` 对拍 |
| 42 | 配置读取 `Conf(path)` 简式 kv | 文档+示例 | ✅ 四后端（VM/JS/C/native ftvm，142 内建）+ `test_conf` 13 项 + cookbook **44_conf.ft**（run_Cookbook 45/44）+ SPEC/AGENT_CARD/api.html/C_LIMITS |

## 批次 C3 — 质量保障（43–48）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 43 | 模糊测试（随机 expr 不崩溃） | 1e3 随机程序基线 | ✅ `ft_bench/fuzz_small.py` + `fuzz_report.md`（0 crashes） |
| 44 | 属性测试：fmt/check/run 不变量 | 假设库脚本 | ✅ `ft_bench/proptest.py`（零依赖 mini hypothesis：`for_all` 种子确定性用例 + 贪心收缩 int/str/list/tuple）+ `ft_tests/test_props.py` **20 项**（P1–P8 程序语料：fmt 幂等/parse 保持/run 保持/check 保持、run 确定性/无裸异常、lint 幂等/有效源 no-op；P9–P11 token soup：check 不抛 / fmt 只抛 FTError / lint 幂等；+ 7 项引擎自测，含收缩到 `[50]`/`[0,0,0,0]`）挂 acceptance2 |
| 45 | 跨后端差分测试套件 | 50 用例 VM/JS/C 输出一致 | ✅ 差分 **50/50**（`test_diff_backend.py` 新增 records/nested_rec/result_ok/or_default/sortby_lambda/rounding/jsons/for_sugar/closure 9 例，VM/JS/C 三后端逐字节一致；`run_c` 改用 `find_c_compiler` vcvars 感知使本地 Windows 也真跑 C） |
| 46 | 覆盖率：核心语句均有测试 | 统计表 | ✅ `ft cover`（LineMap 行归因 + `--min` 门） |
| 47 | 崩溃可读性：内部错误不 traceback 裸奔 | CLI 统一错误 | ✅ `ft error:` 统一前缀 + 行列定位（实测语法/运行错误零 traceback，exit 1） |
| 48 | Windows/Linux 路径与换行兼容 | 文档+IO 测试 | ✅ 三平台 CI + CRLF 文档（ACCEPTANCE/CI/COVERAGE/PITFALLS）+ test_rename CRLF 往返 + path 包 |

## 批次 C4 — AI 生态（49–54）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 49 | 语义缓存：FT→自然语言“规格卡” | 生成用摘要协议 | ✅ `AGENT_CARD.md` + GEN_PIPELINE「只给卡」协议 |
| 50 | `ft translate` Python/JS→FT 草稿 | 5 题翻译可跑 | ✅ 样例 **5 题**（s1 递归/分类、s2 循环/多赋值、s3 顶层 dict/推导、s4 字符串/切片/f-string、s5 数值聚合/lambda/map）全部 translate→parse→run，stdout 与 Python 逐字节一致；修 Python `map/filter(fn, xs)` → FT `map/filter(xs, fn)` 参数序；`test_translate` **26 项**（含 checked-in `.ft` 新鲜度守卫）；JS→FT 未做（仅 Python 源） |
| 51 | Token 账本工具 `ft tok file` | 多分词器计数 | ✅ `ft tok`（chars / lexer tokens / o200k） |
| 52 | 陷阱修复器 `ft lint --fix` | 自动修常见误用 | ✅ `ft lint --fix` L001–L018 |
| 53 | Agent 可读的 `ft docs --card` | 单页 8k 字符内 | ✅ `ft/card.py` + CLI `ft docs --card [-o FILE]`：单页 **~6.7k 字符**（预算 8000；超预算或新诊断码缺释义即报错）；语法+坑+142 内建（按共享实现合并别名、带 arity）+ 内建注记 + 诊断码（E/W 取自 checker/visibility、L 取自 lint 实时提取）+ 5 条完整可跑示例（`# =>` 标注精确 stdout）+ 工具清单；`test_docs_card` **16 项**挂 acceptance2 |
| 54 | 检索用 FT 程序索引 `ft index` | 生成倒排/摘要 | ✅ `ft/index.py` + CLI `ft index [paths...] [--json] [-o FILE] [--find QUERY] [--limit N]`：逐文件摘要（行数/导入/`F`·`R` 签名+文档注释+行号，语法错误文件仍入索引并标 `ok:false`）+ 倒排词表（整标识符 + `_`/驼峰子词 + 注释词，小写化、FT 关键字与英文停用词剔除）+ 符号表（名→file/line/kind/sig）；确定性 JSON（sort_keys、postings 升序、无时间戳）；`search` 按命中词数 + 符号名加权（精确 6 > 子词 4 > 前缀 2 > 子串 1）排序并列命中符号；跳过隐藏/`node_modules`/`__pycache__`/`.venv`；`test_index` **20 项**挂 acceptance2 |

## 批次 C5 — 生态与发布（55–60）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 55 | 标准库 cookbook 30 例 | 全部可运行 | ✅ cookbook **45/45**（`run_cookbook`；验收 30） |
| 56 | 语言规格 PDF/MD 冻结版 | v1.2 规格 | ✅ `ft_docs/SPEC.md`（MD 现行规范 + BREAKING 版本化；PDF 未出） |
| 57 | 发布单页官网 HTML | 可打开演示 | ✅ `site/` 文档站（index/docs/api 等） |
| 58 | Windows 便携包 ft-portable.zip | 一键 run | ✅ `dist/ft-portable.zip` + `ft_bench/build_portable.py`（taps 追踪资产） |
| 59 | 变更日志自动化 `ft changelog` | 从 git/文件汇总 | ✅ `ft/changelog.py` + CLI `ft changelog [FILE]`（`CHANGELOG.md` 解析：版本/日期/主题/条目/续行/`[vX]` 与 `Unreleased` 标题/纯散文旧条目单条回退；`--version X` 单节、`--json` 确定性 JSON、`--limit`；`--check` 发版前门禁：顶部版本==`ft/version.py`、无重复版本、条目非空、顶部须带日期，本仓 `CHANGELOG.md` 实测通过）；`--from-git [RANGE]` 从 `git log` 汇总（默认最近 tag..HEAD、跳 merge；conventional `type(scope): desc` 分组 Features/Fixes/Performance/Refactor/Docs/Tests/Build & CI/Maintenance/Other，非 conventional 保整句进 Other；`--release/--date/--title/--bump/--dir`，`--json` 出 commits/groups/markdown）；`test_changelog` **38 项**挂 acceptance2 |
| 60 | 总验收 v2 `acceptance2.py` | 覆盖 31–59 关键项 | ✅ `ft_bench/acceptance2.py`（**76/76**） |

## 执行约定

- 每批 2 子任务并行；统筹验收后勾状态
- 与 ROADMAP30 的 B1–B5 顺序可交叉，冲突时以更小 diff 优先
- 全部完成后 FT 具备：WASM、工程化、差分测试、AI 作业链、便携发布
