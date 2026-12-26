# FT 接下来 30 项（第六轮 · 生成正确率与遗留缺口）

承 F2/F4 与已知残留（125 map 键、[] 真值、provenance 除法）。

> 状态批量核实：**2026-12-25**（30 行逐项对照 live CLI/测试/文档勾选，**30 ✅ / 0 待**；证据见各状态格。原 G1–G5 五批「空白」为陈旧标注——生成正确率/语义残留/语言甜点/工程质检/协作发布均早已落地；唯一实质缺口 #159 `/` provenance 参数路径于本轮修复）。

## 批次 G1 — 生成正确率（151–156）— **已验收**

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 151 | `return` 早退（函数内） | 测试+三后端 | ✅ `test_return` 全套 + 差分套件三后端对拍 |
| 152 | `T` 块可作表达式返回值 | `F f(){T c{1}:{2}}` 有值 | ✅ 尾表达式 `T` 返回取臂值（AGENT_CARD 陷阱 6 / test_return） |
| 153 | 消除首行 `(` 粘连陷阱 | 文档+lint 或解析 | ✅ `test_semclose` 181（pitfall #14 语句级 `(` 粘连）+ AGENT_CARD「空白起新语句」+ PITFALLS #46 |
| 154 | med3 8 题新首稿率 | med3_report | ✅ `ft_bench/med3_report.md`（8 题 30–70 行、firstpass 冻结 `med3_results_firstpass.json`） |
| 155 | Prompt 卡嵌入坑 #2/#14 | AGENT_CARD | ✅ AGENT_CARD Pitfalls 已嵌入（现 22 条） |
| 156 | `ft gen` 一键 check+fmt+run | CLI | ✅ `cmd_gen`：`fmt -w?` → `check` → `fmt --check` → `run` → `[gen] ok` |

## 批次 G2 — 语义残留（157–162）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 157 | map 键类型端到端（item125） | `{1:0}`≠`{"1":0}` | ✅ diff `mapkey_float`（41 例）+ `test_c_mapkey_strict_and_miss_throw_parity` + run_diff **50/50** |
| 158 | `[]` 真值与 VM 对齐 | 差分 | ✅ `test_semclose` 182 JS `FT_truthy` ≡ VM（`[]`/`{}`/`""` falsy，覆盖 if/while/`!`/短路/`?:`/Bv/Flt）+ 本轮 C 探针对齐 |
| 159 | 浮点 `/` provenance 完备 | 参数/容器路径 | ✅ **本轮修复**：`_binop_result_type("/")` num 参与返 `num`（原返 unknown）→ 参数 `a:n` 与容器 elem 路径喂 E201/E203/E204/E206；`test_checker_v2` 71 项，全仓 506 diags **0 新增** |
| 160 | `Y(2.0)` 类型码 | 文档或修 | ✅ live `Y(2.0)=="f"`；AGENT_CARD / NUMPOLICY §2 已文档（跨后端装箱对齐有 `test_floatbox`） |
| 161 | map 缺键：`G` 默认 vs 索引抛错 | 文档+测试 | ✅ AGENT_CARD「Index/key miss throws」+ `test_floatbox`/diff 键缺抛错专项 |
| 162 | C 后端新内置补齐或声明限制 | 文档 | ✅ C 内建 **142/142** 与 VM 同步（C_LIMITS 文件组表 + `Wc`/`Head` 对拍） |

## 批次 G3 — 语言甜点（163–168）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 163 | `for i in 0..n` | 测试 | ✅ diff `for_sugar` + `test_sugar_131` + `test_backends_more`；live `for i in 0..3`→0,1,2 |
| 164 | `Or(a,b)` | 测试 | ✅ diff `or_default` + `test_sugar_131` Or 六测；live `Or(0,7)=0`、`Or(null,7)=7` |
| 165 | `Swap`/多重赋值增强 | 可选 | ✅ 多赋值 `a,b=b,a` live 交换可用 + `test_fmt` 交换 RHS 幂等（无需独立 Swap 内建） |
| 166 | 字符串插值 `s"{x}"` 或保持 Fmt | 文档 | ✅ 决定保持 **`Fmt`**（AGENT_CARD/SPEC 内建表 + `{}`/`{n}`/`{{` 占位文档 + `test_docs_card` 示例守卫），不引入新语法 |
| 167 | 递归深度可读错误 | 测试 | ✅ `recursion limit: 256` 可读错误（`test_ft` 两处 + live 验证） |
| 168 | int64 溢出说明 | SPEC | ✅ SPEC「整数范围」（VM 任意精度 / C int64 / JS 2^53）+ `test_native_vm::test_cross_backend_overflow_differs` |

## 批次 G4 — 工程与质检（169–174）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 169 | `ft translate` 3 题 | 可跑 | ✅ 现行 **5 题**（`test_translate` 26 项，5/5 逐字节同 Python stdout + 新鲜度守卫） |
| 170 | 语句级覆盖清单 | 表 | ✅ `ft_docs/COVERAGE.md` 语句级清单（25 行全 covered） |
| 171 | 标准库 API 一页 | 附录 | ✅ SPEC 附录 A 一页表（142 内建） |
| 172 | 裸 traceback 清零 | CLI 抽查 | ✅ `ft error:` 零 traceback（ROADMAP30_E #144 核过 + `test_cli` 错误路径） |
| 173 | 路径/换行测试 | 测试 | ✅ `test_crlf_paths` 8 项 + CI 三平台（Win/Linux/macOS） |
| 174 | fmt 顶层脚本保持源形 | 幂等 | ✅ `test_fmt` 顶层脚本 3 项（裸脚本/多返回/记录字段，ROADMAP30_C #65） |

## 批次 G5 — 协作与发布（175–180）

| # | 事项 | 验收 | 状态 |
|---|---|---|---|
| 175 | Invariants 全绿挂钩 CI 脚本 | 一键 | ✅ acceptance2 `run_invariants`（`ft_bench/run_invariants.py`）+ 三平台 CI 跑 acceptance2，一键 `python ft_bench/acceptance2.py` |
| 176 | `ft doctor` 环境自检 | 打印编译器/版本 | ✅ CLI `ft doctor`（`cmd_doctor`：版本/编译器/WASM 工具链自检） |
| 177 | 示例集精选 20 个黄金样例 | 可跑 | ✅ cookbook **45/45** 可跑（`run_cookbook`）+ ft_examples/cli 18 个，共 63 示例 > 20 |
| 178 | CHANGELOG 1.2.1 补丁 | 杂项 | ✅ CHANGELOG `## 1.2.1 — 2026-12-17` 在档（其后 1.3.x → 1.4.7） |
| 179 | 便携包重建 | zip | ✅ `ft pack` → `.ftpack`（zip 布局 ft.json+*.ft）+ `ft run app.ftpack`（ROADMAP30_B #58 portable zip） |
| 180 | ACCEPTANCE_V3 | 全表 | ✅ `ft_docs/ACCEPTANCE.md` 现行总统筹全表（v1 时代硬门槛记录，头部指向 ACCEPTANCE_ECOSYSTEM E1–E10 + acceptance2） |

## 统筹

1. G1 先（生成正确率）  
2. G2 语义残留  
3. G3–G5  

子任务 → 统筹实测 → 勾表。
