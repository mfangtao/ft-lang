# FT 数值与 Map 语义策略（NUMPOLICY）

参考语义 = **VM**（与 C 一致）。JS float 装箱（item 242）**已实现**（`FT_fl` / `test_floatbox.py`）。

## 1. 数值标签

| 形态 | VM | C | JS |
|---|---|---|---|
| `2` 整数字面量 | int → `Y`=`n` | T_INT | unboxed number → `Y`=`n` |
| `2.0` / `Fv(2)` | float → `Y`=`f` | T_FLT | **装箱 float `FT_fl` → `Y`=`f`（242 已实现）** |
| 运算 | int⊕int→int（`/` 地板除）；任一侧 float→真除 | 同左 | 同左（装箱/未装箱决定；`FT_wr` 重装箱） |

**除法**：`7/2=3`，`7/2.0=3.5`，`f(7,2.0)=3.5`（参数路径亦真除）。

**策略（242 落地）**：JS 对非整数字面量与 `Fv()` 返回装箱 float（`FT_fl(v)`）；`+ - * %` 遇装箱则重新装箱（`FT_wr`）；`Y(2.0)=="f"`；`Pow`/`Sqrt` 等按 VM 规则打标。打印/Sv/JsonS 把装箱当 VM float（整值 float 短打印：`2.0`→`2`）。

### JsonP("2.0") residual（已知文本残差）

`JsonP("2.0")` → float（`Y`=`f`），但 **`JsonS`/`Sv`/打印丢掉尾部 `.0`**：

| 表达 | 结果 |
|---|---|
| `Y(JsonP("2.0"))` | `f`（类型保留） |
| `JsonS(JsonP("2.0"))` | `2`（不是 `2.0`） |
| `JsonS(JsonP("{\"a\":2.0}"))` | `{"a":2}` |
| `JsonP("2.0")==2` | `true`（值等价于 int 2） |

JSON 数字 `2.5` 往返无损；**仅整值 float 文本形式不保**（类型标仍是 `f`）。跨语言对齐请对整值 float 做 `int` 归一后再比文本（见 `ft_bench/med5_report.md` 的 `jconv`）。
**native ftvm 与 VM 一致**（`Y`=`f`、打印 `2`、`==2` 均相同；见 `ft_docs/NATIVE_VM.md`）。

## 2. Map 键

- 键相等使用 **ft_eq 类型严格**：`1` ≠ `"1"`，`true` ≠ `1`
- `{1:0}` 与 `{"1":0}` 为两个键（VM/C/JS 三后端一致：`FT_map`→`Map` + `ft_eq`，LIMITS L2 **FIXED**）
- **VM 字面量插入 quirk**：map 字面量落到 Python `dict`，`{1:true, true:9}` 会**合并成一项**
  （`hash(1)==hash(True)`），`1` 与 `1.0` 同样合并——尽管 `ft_eq` 认为它们不同键。
  勿在同一 map 里混用数字键与布尔键（或 int 与 float 键）；先 `Iv`/`Sv`/`Bv` 统一类型。
  运行时查找仍走 `ft_eq`，quirk 仅在字面量插入时出现（PITFALLS #65）。
- Record 仍为 `__rec` 普通对象，不受影响

## 3. 缺键 / 越界（策略 A：两边都抛）

| 情况 | 行为 |
|---|---|
| `d["missing"]` | 抛 `index get: key not found` |
| `xs[99]` | 抛 `index get: out of range` |
| `G(d,k,def)` | 返回默认（缺省为 `null`），不抛 |

三后端一致：miss 抛 `index get: key not found`、越界抛 `index get: out of range`（JS codegen 已路由 `FT_idx`，LIMITS L7 probe-verified）。

## 4. 遍历

| | Map ForEach | `Srt/Flt/Mp` 等 |
|---|---|---|
| VM | 元组 `(k,v)`（打印含圆括号） | 列表 `[k,v]` |
| C | 模拟元组 | 同 VM |
| JS | `[k,v]` | 列表 |

**建议统一为列表 `[k,v]`**（待决议后改 VM/C 两行）。

## 5. 已知缺口（截至本轮）

全部已修（2026-12-25 探针复核）：

- ~~211 JS `FT_map`→`Map` 端到端~~ **FIXED**（LIMITS L2；`{1:0}` ≢ `{"1":0}` VM≡JS）
- ~~212–213 JS float 装箱~~ **242 已实现**（`FT_fl`，见 §1；残差仅 JsonP("2.0") 文本形式）
- ~~214 codegen 索引路由到 `FT_idx`~~ **FIXED**（缺键抛 `index get: key not found`，VM≡JS）
- ~~216 差分全绿验证~~ **FIXED**（`run_diff` **52/52**）

C 后端在 211–214 上已是金标准；242 装箱后 JS float 标签/运算与 VM 对齐。JsonP("2.0") 文本残差见 §1。

## 6. 整数范围与溢出（bigint / int64 策略）

**单一策略（本节为权威；`ft_docs/NATIVE_VM.md` 只保留 native 细节与指向本节）。**

| 后端 | 整数表示 | 溢出行为 | 精确整数范围 |
|---|---|---|---|
| **VM**（Python，参考语义） | 任意精度 `int`（bigint） | **不溢出**，继续增长 | 无界 |
| **native ftvm / C codegen** | `int64_t`（`VT_INT`） | **回绕**（two's complement wrap） | ±2^63−1 |
| **JS** | IEEE-754 double | **不回绕**；超过 2^53 后丢精度（可表示某些大整数，如 2^70） | ±2^53−1 |

### 策略（选定）

1. **VM 保持无界**——参考语义，`O(2**70)` / `O(9223372036854775807+1)` 打印完整 bigint。
2. **native / C 溢出回绕**（与今日行为一致，**不**抛 `FTError`）。`9223372036854775807+1` → `-9223372036854775808`。
3. **JS 文档化 double 限制**：精确到 ±2^53−1；`9007199254740993`（2^53+1）打印为 `9007199254740992`。不模拟 int64 回绕。
4. **可移植上限**：跨 VM/native/JS 一致的整数为 **±(2^53−1)**（JS 最紧）。跨 native/C 一致可到 **±(2^63−1)**。

### 跨后端 mismatch（差分测试须 skip）

超过可移植范围的表达式在各后端**故意不一致**（VM bigint vs native wrap vs JS 丢精度）。
`test_diff_backend` 等 parity 套件**不得**纳入溢出/large-int 用例；
各后端各自 pin（见下），**不做** VM↔native 对齐断言。

| 表达式 | VM | native ftvm | JS |
|---|---|---|---|
| `9223372036854775807 + 1` | `9223372036854775808` | `-9223372036854775808` | `9223372036854775808` |
| `9223372036854775807 * 2` | `18446744073709551614` | `-2` | `18446744073709551616` |
| `x=1; i=0; ~i<70{x=x*2}` | `1180591620717411303424` (2^70) | `0`（多次回绕到 0） | `1180591620717411303424`（2 的幂精确） |
| `9007199254740993` (2^53+1) | `9007199254740993` | `9007199254740993`（在 int64 内） | `9007199254740992` |
| 字面量 `18446744073709551615` (2^64−1) | `18446744073709551615` | `-1`（编译期回绕） | `18446744073709551616` |
| 字面量 `18446744073709551616` (2^64) | `18446744073709551616` | **编译失败**（C2177 常量太大） | `18446744073709551616` |

**native 字面量细节**：运行时 `+`/`*` 回绕；字面量在 **编译期** 写入 `Const`，
`[2^63, 2^64)` 范围内被 C 按无符号常量接受并回绕为 signed int64，**≥ 2^64 直接编译失败**
（不是运行时错误）。可移植代码勿写 ≥ 2^63 的字面量。

### 测试 pin

- `test_native_vm.test_int64_overflow_wrap` — native 回绕（add/mul/sum）+ 范围内精确
- `test_native_vm.test_vm_large_int_print` — VM bigint 打印（无需 C 编译器）
- `test_native_vm.test_native_large_int_wrap_print` — native 大整数计算后回绕打印
- `test_native_vm.test_cross_backend_overflow_differs` — 断言 VM ≠ native（证明 skip 合理）
- `test_floatbox.test_js_double_limits` — JS 2^53 丢精度（不回绕）

详见 `ft_docs/NATIVE_VM.md`「int overflow: WRAP」与 `ft_docs/SPEC.md` §5。
