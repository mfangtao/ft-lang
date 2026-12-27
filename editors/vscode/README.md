# FT for VS Code

语法高亮 + 语言配置 + **内置语言服务器客户端**：打开任意 `.ft` 文件即有
高亮，诊断（红波浪）、补全、悬停、跳转定义、查找引用、改名、签名提示、
大纲、lint 快速修复、格式化、工作区符号搜索全部开箱即用——无需安装任何
LSP 客户端扩展。

## 内容

| 文件 | 作用 |
|---|---|
| `syntaxes/ft.tmLanguage.json` | TextMate 语法：关键字 `F R V T I break continue return true false null`、注释 `//` 与 `#`、字符串转义、数字（hex/科学计数）、`F name`/`R Name` 定义、142 个内建函数、运算符、`name#anchor` 锚点 |
| `language-configuration.json` | 行注释 `//`、括号配对与自动闭合 |
| `package.json` | 扩展清单（`languages` + `grammars` + `main` + `ft.serverCommand`/`ft.pythonPath` 设置） |
| `extension.js` | VS Code 接线层：server 生命周期、文档同步（didOpen/didChange/didClose/didSave，变更 200ms 防抖）、诊断收集、10 个 provider 注册 |
| `lspc.js` | **零依赖协议层**（无 `vscode` import）：Content-Length framing、JSON-RPC 连接、server 命令自动探测——node 可直接单测 |
| `lsp-tests/loopback.js` | 协议环回：单测 framing/命令解析，再直连真实 `python -m ft lsp` 验证 initialize→诊断→补全→跳转→悬停→格式化→大纲→shutdown |
| `syntax-tests/` | headless 分词 harness（`tokenize.js` + vscode-textmate 依赖，供 `test_syntax_hl` 按需 `npm install`，`node_modules` 已 gitignore） |

## server 启动

`ft.serverCommand` 为空时自动探测：

1. 工作区根含 `ft/__init__.py`（本仓库检出）→ `python -m ft lsp --stdio`，cwd = 工作区根；
2. 否则 → PATH 上的 `ft`（scoop/brew/zipapp），ENOENT 时回退 `python -m ft`。

日志在 Output 面板 **FT** 通道。手动覆盖见 `ft.serverCommand` 设置，
详见 [`ft_docs/LSP.md`](../../ft_docs/LSP.md)。

## 安装（开发版）

```bash
# 方式一：拷贝到扩展目录（Windows）
copy editors\vscode %USERPROFILE%\.vscode\extensions\ft-lang-ft-lang-0.1.0

# 方式二：打包后安装
npx @vscode/vsce package --no-dependencies
code --install-extension ft-lang-0.1.0.vsix
```

装好后重新加载 VS Code，打开任意 `.ft` 即有高亮与 LSP 功能。Sublime Text
另有原生语法包 [`editors/sublime/`](../sublime/)；其它支持 TextMate 语法的
编辑器（Zed 等）也可引用同一 `ft.tmLanguage.json`（LSP 需按 `LSP.md`
手动接入）。

## 验证

```bash
python -m pytest ft_tests/test_vscode_ext.py -q         # manifest/语法结构契约
python -m pytest ft_tests/test_vscode_lsp_client.py -q  # LSP 客户端契约 + node 环回真 server
python -m pytest ft_tests/test_syntax_hl.py -q          # headless 真分词
```

契约测试锁定：manifest 贡献点 ↔ 文件存在、`main`/`activationEvents`/
`ft.*` 设置齐全、extension.js 注册全部 10 个 provider 与文档同步、lspc.js
不 import `vscode`、语法内建集合与 `ft.builtins.BUILTINS` 逐名一致。
`test_vscode_lsp_client` 的环回用 node 驱动 lspc.js 直连真实 `ft lsp`
（framing 分片、10 capabilities、E004/E005 诊断、补全/跳转/悬停/格式化/
大纲、shutdown 退出码 0；无 node 时跳过环回、保留结构契约）。
`test_syntax_hl` 用 `vscode-textmate` 对共享样例真实分词，逐位断言 scope
（无 node/npm 或依赖安装失败时跳过）。
