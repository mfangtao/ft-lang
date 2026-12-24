# FT for VS Code

语法高亮与语言配置，打开任意 `.ft` 文件即生效。

## 内容

| 文件 | 作用 |
|---|---|
| `syntaxes/ft.tmLanguage.json` | TextMate 语法：关键字 `F R V T I break continue return true false null`、注释 `//` 与 `#`、字符串转义、数字（hex/科学计数）、`F name`/`R Name` 定义、139 个内建函数、运算符、`name#anchor` 锚点 |
| `language-configuration.json` | 行注释 `//`、括号配对与自动闭合 |
| `package.json` | 扩展清单（`languages` + `grammars` 贡献点） |
| `syntax-tests/` | headless 分词 harness（`tokenize.js` + vscode-textmate 依赖，供 `test_syntax_hl` 按需 `npm install`，`node_modules` 已 gitignore） |

## 安装（开发版）

```bash
# 方式一：拷贝到扩展目录（Windows）
copy editors\vscode %USERPROFILE%\.vscode\extensions\ft-lang-ft-lang-0.1.0

# 方式二：打包后安装
npx @vscode/vsce package --no-dependencies
code --install-extension ft-lang-0.1.0.vsix
```

装好后重新加载 VS Code，打开任意 `.ft` 即有高亮。也可用任何支持
TextMate 语法的编辑器（Sublime Text / Zed 等）引用同一 `ft.tmLanguage.json`。

## 验证

```bash
python -m pytest ft_tests/test_vscode_ext.py -q   # 结构契约
python -m pytest ft_tests/test_syntax_hl.py -q    # headless 真分词
```

契约测试锁定：manifest 贡献点 ↔ 文件存在、语法内建集合与 `ft.builtins.BUILTINS`
逐名一致、关键字/注释/锚点模式不漂移。`test_syntax_hl` 用
`vscode-textmate` 对共享样例真实分词，逐位断言 scope
（无 node/npm 或依赖安装失败时跳过）。
