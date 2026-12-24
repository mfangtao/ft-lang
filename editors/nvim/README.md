# FT for Neovim / Vim

`.ft` 文件的语法高亮与语言配置，标准 Vim 运行时布局
（`ftdetect/` + `syntax/` + `ftplugin/`），Neovim 与 Vim 通用。

## 内容

| 文件 | 作用 |
|---|---|
| `ftdetect/ft.vim` | `*.ft` → `filetype ft` |
| `syntax/ft.vim` | 关键字 `F R V T I break continue return true false null`、注释 `//` 与 `#`、字符串转义、数字（hex/科学计数）、`F name`/`R Name` 定义、140 个内建函数、运算符、`name#anchor` 锚点保留为代码 |
| `ftplugin/ft.vim` | 行注释 `//`（`gc` 注释用）、`commentstring`、`suffixesadd` |

## 安装

**lazy.nvim**

```lua
{
  dir = "path/to/ft-lang/editors/nvim",
  ft = "ft",
  config = function() end,
}
```

**原生包 / runtimepath**

```vim
" Neovim
set runtimepath+=/path/to/ft-lang/editors/nvim
" Vim
set runtimepath+=/path/to/ft-lang/editors/nvim
```

装好后打开任意 `.ft` 即有高亮；`gcc`/`gc` 注释走 `commentstring`。

## 验证

```bash
python -m pytest ft_tests/test_nvim_ext.py -q     # 结构契约
python -m pytest ft_tests/test_syntax_hl.py -q    # headless 真高亮
```

契约测试锁定：文件存在、关键字/注释/锚点模式不漂移、
内建集合与 `ft.builtins.BUILTINS` 逐名一致、ftplugin 注释设置。
`test_syntax_hl` 用无头 `vim -es` 对共享样例逐位查 `synID`，
断言注释/锚点/定义名/关键字/内建/数字/字符串分组**真实生效**
（无 vim 或 vim 缺 `+syntax` 时跳过）。

> 注：`ftdetect` 用强制 `set filetype=ft` 而非 `setfiletype`——
> 原生 Vim 在 `filetype.vim` 里先注册 `*.ft setf forth` 再加载
> runtimepath 的 ftdetect，普通 `setf` 会输掉这场竞态。
