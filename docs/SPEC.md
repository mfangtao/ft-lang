# Mint 语言规范 v2（历史稿 · 非现行 FT 规范）

> **现行 FT 规范见 → [../ft_docs/SPEC.md](../ft_docs/SPEC.md)**（`.ft`、关键字 `F R V T I…`、与实现同步至当前版本）。
>
> 本文件是早期代号 **Mint**（`.mint`、`f/fn/let` 表面）的规格草稿，**已废弃**，仅作历史参考；请勿据此生成或实现 FT 程序。

面向 AI 生成/阅读的极小语言。文件扩展名：`.mint`。

## 1. 词法

- 编码：UTF-8；标识符：`[A-Za-z_][A-Za-z0-9_]*`
- 数字：`123` `0x1f` `1.5`
- 字符串：`"..."`，转义 `\n \t \" \\`
- 注释：`#` 到行尾（生成时应避免，纯成本）
- 关键字：`f fn p if else while for in case true false null let return`
  - `let` / `return` 为兼容糖：`let x=1` ≡ `x=1`；`return e` ≡ 末表达式 `e`
- 运算符：`+ - * / % == != < > <= >= && || ! = ? : , . ( ) [ ] { } =>`
- 可选 `:{` 写法：`if x:{y}` ≡ `if x{y}`（BPE 中 `:{` 常为单 token，但 `){` 亦为单 token；函数头优先 `){`）

## 2. 程序结构

```text
(p Name{field,field:type,...})     # 0..n 个记录定义
(f name(params)ret{body})          # 0..n 个函数
(f main(...){...})                 # 可选入口，运行 main()
```

参数：

```text
(a,b)          # 无类型
(a:int,b:str)  # 有类型（类型目前不检查，写给模型/验证器看）
```

返回类型 `ret` 可省略（默认 `u`/any）。类型名：`int str bool float list map any` 以及 `u`。

## 3. 语句

```text
x = expr                 # 绑定或赋值（当前作用域）
x[i] = expr              # 索引赋值
if cond{stmts}else{stmts}
while cond{stmts}
for x in expr{stmts}
expr                     # 表达式语句
```

块内语句可并列写在一行：`x=1 y=2`。

## 4. 表达式

- 字面量：`1` `1.5` `"s"` `true` `false` `null` `[1,2]` `{k:v}`
- 调用：`f(a,b)`；字段：`x.y`；索引：`xs[i]`
- 三元：`c?a:b`（右结合）
- `if`/`case` 也可作表达式，值为块末表达式
- Lambda：`fn(a,b){expr}` 或 `(a,b)=>expr`
- 记录构造：`Pt{x:1,y:2}`

### case

```text
case e {
  0 => a,
  1 => b,
  let n => n+10,   # 绑定
  _ => z           # 通配
}
```

## 5. 求值规则

- **函数末表达式即返回值**；无显式 `return` 时块求值到底。
- 整数除法 `/` 对两个 int 向 0 取整；`%` 同 Python。
- `+` 对字符串做拼接；对列表做连接。
- `&&` `||` 短路。
- 未定义名报错；未匹配 `case` 报错。

## 6. 内置函数

| 名 | 含义 |
|---|---|
| `print(x)` | 打印并返回 null |
| `len(x)` | 长度 |
| `push(v,x)` / `get` / `set` / `del` / `has` / `keys` / `vals` | 列表与映射 |
| `str` `int` `float` `bool` | 转换 |
| `range(n)` `slice(xs,a,b)` `rev(xs)` `sum(xs)` `min` `max` `abs` | 列表 |
| `concat(a,b)` `split(s,sep)` `join(xs,sep)` `contains` `find` | 序列/字符串 |
| `type(x)` `ord` `chr` | 其它 |

## 7. 效果标注（预留）

```text
f read(p)str!io{...}
```

`!io` `!net` `!err` `!state` 仅为标注，v2 解释器不强制检查。

## 8. Token 优化约定（生成时遵守）

1. 函数写成 `f name(params){body}`，需要返回类型时再写 `)int{`。
2. 条件分支优先三元 `c?a:b`；语句分支用 `if c{a}else{b}`。
3. 不用 `let`、不用 `return`。
4. 局部变量名用能整词进 BPE 的短词：`t n m d xs out add sum map get`。
5. 避免在 `(` 后紧跟以 `f` 开头的标识（易切成 `f`+`…`），可写 `print fib(20)` 或改名。
6. 不写注释、空行与无用空格。
7. 一行可放多条简单语句：`dx=a.x-b.x dy=a.y-b.y`。
