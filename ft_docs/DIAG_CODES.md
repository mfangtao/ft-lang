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
| **E201** | 二元运算字面量类型不兼容 | `cannot apply '+' to int and str literals` |
| **E202** | 跨模块使用私有名（`F _name` / `R _Name` 仅本文件可见） | `private name '_helper' of lib.ft is not visible here` |

## 警告（severity: `warn`，退出码 0）

| 码 | 含义 | 示例消息 |
|---|---|---|
| **W101** | 未使用的函数参数 | `unused parameter 'n' in f()` |
| **W102** | 遮蔽内置名 | `function 'O' shadows builtin 'O'` / `call to 'O' resolves to local, not builtin` |
| **W103** | 未知类型名 | `unknown type 'int'` |
| **W104** | 缺少 `main()` | `no main()` |
| **W201** | 字面量类型与标注不匹配 | `g() parameter 'x' is 's' but got a int literal` / `h() declares 's' but returns a int literal` |

## 类型检查 v2 说明（E201 / W201）

- **字面量类型推断**：`int`/`float`/`str`/`bool`/`list`/`map`/`record`/`Result`。
  变量、调用、索引等表达式视为 unknown，永不触发 E201/W201（避免误报）。
- **E201（二元运算不兼容）**：仅当**两侧都是已知字面量类型**且明显不兼容时触发。
  例如 `1+"a"` / `"a"+1`（数+串）以及 `1-"a"` / `2*"x"`（算术用于串/表/映射）。
- **运行期仍强制转换**：VM 的 `+` 在任一侧为串时做字符串拼接（`1+"a"` → `"1a"`），
  `- * / %` 会尝试数值转换。E201 是**静态检查层面的严格拒绝**，用于捕捉疑似 bug；
  运行期并不报错。二者刻意不一致：`ft check` 拒绝，`ft run` 仍可运行。
- **W201（标注 vs 字面量）**：调用时实参字面量与被调函数参数标注类型冲突，
  或函数返回标注类型与尾表达式字面量冲突，均只给 warn。参数/返回无标注时永不触发。

## JSON 输出格式

```bash
python -m ft check --json file.ft
```

输出为 JSON 数组（无诊断时为 `[]`）：

```json
[
  {"severity": "error", "line": 3, "col": 5, "code": "E001",
   "message": "undefined name 'nope'"}
]
```

字段说明：

| 字段 | 类型 | 说明 |
|---|---|---|
| `severity` | `"error"` \| `"warn"` | 错误使退出码为 1 |
| `line` | int | 1-based 行号；未知时为 0 |
| `col` | int | 1-based 列号；未知时为 0 |
| `code` | string | 本表中的稳定诊断码 |
| `message` | string | 人类可读说明 |

## 默认人类输出

不加 `--json` 时保持原有格式：

```text
error:3:5: undefined name 'nope'
warn:0:0: no main()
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
