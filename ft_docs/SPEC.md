# FT 语言规范 v1

面向 AI 的极简可执行语言。扩展名：`.ft`。

## 1. 词法

- 标识符：`[A-Za-z_][A-Za-z0-9_]*`
- 数字：`123` `0x1f` `1.5` `1e-3` `2.5E2`（`e`/`E` 后可跟 `+`/`-` 与至少一位数字；科学计数法一律为 float）
- 字符串：`"..."`，转义 `\n \t \" \\ \0`
- 注释：`//` 或 `#` 到行尾（生成时应避免）
- 关键字：`F R V T I break continue return true false null`
- 运算符：`+ - * / % == != < > <= >= && || ! = ? : , . ( ) [ ] { } => ->`

## 2. 程序

```text
I "lib.ft"               # 可选：导入模块
R Name{f1,f2:type}       # 可选记录定义
F name(params) body      # 函数；可有多个
F name#a1(params) body   # #a1 为稳定锚点（词法忽略）
F main(...){...}         # 入口
```

参数：`(a,b)` 或 `(a:n,b:s)`。类型可选：`n` 数 `s` 字符串 `b` 布尔 `l` 列表 `m` 映射 `u` 空。

函数体：

```text
F add(a,b)=a+b           # = 表达式（推荐）
F sum(xs){t=0 V x xs{t=t+x} t}   # {语句}；末表达式为返回值
```

## 3. 语句

| 形式 | 含义 |
|---|---|
| `x=expr` | 绑定/赋值 |
| `a,b=expr` / `a,b=v1,v2` | 解构绑定：`expr` 取列表 `a=e[0] b=e[1]`；逗号右侧按列表求值 |
| `x[i]=expr` | 索引赋值 |
| `x[i][j]=expr` | 嵌套下标赋值（后缀链，任意深度） |
| `x+=e` `x-=e` `x*=e` `x/=e` | 复合赋值；目标可为名字或 `x[i]`（脱糖为 `x=x+e`，下标重复求值） |
| `~cond{body}` | while |
| `V x xs{body}` | for-each |
| `T cond{then}:{else}` | if / else（else 可为 `{...}` 或表达式） |
| `break` | 跳出最内层循环（`~`/`V`）；循环外报错 |
| `continue` | 进入最内层循环的下一迭代；循环外报错 |
| `return` / `return e` | 从当前函数立即返回；裸 `return` 返回 `null`。值须与 `return` 同行 |
| `expr` | 表达式语句 |

一行可并列多条语句：`dx=a.x-b.x dy=a.y-b.y`。

顶层脚本：文件可直接写语句（隐式 `F main` 主体），也可写显式 `F main`；
两者混用报解析错误。

## 4. 表达式

- 字面量：`1` `1.5` `1e-3` `"s"` `true` `false` `null` `[1,2]` `{k:v}`
- 调用：`f(a,b)`；字段：`x.y`；索引：`x[i]`
- 三元：`c?a:b`（右结合）
- 成员：`x in xs` → 布尔（list/字符串子串/map 键；比较级优先级）
- Lambda：`(a,b)=>expr`
- 记录构造：`Pt{x:1,y:2}` 或 `Pt{x,y}`（简写同名字段）

## 5. 语义

- 函数末表达式即返回值；`return e` / 裸 `return`（→ `null`）可提前退出，
  在 `~`/`V`/`T` 内也直接结束整个函数（不是只跳出循环）
- `T cond{...}:{...}` 作为**函数末条语句**时，返回所选分支的末表达式值
  （`F f(){T c{1}:{2}}` → 1 或 2；条件为假且无 else → `null`）。
  非末位的 `T` 语句仍丢弃分支值
- 多值返回用列表 `[a,b]`（配合 `a,b=f()` 解构）
  或记录 `R`（`p=f()` 后取 `p.x` 字段）
- 两个 int 的 `/` 为**地板除**（Python `//`，含负数：`(0-7)/2 == -4`）；`%` 同 Python（符号随除数）；`7/2.0` 为真除
- **整数范围**：VM（Python）int 为任意精度；**C 后端为 int64**（溢出按 C 回绕/截断）。可移植代码勿依赖
  超过 `2^63-1`（`9223372036854775807`）的值。JS 为 IEEE-754 double，精确整数到 `2^53`
- `+` 字符串拼接 / 列表连接
- `C`/`concat` 只连接字符串或列表（恰 2 参；任一侧为字符串则把另一侧
  字符串化，如 `C(1,"x")`→`"1x"`）；数字不可 `C(1,2)`（运行错误），
  数字相加用 `+`，拼数字文本用 `C(Sv(a),Sv(b))`；更多项请嵌套 `C(C(a,b),c)`
- `==`/`!=` 类型严格：数字与布尔永不相等（`1==true` 为 false）；
  `true==true` 为 true；`if 1` 仍为真值
- 未定义名、未匹配分支、越界 → 运行错误（`Guard(expr,fallback)` 可捕获）

## 6. 内置（主名为抽象短码）

| 短码 | 别名 | 含义 |
|---|---|---|
| `O` | `print` | 输出 |
| `Z` | `len` | 长度 |
| `P` | `push` | 列表追加 |
| `G` | `get` | 取值 |
| `S` | `set` | 设值 |
| `C` | `concat` | 连接 |
| `Rg` | `range` | 范围：`Rg(n)`=`[0..n)`，`Rg(a,b)`=`[a..b)`（Python `range`，无 step） |
| `Sp` | `split` | 切分 |
| `J` | `join` | 合并 |
| `K` `Vls` | `keys` | 键/值列表 |
| `H` `D` | `has` | 含键/删键 |
| `Y` | `type` | 类型码 |
| `Iv` `Fv` `Sv` `Bv` | `int` `float` `str` `bool` | 转换（Iv/Fv 容忍空白、`0x`、小数串） |
| `Sm` `Mn` `Mx` `Ab` | `sum` `min` `max` `abs` | 数值 |
| `Rv` | `rev` `Rev` | 反转拷贝 |
| `Cn` `Fd` `Sl` | | 包含/查找/切片 |
| `Od` `Ch` | | 码点/字符 |
| `Srt` | `sort` | 稳定排序拷贝（升序；str 按字符） |
| `SrtK` | `sortBy` | 按键函数稳定排序拷贝 |
| `Flt` | `filter` | 过滤 `[x for x if f(x)]` |
| `Mp` | `map` | 映射 `[f(x) for x]` |
| `Enum` | `enumerate` | `[[i,x],…]` |
| `Zip` | `zip` | 按最短长度配对 `[[a,b],…]` |
| `Chunk` | `chunk` | 按 n 切块（str→str 块，list→list 块） |
| `Uniq` | `uniq` | 稳定去重（保留首次） |
| `Flatten` | `flatten` | 深度展平 |
| `Starts` `Ends` | `starts` `ends` | 前缀/后缀 |
| `Trim` | `trim` | 去首尾空白（空格 \t\n\r\f\v） |
| `Upr` `Lwr` | `upper` `lower` | 大小写 |
| `Rep` | `replace` | 全量替换（空模式→原串） |
| `Env` | `env` | 读环境变量，缺失→null |
| `Argv` | `argv` | CLI 参数列表 |
| `Exit` | `exit` | 以退出码终止 |
| `Log` | | `Log(level,msg)` 日志到 stderr：`[level] msg`；级别 `debug/info/warn/error`，阈值 `FT_LOG_LEVEL`（默认 `info`，`off` 全关，未知阈值回退默认）；未知级别报错 |
| `Assert` | `assert` | 断言，失败报错 `assert failed: msg` |
| `Floor` `Ceil` `Round` | `floor` `ceil` `round` | 取整（Round 半数远离零） |
| `Pow` `Sqrt` | `pow` `sqrt` | 幂/根（负底非整指数、负数开方→错误） |
| `Clamp` | `clamp` | `Clamp(x,lo,hi)`，lo>hi→错误 |
| `Fmt` | | `Fmt(tpl,...args)` 格式化：`{}` 顺序取参，`{n}` 1 起下标，`{{`/`}}` 转义花括号 |
| `Guard` | | `Guard(expr,fallback)`：expr 运行错误时返回 fallback（可捕获 除零/Assert/未定义名/越界；`Exit` 不捕获） |
| `Read` `Write` `App` `Exist` | | 文件：读→串或 null（缺失/不可读）；写/追加→bool；存在→bool |
| `Conf` | | `Conf(path)` 简式 kv 配置读取 → map（键/值均为串）；缺失文件→null；`#` 整行注释、空行跳过、首 `=` 分割（值可含 `=`）、两侧空白去除、重复键后者覆盖；坏行/空键报错带 1-based 行号（`Guard` 可捕）；剥 UTF-8 BOM |
| `JsonP` `JsonS` | | JSON 子集解析（数组/对象/串/数/布尔/null）/ 序列化（键名排序，非法 JSON 报错） |
| `Now` `FmtTime` `Since` | | Unix 秒(int) / ISO UTC 串 `YYYY-MM-DDTHH:MM:SSZ` / 距 t 的秒数 |
| `FtVer` | | 运行时 FT 版本串（如 `1.4.7`，与 `ft/version.py` 同源） |
| `Match` | | `Match(s,pat)` glob 全串匹配：`*` 任意串、`?` 单字符 |
| `Lines` `Pad` | | 按 `\n` 切列表（结尾 `\n` 不产生空行；空串→`[]`；行尾一个 `\r` 剥掉）/ 左补空格到宽 n |
| `Wc` | | `Wc(s)` 词数：按 ASCII 空白（空格/`\t`/`\n`/`\v`/`\f`/`\r`）分词，非空白连续段计 1；空串→0 |
| `Head` | | `Head(s,n)` 首 n 行以 `\n` 连接（无尾换行）；`n<=0` 或空串→`""`；等价 `J(Sl(Lines(s),0,n),"\n")` |
| `Ok` `Err` | | Result 构造（记录）：`Ok(x)`→`Ok{v:x}`，`Err(e)`→`Err{e:e}` |
| `Unwrap` `IsErr` | | `Unwrap(r)` 取 `Ok` 的 `v`；`Err` 时报错 `Unwrap: Err <e>`（`Guard` 可捕获）。`IsErr(r)`→bool |

Result（错误类型化）约定：`Ok`/`Err` 是普通记录（`Y(r)` 得 `"Ok"`/`"Err"`，字段 `.v`/`.e`），
`==` 按记录结构比较。推荐模式 `T IsErr(r){O(r.e)}:{O(Unwrap(r))}`，
或 `Guard(Unwrap(r),fallback)` 兜底。三后端（VM/JS/C）语义一致。

排序语义：`Srt`/`SrtK` 返回新列表，稳定排序（相等键保持原相对次序），
可比较类型为数字/数字、字符串/字符串，混排报运行错误。

## 7. 实现管道

```text
source → lex → parse (AST) → compile (bytecode) → stack VM
```

字节码操作：`LOAD_*` `STORE_*` `BINOP` `CALL` `JUMP*` `ITER_*` `MAKE_*` `RETURN` 等。

## 8. 生成时的 Token 约定

1. 单表达式函数：`F name(args)=expr`
2. 分支优先 `?:`
3. 遍历 `V x xs{...}`，循环 `~c{...}`，条件语句 `T c{...}`
4. 内置用短码 `O G P C Sp Rg`
5. 无注释、无空行、无多余空格

## 附录 A — stdlib API 一览（一页）

签名约定：`name(args) -> type`；`x` 任意值，`n` 数字，`s` 字符串，`xs` 列表/串/映射，`d` 映射，`f` 函数。英文别名与短码等价。

| API | 签名 | 返回 |
|---|---|---|
| `O` / `print` | `O(x=?)` | `null`（打印一行） |
| `Z` / `len` | `Z(x)` | `n` |
| `P` / `push` | `P(xs, x)` | `xs` |
| `G` / `get` | `G(d, k, def=?)` | 值或 `def`/`null` |
| `S` / `set` | `S(d, k, v)` | `d` |
| `C` / `concat` | `C(a, b)` | `s` 或 `xs` |
| `Rg` / `range` | `Rg(n)` 或 `Rg(a,b)` | `[0..n)` / `[a..b)`（Python `range`，无 step） |
| `Sp` / `split` | `Sp(s, sep=?)` | `xs` |
| `J` / `join` | `J(xs, sep=?)` | `s` |
| `K` / `keys` | `K(d)` | `xs` |
| `Vls` | `Vls(d)` | `xs` |
| `H` / `has` | `H(d, k)` | `b` |
| `D` | `D(d, k)` | `d`（删键） |
| `Y` / `type` | `Y(x)` | 类型码 `s` |
| `Iv` `Fv` `Sv` `Bv` | 转换 | `n`/`n`/`s`/`b` |
| `Sm` `Mn` `Mx` `Ab` | 数值聚合/绝对值 | `n` |
| `Rv` / `rev` | `Rv(xs)` | 拷贝 |
| `Cn` `Fd` `Sl` | 包含/查找/切片 | `b` / `n` / `xs` |
| `Od` `Ch` | 码点 / 字符 | `n` / `s` |
| `Srt` / `sort` | `Srt(xs)` | 新列表 |
| `SrtK` / `sortBy` | `SrtK(xs, f)` | 新列表 |
| `Flt` `Mp` | 过滤 / 映射 | 新列表 |
| `Enum` `Zip` | 枚举 / 配对 | `[[i,x],…]` / `[[a,b],…]` |
| `Chunk` `Uniq` `Flatten` | 切块 / 去重 / 展平 | 新列表 |
| `Starts` `Ends` | 前后缀 | `b` |
| `Trim` `Upr` `Lwr` `Rep` | 文本 | `s` |
| `Env` `Argv` `Exit` | 环境 / 参数 / 退出 | `s?` / `xs` / `!` |
| `Log` | `Log(level, msg)` | `!`（stderr） |
| `Assert` | `Assert(x, msg=?)` | `null` 或错误 |
| `Floor` `Ceil` `Round` | 取整 | `n` |
| `Pow` `Sqrt` `Clamp` | 幂 / 根 / 夹取 | `n` |
| `Fmt` | `Fmt(tpl, ...args)` | `s` |
| `Guard` | `Guard(expr, fallback)` | 值或 `fallback` |
| `Read` `Write` `App` `Exist` | 文件 | `s?` / `b` / `b` / `b` |
| `Conf` | `Conf(path)` 简式 kv 配置 | `m?`（键/值均串；缺失→null） |
| `JsonP` `JsonS` | JSON 子集 | 值 / `s` |
| `Now` `FmtTime` `Since` | 时间 | `n` / `s` / `n` |
| `FtVer` | 运行时版本串 | `s` |
| `Match` | `Match(s, pat)` glob | `b` |
| `Lines` `Pad` | 按行切 / 左补空 | `xs` / `s` |
| `Wc` | 词数 | `n` |
| `Head` | 首 n 行连接 | `s` |
| `Ok` `Err` | `Ok(x)` / `Err(e)` | `Ok{v:x}` / `Err{e:e}` 记录 |
| `Unwrap` `IsErr` | `Unwrap(r)` / `IsErr(r)` | 值或错误 / `b` |

C 后端覆盖：全部 142 个内建（含文件/JSON/时间/文本组），`ft buildc` 与 VM 对齐；未来 VM 新增内建而 C 未跟上时 `ft buildc` **编译期报错**（见 `ft_docs/C_LIMITS.md`）。
