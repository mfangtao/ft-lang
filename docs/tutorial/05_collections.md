# 第 5 课 · 集合 / Collections

三大集合：列表 `[1,2]`、映射 `{"a":1}`、记录 `R Item{name,qty:n}`（记录定义必须在顶层）。
映射键是表达式，字符串键要加引号：`{"a":1}` 正确，`{a:1}` 会去查变量 `a`。

读取用 `G(d,k,def)`（带默认值）、`d[k]`（越界/缺键报错）、`H(d,k)` 测存在。
写入 `d[k]=v` 或 `S(d,k,v)`；`K(d)` 取键列表，`D(d,k)` 删键。

排序：`Srt(xs)` 升序拷贝；`SrtK(xs,f)` 按键函数稳定排序——按计数降序的惯用法是
`SrtK(keys,(k)=>0-G(d,k))`（先 `Srt` 保证同键字典序，再稳定排一次）。
`P(xs,x)` 追加、`Enum` 给下标、`Zip` 配对、`Uniq` 去重、`Flatten` 展平。

```ft
R Item{name,qty:n}
F main(){
  xs=[5,1,9,3]
  O(Srt(xs))
  O(SrtK(xs,(x)=>0-x))
  P(xs,7)
  O(xs)
  d={}
  V w Sp("a b a c a"," "){ d[w]=G(d,w,0)+1 }
  O(d)
  O(Srt(K(d)))
  it=Item{name:"pen",qty:3}
  O(Fmt("{} x{}",it.name,it.qty))
  O(Enum(["x","y"]))
}
```

片段文件：[`ft_docs/tutorial/snippets/05_collections.ft`](../../ft_docs/tutorial/snippets/05_collections.ft)
输出含 `{a:3,b:1,c:1}`（词频统计雏形）。
