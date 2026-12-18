# 第 2 课 · 语法速览 / Syntax

`F name(args)=expr` 定义单表达式函数；`F name(args){...}` 是语句块，**末表达式即返回值**。
类型注解可选（`a:n` 数字、`s` 字符串），一般不用写。

条件语句是 `T cond{...}:{...}`（if/else）；三元表达式是 `c?a:b`，两者别混用。
`R Pt{x,y}` 定义记录（struct），构造 `Pt{x:3,y:4}`，字段用 `p.x` 访问。

`(x)=>x*2` 是 lambda；`?:` 三元右结合；没有分号，语句直接并列。
字面量：数字 `1` `1.5`、串 `"s"`、`true/false/null`、列表 `[1,2]`、映射 `{"a":1}`。

```ft
F add(a,b)=a+b
F grade(score){
  T score>=90{ "A" }:{ T score>=60{ "B" }:{ "C" } }
}
R Pt{x,y}
F main(){
  O(add(2,3))
  O(grade(95))
  p=Pt{x:3,y:4}
  O(p.x+p.y)
  O([1,2,3])
  O({"a":1})
  f=(x)=>x*2
  O(f(21))
}
```

片段文件：[`ft_docs/tutorial/snippets/02_syntax.ft`](../../ft_docs/tutorial/snippets/02_syntax.ft)
输出：`5 / A / 7 / [1,2,3] / {a:1} / 42`。
