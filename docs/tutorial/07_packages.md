# 第 7 课 · 模块与包 / Packages

`I "lib.ft"` 导入同目录模块（文本展开），库里的函数可直接调用。
主文件里定义 `F main` 即是入口；库文件本身也能 `ft run`（可带演示 main）。

包管理用 `ft pkg`：`pkg init` 生成 `ft.pkg` 清单 + 入口 + 测试骨架，
`pkg publish --registry dir` 发布到本地注册表，`pkg install name` 装进 `ft_packages/`，
`pkg list` 查看。版本支持 `* / 1.2.3 / ^1.2.3 / ~1.2.3`，路径依赖 `"../math"`，`ft.lock` 锁 sha256。

示例包见 [`ft_packages_examples/`](../../ft_packages_examples/)（math/text/jsonx/stat/timefmt/path/rand/listx）。
规范全文：[`ft_docs/PKG.md`](../../ft_docs/PKG.md)。

```ft
I "07_textlib.ft"
F main(){
  O(shout("hello"))
  O(countChars("hello"))
}
```

库文件 [`07_textlib.ft`](../../ft_docs/tutorial/snippets/07_textlib.ft)：

```ft
F shout(s)=C(Upr(s),"!")
F countChars(s)=Z(s)
F main(){ O(countChars("lib")) }
```

运行 `python -m ft run ft_docs/tutorial/snippets/07_import.ft` → `HELLO!` / `5`。
