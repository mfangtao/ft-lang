# FT 诊断码表（Diagnostic Codes）

`python -m ft check` 与 `python -m ft check --json` 输出的稳定诊断码。
码值一经发布不复用；新增规则请追加新号段。

## 错误（severity: `error`，退出码 1）

| 码 | 含义 | 示例消息 |
|---|---|---|
| **E001** | 未定义名字 / 未定义函数 | `undefined name 'x'` / `undefined function 'f'` |
| **E002** | 调用参数个数不匹配 | `add expects 2 args, got 1` |
| **E003** | 未知记录 / 字段不存在 | `unknown record 'Pt'` / `record Pt has no field 'z'` |
| **E004** | 语法错误（parse） | `expected ')', got '}'` |
| **E005** | 词法错误（lex） | `unterminated string` / `bad char '@'` |
| **E201** | 二元运算类型不兼容（字面量或环境已知类型） | `cannot apply '+' to int and str literals` |
| **E202** | 跨模块使用私有名（`F _name` / `R _Name` 仅本文件可见） | `private name '_helper' of lib.ft is not visible here` |
| **E203** | 调用不可调用值（已知非函数类型） | `not callable: int` / `not callable: str` |
| **E204** | 索引不可索引值（已知 int/float/bool/null/record/func 类型） | `not indexable: int` |
| **E205** | 索引键类型错误（list/str 用 str/null/float/… 键） | `list index requires int key, got str` |
| **E206** | 对已知非 record 类型做字段访问（运行期必 `field on <t>`） | `not a record: field access on int` |

## 警告（severity: `warn`，退出码 0）

| 码 | 含义 | 示例消息 |
|---|---|---|
| **W101** | 未使用的函数参数 | `unused parameter 'n' in f()` |
| **W102** | 遮蔽内置名 | `function 'O' shadows builtin 'O'` / `call to 'O' resolves to local, not builtin` |
| **W103** | 未知类型名 | `unknown type 'int'` |
| **W104** | 缺少 `main()` | `no main()` |
| **W201** | 字面量类型与标注不匹配 | `g() parameter 'x' is 's' but got a int literal` / `h() declares 's' but returns a int literal` / `record Pt field 'x' is 'n' but got a str literal` |

## 类型检查 v2 说明（E201 / E203 / E204 / E205 / E206 / W201）

- **字面量类型推断**：`int`/`float`/`str`/`bool`/`list`/`map`/`record`/`Result`。
  除内建调用（见下）外，索引、字段访问等结果表达式视为 unknown，永不触发
  E201/E203/E204/E205/E206/W201（避免误报）。`int/int` 整除推断为 `int`（VM/JS
  `a // b` 语义），带 `float` 操作数的 `/` 才是 `float`；`num` 参与的 `/` 结果
  可能是 int 或 float → unknown。
- **内建返回类型**：`BUILTIN_RET` 表（builtins.py）给固定返回的内建标上成功
  路径类型——`Z`/`Floor`/`Now`→int、`Lwr`/`Sv`/`Fmt`/`Pad`→str、`H`/`Cn`/`Exist`/
  `Write`→bool、`Rg`/`Sp`/`K`/`Lines`/`Srt`→list、`Sm`/`Pow`→num、`O`/`Assert`/
  `Sleep`→null 等；参数相关内建（`C`/`P`/`S`/`Sl`/`D`/`Or`/`Ab`/`min`/`max`/
  `clamp`）按实参已知类型推断（如 `Or(1,"a")`→int、`C(xs,"a")`→str、
  `P(xs,v)` 在 xs:list 时→list）。返回类型随后进入 E201/E203/E204/E205/E206/W201
  判定（`Z([1])+"x"`→E201、`Z([1])[0]`→E204）；被局部变量/同名用户函数遮蔽时
  仍为 unknown。
- **函数级环境类型**：`x=expr` 绑定、参数标注（`n`→num、`s`→str、`b`→bool、
  `l`→list、`m`→map、`f`→func、`u`→null、记录名如 `Pt`→record）与 `V x [同型字面量列表]` / `V x "串"`
  循环变量会把已知类型记入当前函数环境；重绑为未知表达式即清除。
  赋值是**函数作用域**（与运行时一致：`T`/`~`/`V` 块内重绑影响函数后续）。
- **记录字段类型**：`R Pt{x:n}` 的字段标注（含记录名字段 `inner:Pt`）与
  无标注但**全程序 RecLit 字面量同型**的字段（记录不可变、无字段赋值，任一
  构造点未知即不推断）给出 `p.x` 的静态类型；记录身份沿「标注参数 `p:Pt` /
  RecLit 绑定 `p=Pt{…}` / 记录返回函数 `F mk() Pt = …`（`mk().x`）」追踪，
  嵌套字段 `b.inner.x` 链式解析。字段类型随后进入 E201/E203/E204/E205/E206/W201
  判定（`p.x+"a"`→E201、`p.x[0]`→E204、`p.xs["a"]`→E205、`p.x.foo`→E206）；已知记录上访问
  不存在字段 → **E003**；RecLit 字段值与字段标注冲突 → **W201**。
  记录名作为参数/返回/字段标注合法（不再 W103）。
- **多赋值解构元素类型**：`a, b = v`（运行时 `t=v; a=t[0]; b=t[1]`）在值为
  同型字面量列表（`a,b=1,2`）或串字面量（`a,b="hi"`）时把元素已知类型记入
  各名字；混合/未知保持 unknown 永不触发。`V x 容器变量` 同样按绑定时记录的
  列表元素类型（`xs=[1,2]; V x xs` → x:num）。
- **跨函数返回类型推断**：顶层用户函数的调用结果不再是 unknown——返回标注
  （`F f() n = …`）优先；无标注时取**尾表达式与全部 `return` 值的公共已知类型**
  （多条路径类型不一致或任一未知即 unknown），未标注调用链用小循环 fixpoint 解析
  （`F b()=5` / `F a()=b()+1` → a 返回 int）。局部变量遮蔽同名函数时仍为 unknown。
- **E201（二元运算不兼容）**：仅当**两侧都是已知类型**（字面量、环境或推断的
  调用返回类型）且明显不兼容时触发。
  例如 `1+"a"` / `"a"+1`（数+串）、`true+1` / `null*2` / `[1]+1` / `m+m`
  （运行期即报 `not a number` 的对）、`1-"a"` / `2*"x"`（算术用于串/表/映射），
  以及 `f()+"x"`（f 返回 num）、`Z([1])+"x"`（内建返回 int）这类场景。
- **E203（不可调用）**：被调用表达式已知为非 `func` 类型时触发——字面量
  `5(1)`、`"x"()`、环境中的 `x=5; x(1)`（运行期 `not callable`），
  以及 `f()()`（f 返回 num/str 等非 func）、`Z([1])()`（内建返回 int）。
- **E204（不可索引）**：被索引对象已知为 int/float/num/bool/null/record/func
  时触发（运行期 `index get: not indexable`）。list/map/str 不触发；
  `f()[0]`（f 返回 num）与 `Z([1])[0]`（内建返回 int）同样触发。
- **E205（索引键类型错误）**：对象已知为 **list/str**、键已知为
  str/null/float/list/map/record/func 时触发——运行期 Python 直接 TypeError
  （`xs["a"]` / `xs[null]` / `xs[1.5]` → `index get: not indexable`，赋值位
  `xs["a"]=v` → `index set: not assignable`）。`bool` 键不触发（`True==1` 在
  运行期合法）；`num` 标注键可能在运行期是 int → 不触发（严格但窄）；
  map 对象任意键类型均不触发。键已知类型来自字面量、环境与内建返回类型
  （`xs[Lwr("A")]` 同样触发）。
- **E206（非 record 字段访问）**：对象已知为 int/float/num/str/bool/null/list/func
  时触发——这些类型运行期字段访问必报 `field on <t>`（`x=5; x.y`、`s="ab"; s.foo`、
  `Z([1]).foo`、`p.x.foo`（字段已知 int）同样触发）。**map 不触发**（缺失字段
  返回 `null`，运行期合法）；record/Result 不触发（`.v`/`.e` 合法，缺字段走
  **E003**）；unknown 永不触发。已知类型来源与 E204 相同（字面量、环境、
  内建/跨函数返回类型、记录字段类型）。
- **运行期语义**：VM 的 `+` 在任一侧为串时做字符串拼接（`1+"a"` → `"1a"`，
  `true+"a"` → `"truea"`）——E201 对数+串是**静态检查层面的严格拒绝**（疑似 bug），
  `ft check` 拒绝而 `ft run` 仍可运行，二者刻意不一致。其余不兼容对
  （`true+1` / `null*2` / `[1]+1` / `m+m` / `1-"a"` / `"a"%2` 等）运行期即报
  `not a number`，E201 只是提前到静态阶段报出。
- **W201（标注 vs 类型）**：调用时实参已知类型（含推断的调用返回类型与内建
  返回类型）与被调函数参数标注类型冲突，或函数返回标注类型与尾表达式已知类型
  冲突，均只给 warn。参数/返回无标注时永不触发。

## JSON 输出格式

```bash
python -m ft check --json file.ft
```

输出为 JSON 数组（无诊断时为 `[]`）：

```json
[
  {"severity": "error", "line": 3, "col": 5, "code": "E001",
   "message": "undefined name 'nope'", "file": "file.ft"}
]
```

字段说明：

| 字段 | 类型 | 说明 |
|---|---|---|
| `severity` | `"error"` \| `"warn"` | 错误使退出码为 1 |
| `line` | int | 1-based 行号（**该诊断所属文件**的原始行号，非展开坐标）；未知时为 0 |
| `col` | int | 1-based 列号；未知时为 0 |
| `code` | string | 本表中的稳定诊断码 |
| `message` | string | 人类可读说明 |
| `file` | string | 可选；诊断所在文件，相对入口目录（多文件项目必有；单文件为入口文件名） |

多文件项目：入口 `I "lib.ft"` 展开后，诊断经 `LineMap` 归因回原始
`(file, line)`——不会把 `lib.ft` 的错误标成入口文件的展开行号。

## 默认人类输出

不加 `--json` 时保持原有格式；**非入口文件**的诊断加文件前缀：

```text
error:3:5: undefined name 'nope'
warn:0:0: no main()
error:lib.ft:10:13: cannot apply '+' to int and str literals
```

全部通过时打印 `ok` 并退出 0。

## 关联 lint 规则

`python -m ft lint --fix` 的自动修复规则码见 `ft/lint.py`：

| 码 | 修复 |
|---|---|
| **L001** | `#` 注释 → `//` 注释（锚点 `name#a1` 保留） |
| **L002** | 语句首 `? cond {` → `T cond {`（三元不改） |
| **L003** | `let name = ...` → `name = ...` |
| **L004** | 去掉文件首/尾的 markdown 围栏（vendor 包装） |
| **L005** | `V x in xs` → `V x xs`；`V x in a..b` → `V x Rg(a,b)`（`0..b`→`Rg(b)`；`in` 不是 for-each 语法） |
| **L006** | `while cond {` / `While cond {` → `~ cond {`（同行须有 `{`） |
| **L007** | `Print(` → `O(` |
| **L008** | `Len(` → `Z(` |
| **L009** | `RETURN` → `return` |
| **L010** | `F f(p)=c?x:{ ... }` → `F f(p) {T c{x}:{ ... }}`（仅 block-else；map-else 不动） |
| **L011** | 伪关键字 `W cond {` / `W(cond) {` → `~ cond {`（并置 `W x {a:1}` 不动） |
| **L012** | 伪关键字 `If`/`if`（含 `else` / `else if`）→ `T` 形态 |
| **L013** | 两参调用 `W(a, b)` → `Write(a, b)`（无 `{` 跟随时） |
| **L014** | 裸 map 键 `{qty:...}` → `{"qty":...}`（同名有 `m["qty"]` 串下标证据且无 `m[qty]` 动态下标时；`Name{...}` 记录字面量不动） |
| **L015** | 表达式位 `T`（`med=T c?a:b`）→ 删 `T`（`T` 是语句关键字；错误类门控：须为该位置的 `unexpected keyword T`） |
| **L016** | 解析器显式拒绝的多余 `)` / `]` / `}` → 删除（错误类门控：`got ')'` / `unexpected token '}'` 且该位置源字符即该括号；串内括号不动） |
| **L017** | `C(a,b,c)` / `concat(a,b,c)` → 左嵌套 `C(C(a,b),c)`（二者均为二元内置，3+ 参必崩；用户重定义 `F C(` / `C=` 时不改） |
| **L018** | `~` 循环的匹配 `}` 紧跟循环变量自增（`}` 后 `i=i+1` 再 `}`——增量逃出循环）→ 删除该 `}`（整文件 parse-oracle 门控：改前不可解析、改后可解析；排在 L016 之前，先删真多余的 `}` 而非 parser 标记的尾部 `}`） |

L010–L012 带语法 parse-guard：原 span 解析失败且重写 span 解析成功才改写，
因此合法的 map-else、并置记录、两参 `If(a, b)` 会被安全跳过。串/注释内永不改写。
L015/L016 以解析错误类本身为门控（报错位置之前的前缀已解析成功，该 token 在此必非法），
因此可跨多错误文件组合生效；L014 需整文件可解析（AST 定位），由 fixpoint 在 L015/L016 之后重试。
