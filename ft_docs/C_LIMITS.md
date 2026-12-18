# C 后端覆盖与限制（item 162）＋ map 键 / 缺键语义（item 157 / 161）

## 1. C 后端内置覆盖（162）

对比 `ft/builtins.py` 的 `BUILTINS` 与 `ft/codegen_c.py` 的 dispatch 表：

- VM（Python）内置名：**137** 个（含英文别名与并发 `Go/Wait/Sleep/Chan/Put/Take/Par`）
- C 后端已登记：**125** 个
- 共有：125；C 后端没有额外独占内置

**VM 有、C 后端缺（12 个，std v3 文件/JSON/时间/文本组）：**

| 内置 | 作用 |
|---|---|
| `Read` | 读文本文件 |
| `Write` | 写文本文件 |
| `Exist` | 文件是否存在 |
| `App` | 追加写 |
| `JsonP` | JSON 解析 |
| `JsonS` | JSON 序列化（键名排序） |
| `Now` | Unix 秒时间戳 |
| `FmtTime` | 时间戳格式化（ISO） |
| `Since` | 从 t 至今秒数 |
| `Match` | 通配符 `*`/`?` 匹配 |
| `Lines` | 按行切分 |
| `Pad` | 左补空格 |

限制声明：C 后端暂不支持以上 12 个内置。**`ft buildc` / `ft native` 编译期报错**（1.3.0 起，
不再静默发 `env_get`）：

```text
$ python -m ft buildc uses_now.ft
ft error: C backend does not implement builtin(s): Now (ft buildc refuses to emit silent env_get; see ft_docs/C_LIMITS.md)
```

用户自行绑定同名（参数/赋值/嵌套 `F Now(){…}`）时不会误报。写可移植代码时避免在
C/native 路径使用这 12 个内置，或把它们隔离在 VM/JS 后端。
其余 125 个（`O Z P G S C Rg Sp J K Vls H D Y Iv Fv Sv Bv Sm Mn Mx Ab Rv Cn Fd
Sl Od Ch Srt SrtK Flt Mp Enum Zip Chunk Uniq Flatten Starts Ends Trim Upr Lwr Rep
Env Exit Assert Floor Ceil Round Pow Sqrt Clamp Fmt Guard
Go Wait Sleep Chan Put Take Par` 及英文别名）已支持。并发在 `buildc` 走真实
OS 线程（Win32 / pthreads；wasm 下顺序回退），见 `ft_docs/CONCURRENCY.md`。

## 2. map 键类型端到端（157）

`ft_eq` 为**类型严格**结构相等（数字 ≠ 字符串，1 ≠ "1"，1 ≠ true）。

| 表达式 | VM（ft run） | JS（ft build + node） |
|---|---|---|
| `G({1:0}, 1, "MISS")` | `0` | `0` |
| `G({1:0}, "1", "MISS")` | `MISS`（键不同） | `0` ⚠ 串化折叠 |
| `G({"1":0}, 1, "MISS")` | `MISS` | `0` ⚠ |
| `G({"1":0}, "1", "MISS")` | `0` | `0` |
| `{1:0}[1]` | `0` | `0` |
| `{1:0}["1"]` | 报错 `index get: key not found` | `0` ⚠ |

- **VM**：map 字面量保留原始键（Python dict + `ft_eq` 查找），`{1:0}` ≠ `{"1":0}`，已端到端类型严格。
- **JS**：运行时查找（`FT_get`/`FT_idx`）已走 `FT_mlookup`（类型严格），但**map 字面量**
  经 `FT_map` 落成普通 JS 对象，键被 `String(k)` 折叠，所以 `{1:0}` 与 `{"1":0}` 等价。
  修复需把 map 字面量落成 `new Map`（连带 `FT_eq`/`FT_seq`/`FT_in`/`JsonS` 的 Map 分支），
  面偏大 → **157 保持 open**，JS/C 全端到端键类型留待后续。
- **C**：键类型行为未做差分实测，以 VM 为准写可移植代码（勿混用数字键与数字串键）。

## 3. 缺键：`G` 默认 vs 索引抛错（161）

| 形式 | 缺键行为 | 出参缺省 |
|---|---|---|
| `G(d, k)` | 返回 `null` | 默认值可省略 |
| `G(d, k, def)` | 返回 `def` | — |
| `d[k]`（VM） | **抛** `index get: key not found`（列表越界抛 `index get: out of range`） | — |
| `d[k]`（JS） | 求值为 `undefined`（打印为 `null`），**不抛** ⚠ | — |

推荐写法：可恢复的查表用 `G(d,k,默认)`；`d[k]` 只用于键必然存在的路径。
`Guard(f, 兜底)` 可把 VM 索引抛错收敛成兜底值（三后端一致）。

⚠ = 与 VM 有差异的已知缺口；可移植代码按 VM 语义编写。
