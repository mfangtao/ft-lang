# 第 3 课 · 标准库 / Stdlib

内置函数用短码为主、英文别名等价：`O`(print) `Z`(len) `P`(push) `G`(get) `S`(set) `C`(concat)。
字符串：`Sp` 切分、`J` 合并、`Trim` `Upr` `Lwr` `Rep` 替换、`Sl` 切片、`Fmt` 格式化。

`Fmt("{} + {} = {}",2,3,5)` 顺序填充 `{}`；`{n}` 是 1 起下标。
列表工具：`Srt` 稳定排序、`SrtK` 按键排序、`Mp` 映射、`Flt` 过滤、`Enum` 枚举、`Rg` 范围。

`Z("héllo")` 数的是 Unicode 字符数（5），不是 UTF-8 字节数。
完整 API 一页表见 [`ft_docs/SPEC.md`](../../ft_docs/SPEC.md) 附录 A。

```ft
F main(){
  s="  hello ft world  "
  O(Trim(s))
  O(Upr("ft"))
  O(Sp("a,b,c",","))
  O(J(["a","b"],"|"))
  O(Fmt("{} + {} = {}",2,3,5))
  O(Srt([3,1,2]))
  O(Mp([1,2,3],(x)=>x*10))
  O(Z("héllo"))
  O(Sl("abcdef",1,3))
}
```

片段文件：[`ft_docs/tutorial/snippets/03_stdlib.ft`](../../ft_docs/tutorial/snippets/03_stdlib.ft)
