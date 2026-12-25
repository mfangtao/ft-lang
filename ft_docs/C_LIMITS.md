# C 后端覆盖与限制（item 162）＋ map 键 / 缺键语义（item 157 / 161）

## 1. C 后端内置覆盖（162）

对比 `ft/builtins.py` 的 `BUILTINS` 与 `ft/codegen_c.py` 的 dispatch 表：

- VM（Python）内置名：**142** 个（含英文别名与并发 `Go/Wait/Sleep/Chan/Put/Take/Par`）
- C 后端已登记：**142** 个
- 共有：142；C 后端没有额外独占内置
- **仍缺：0**（`find_unsupported_builtins` 对 VM 内置恒为空）

**已补（与 VM/ftvm 对齐）：** `JsonP` `JsonS` `Now` `FmtTime` `Since` `FtVer` `Match`
`Read` `Write` `Exist` `App` `Lines` `Pad` `Wc` `Head`。

文件/文本组语义（与 `ft/builtins.py` 一致，二进制安全）：

| 内置 | 作用 | 语义要点 |
|---|---|---|
| `Read` | 读文本文件 | `"rb"` 整读；失败返回 `null`（不抛） |
| `Write` | 写文本文件 | `"wb"` 覆盖写；成功 `true` / 失败 `false` |
| `Exist` | 文件是否存在 | `stat` 成功为 `true`（文件与目录） |
| `App` | 追加写 | `"ab"` 追加；成功 `true` / 失败 `false` |
| `Conf` | 读 kv 配置 | 失败返回 `null`（不抛）；坏行报错带行号（Guard 可捕）；剥 BOM |
| `Lines` | 按行切分 | 按 `\n` 切；行尾一个 `\r` 剥掉；末尾空段丢弃（含 lone `\r` 尾段） |
| `Pad` | 左补空格 | 宽度按 Unicode 码点（`u8_count`） |
| `Wc` | 词数 | ASCII 空白分词；非空白连续段计 1 |
| `Head` | 首 n 行 | 以 `\n` 连接无尾换行；`n<=0`/空串 → `""` |

限制声明：当前 VM 内置在 C 后端**全部实现**，`ft buildc` / `ft native` 不再因
缺失内置报错（1.3.0 起的编译期闸门保留：若未来 VM 新增内置而 C 未跟上，
仍会**编译期报错**，不再静默发 `env_get`）：

```text
$ python -m ft buildc uses_future_builtin.ft
ft error: C backend does not implement builtin(s): Future (ft buildc refuses to emit silent env_get; see ft_docs/C_LIMITS.md)
```

用户自行绑定同名（参数/赋值/嵌套 `F Read(){…}`）时不会误报。其余 142 个
（`O Z P G S C Rg Sp J K Vls H D Y Iv Fv Sv Bv Sm Mn Mx Ab Rv Cn Fd
Sl Od Ch Srt SrtK Flt Mp Enum Zip Chunk Uniq Flatten Starts Ends Trim Upr Lwr Rep
Env Exit Log Assert Floor Ceil Round Pow Sqrt Clamp Fmt Guard FtVer
Go Wait Sleep Chan Put Take Par`、文件/文本组 `Read Write Exist App Lines Pad Wc Head Conf`
及英文别名）已支持。并发在 `buildc` 走真实
OS 线程（Win32 / pthreads；wasm 下顺序回退），见 `ft_docs/CONCURRENCY.md`。

## 2. map 键类型端到端（157 · **FIXED 2026-12-22**）

`ft_eq` 为**类型严格**结构相等（数字 ≠ 字符串，1 ≠ "1"，1 ≠ true）。

| 表达式 | VM（ft run） | JS（ft build + node） |
|---|---|---|
| `G({1:0}, 1, "MISS")` | `0` | `0` |
| `G({1:0}, "1", "MISS")` | `MISS`（键不同） | `MISS` |
| `G({"1":0}, 1, "MISS")` | `MISS` | `MISS` |
| `G({"1":0}, "1", "MISS")` | `0` | `0` |
| `{1:0}[1]` | `0` | `0` |
| `{1:0}["1"]` | 报错 `index get: key not found` | 报错 `index get: key not found` |

- **VM**：map 字面量保留原始键（Python dict + `ft_eq` 查找），`{1:0}` ≠ `{"1":0}`，已端到端类型严格。
- **JS**：`FT_map` 落成 **`new Map()`**；插入/查找/删除/`H`/`in` 全走 `ft_eq` 的
  `FT_mlookup`（first-key-wins 覆写），与 VM 逐例一致。曾为 plain-object +
  `String(k)` 折叠（item 157 open）→ 已修，`test_semdec_j1` 固化 +
  31 例 VM↔JS 探针 0 分歧（2026-12-22）。
- **C**：键类型行为未做差分实测，以 VM 为准写可移植代码（勿混用数字键与数字串键）。

## 3. 缺键：`G` 默认 vs 索引抛错（161 · **三后端一致**）

| 形式 | 缺键行为 | 出参缺省 |
|---|---|---|
| `G(d, k)` | 返回 `null` | 默认值可省略 |
| `G(d, k, def)` | 返回 `def` | — |
| `d[k]`（VM / JS / C） | **抛** `index get: key not found`（列表越界抛 `index get: out of range`） | — |

推荐写法：可恢复的查表用 `G(d,k,默认)`；`d[k]` 只用于键必然存在的路径。
`Guard(f, 兜底)` 可把索引抛错收敛成兜底值（三后端一致）。

JS 曾对缺键返回 `undefined`（打印 `null`）——Policy A（item 214）后已改为
与 VM 相同的硬错误；`test_semdec_j1` 的 `_err_both` 固化。可移植代码仍按
上面的 required style 写（`G`/`H`），`d[k]` 只用于键保证存在的路径。
