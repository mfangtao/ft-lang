# FT for Sublime Text

`.ft` 文件的语法高亮与注释切换，原生 Sublime 语法包
（`.sublime-syntax` + `.tmPreferences`）。

## 内容

| 文件 | 作用 |
|---|---|
| `FT.sublime-syntax` | 关键字 `F R V T I break continue return true false null`、注释 `//` 与 `#`、字符串转义、数字（hex/科学计数）、`F name`/`R Name` 定义、142 个内建函数、运算符、`name#anchor` 锚点保留为代码 |
| `Comments.tmPreferences` | 注释切换（`Ctrl+/`）：首选 `// `，次选 `# ` |

## 安装

**方式一：拷贝到 Packages 目录（Windows）**

```powershell
copy FT.sublime-syntax "%APPDATA%\Sublime Text\Packages\User\"
copy Comments.tmPreferences "%APPDATA%\Sublime Text\Packages\User\"
```

**方式二：作为包目录（macOS / Linux）**

```bash
# 整个目录放进 Packages/FT（Preferences → Browse Packages…）
ln -s /path/to/ft-lang/editors/sublime "$HOME/.config/sublime-text/Packages/FT"
```

装好后打开任意 `.ft` 即有高亮；`Ctrl+/`（macOS `Cmd+/`）切换注释。
若系统已装其它声明 `.ft` 后缀的包（如 Forth），在
`Preferences → Settings` 里用 `ignored_packages` 让 FT 语法胜出，
或对单个文件 `View → Syntax → Open all with current extension as… → FT`。

## 验证

```bash
python -m pytest ft_tests/test_sublime_ext.py -q   # 结构契约
```

契约测试锁定：文件存在、语法头（`name`/`file_extensions`/`scope`）、
关键字/注释/锚点/数字/转义模式不漂移、定义捕获先于关键字、
内建集合与 `ft.builtins.BUILTINS` 逐名一致、注释切换变量齐全。
