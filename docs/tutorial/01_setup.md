# 第 1 课 · 环境与上手 / Setup

FT 只需要 Python 3，无需其他依赖。在仓库根目录运行 `python -m ft run prog.ft` 即可执行。
也可以 `scoop install ft-lang`（Windows）或 `brew install ft-lang`（macOS）拿到 `ft` 命令。

第一个程序只有一行输出：`O` 是 print，`F main` 是入口。文件扩展名 `.ft`。
`C(a,b)` 连接两个字符串，`Argv()` 读命令行参数，`Z(x)` 求长度——第 3 课细讲内置。

试着传参数：`python -m ft run ft_docs/tutorial/snippets/01_hello.ft FT`，输出会变成 `hi, FT`。
常见命令还有 `python -m ft check prog.ft`（静态检查）、`python -m ft fmt prog.ft`（格式化）。

```ft
F main(){
  O("Hello, FT!")
  name=Z(Argv())>0?Argv()[0]:"world"
  O(C("hi, ",name))
}
```

片段文件：[`ft_docs/tutorial/snippets/01_hello.ft`](../../ft_docs/tutorial/snippets/01_hello.ft)

```bash
python -m ft run ft_docs/tutorial/snippets/01_hello.ft
# Hello, FT!
# hi, world
```
