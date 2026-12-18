# 第 4 课 · 控制流 / Control

`~ cond { ... }` 是 while；`V x xs { ... }` 遍历列表/映射键；`T c {..}:{..}` 是 if/else。
`break`/`continue` 只作用于最内层循环。

`return e` 提前返回整个函数（不只是跳出循环）；`Guard(expr, fallback)` 捕获运行时错误
（除零、越界、断言失败等），是 FT 唯一的错误处理机制。

两个 int 的 `/` 是地板除（`1/2`→`0`），要真除用浮点：`1/2.0`。
递归上限 256。`fib(10)` 的写法是单表达式函数 + 三元的典型示范。

```ft
F fib(n)=n<2?n:fib(n-1)+fib(n-2)
F main(){
  V i Rg(1,6){
    T i%2==0{ O(C(i," even")) }:{ O(C(i," odd")) }
  }
  n=0
  ~ n<3{ n=n+1 }
  O(n)
  total=0
  V x [1,2,3,4,5]{
    T x==3{ continue }
    T x==5{ break }
    total=total+x
  }
  O(total)
  O(fib(10))
  O(Guard(1/0,"safe"))
}
```

片段文件：[`ft_docs/tutorial/snippets/04_control.ft`](../../ft_docs/tutorial/snippets/04_control.ft)
输出含 `3 / 7 / 55 / safe`。
