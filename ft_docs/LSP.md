# FT LSP — 编辑器接入 / Editor Integration

`python -m ft lsp` 是一个最小可用的 Language Server（stdio JSON-RPC）。
无需额外依赖，仅需 Python 3。

## 支持的协议方法 / Protocol methods

| Method | 类型 | 行为 |
|---|---|---|
| `initialize` | request | 返回 capabilities（sync/completion/definition/references/rename/hover/signatureHelp/formatting/documentSymbol/codeAction/**workspaceSymbol**）；`rootUri`/`rootPath`/`workspaceFolders` 记为 workspace/symbol 扫描根 |
| `initialized` | notification | 记录就绪状态 |
| `shutdown` | request | 结果 `null`，进入可退出状态 |
| `exit` | notification | 结束进程（`shutdown` 后 → 0，否则 → 1） |
| `textDocument/didOpen` | notification | 缓存文档并 `publishDiagnostics` |
| `textDocument/didChange` | notification | 全量同步（`textDocumentSync: 1`），刷新诊断 |
| `textDocument/didClose` | notification | 清空该文档诊断 |
| `textDocument/didSave` | notification | 重新发布诊断 |
| `textDocument/completion` | request | 关键字 + `BUILTINS` + 当前文档名字 + 导入闭包公开 `F`/`R` 与**模块级变量**（赋值/`V`/`for`/多赋值目标，`collect_module_vars`；函数局部不列、私有 `_` 名不列，当前文档同名优先不重复）；**服务端前缀过滤 + 相关性排序**：光标前标识符串非空时按大小写不敏感子序列匹配过滤（精确前缀 > 不分大小写前缀 > 子串 > 模糊子序列），命中项带 `sortText`（`<rank>_<label>`）并按 rank→label 排好序返回，无命中返回 `[]` |
| `textDocument/definition` | request | 跳到光标标识符的绑定点：**局部/参数优先**（参数名、`V`/`for` 循环变量、赋值目标、模块级赋值 → 当前文档首个绑定位），否则 `F`/`R` 声明（按 token 位置）；当前文档未声明时按 `I "..."` 导入闭包查找（含传递导入），未保存的打开缓冲优先于磁盘 |
| `textDocument/references` | request | 该标识符**同一绑定**的全部出现位置（`Location[]`）——作用域消歧：其它函数的同名局部、遮蔽绑定、字段访问 `p.x`、记录字段标签、类型标注不混入（光标落在这些非绑定位置时回退词法扫描）；模块级符号（当前文档或导入闭包有 `F`/`R` 声明）跨文件扫描——范围 = 当前文档 ∪ 导入闭包 ∪ 已打开且导入声明文件的文档 ∪ **项目根下磁盘未打开的传递导入方**（`_disk_importers` 反向 BFS），纯局部标识符仅当前文档；`context.includeDeclaration:false` 可去掉 `F`/`R` 声明点（含跨文件声明点）；无标识符返回 `[]` |
| `textDocument/prepareRename` | request | 光标处可改名标识符的 `{range, placeholder}`；无标识符 / 关键字 / 内建 / 字段访问 / 记录字段标签 / 类型标注返回 `null` |
| `textDocument/rename` | request | **作用域感知改名**（同 references 扫描）→ `WorkspaceEdit {changes}`：只改与光标同一绑定的出现（函数局部互不串、遮蔽不误伤、字段/标签/类型标注不动）；模块级符号（当前文档或导入闭包有 `F`/`R` 声明）时扩展到导入闭包 + 其它**已打开**且导入声明文件的文档（打开缓冲优先于磁盘）+ **项目根下磁盘未打开的传递导入方**（磁盘文件改名随 WorkspaceEdit 落盘，避免漏改产生未定义引用），纯局部标识符仅当前文档；新名非法 / 是关键字或内建 / 光标无可改名标识符（含字段·标签·类型位）时报 JSON-RPC error |
| `textDocument/hover` | request | 内置函数元数（`BUILTIN_ARITY`）/ 关键字 / 用户函数完整签名 / 记录字段列表（`collect_record_fields`：`- field` / `- field: type`）；用户声明查当前文档，未声明时按 `I "..."` 导入闭包查找（打开缓冲优先于磁盘；本地遮蔽不借用导入的 hover） |
| `textDocument/signatureHelp` | request | 光标处最内层调用的签名：当前文档 `F` 声明（参数名+类型+声明行）优先，否则内建元数标签（`p1..pn`/`...`/`pN?`），再否则 `I "..."` 导入闭包的 `F` 声明（打开缓冲优先于磁盘；callee 被本地绑定遮蔽时返回 `null`）；`activeParameter` 按顶层逗号计数（字符串/注释/嵌套括号内逗号不计），超出范围钳到最后一个参数；无包裹调用或未知 callee 返回 `null`；触发字符 `(` `,` |
| `textDocument/formatting` | request | 全文档替换编辑，复用 `ft fmt`（`fmt_source`）；style由 formatter 决定，忽略客户端 `tabSize`/`insertSpaces`；文档未打开或解析失败返回空编辑（format-on-save 不报错） |
| `textDocument/documentSymbol` | request | 层级大纲 `DocumentSymbol[]`：模块级 `F`（kind Function，`detail` 为**该声明自己的**完整签名，重名函数不共享首声明签名）/ `R`（kind Struct，字段为 children kind Field）/ 模块级变量赋值（kind Variable，**每个绑定点各列一条**，重绑定 `x = 5` 也进大纲），文档序；嵌套 `F` 挂为父函数 children；同层重名且 detail 无法区分时追加 `line N` 后缀；函数局部与 lambda 参数不进大纲；文档未打开或词法失败返回 `[]` |
| `textDocument/codeAction` | request | **lint 快速修复**：对当前文档跑 `lint_source`（L001–L018 安全改写），有改动时返回——`quickfix`（当任一 fix 的行落在请求 `range` 内，标题 `Fix FT lint (Lxxx, …)` 只列**命中行的规则码**）+ `source.fixAll`（只要存在 fix 即提供，标题带总数与全部规则码）；两者的 `edit` 均为整文档替换（lint 规则按 fixpoint 组合改写，不假装单规则隔离），`context.only` 按 LSP 规则过滤；文档未打开 / 无 fix 返回 `[]` |
| `workspace/symbol` | request | **工作区符号搜索**（Ctrl+T / Go to Symbol in Workspace）：扫描 workspace 根（initialize `rootUri`/`rootPath`/`workspaceFolders`，缺省回退到首个打开文档的项目根；无根返回 `[]`）下全部 `.ft`（打开缓冲胜磁盘、隐藏/`node_modules`/`__pycache__` 跳过、5000 文件/1MB 上限与 `_disk_importers` 同源），`collect_document_symbols` 层级展平为 `SymbolInformation[]`（`containerName` = 父函数/记录名）；查询按 `_match_rank` 过滤排序（空前缀全量，精确前缀 > 不分大小写前缀 > 子串 > 模糊子序列），私有 `_` 名不列（E202），结果按 rank→name→uri 排序、截断 200 条 |

诊断复用 `ft.checker.check_source`（含词法/语法错误 E004/E005），
行列映射为 LSP 的 **0-based** `line`/`character`（`ft check` 的诊断是 1-based）。

**多文件**：入口文档的 `I "..."` 会按磁盘展开（`LineMap` 归因），
导入符号不再误报 `E001 undefined`；诊断按文件分组——当前文档始终先
`publishDiagnostics`，import 闭包内其它有诊断的文件也会收到各自的推送
（行号为该文件原始坐标）。

补全关键字：`F R V T return break continue f in I true false null for`。

## 启动 / Launch

```bash
python -m ft lsp            # stdio 传输（默认）
python -m ft lsp --stdio    # 等价，便于编辑器配置显式声明
```

工作目录随意；当前文档诊断基于编辑器传入的文本，`I "..."` 导入按
入口文件所在目录从磁盘读取。

## VS Code

语法高亮与语言配置（`//`/`#` 注释、括号配对、`.ft` 关联）随仓库
[`editors/vscode/`](../editors/vscode/) 扩展提供；**该扩展内置零依赖
LSP 客户端**（`extension.js` + `lspc.js`，无 npm 依赖）——装好扩展即
自动启动 `ft lsp`，诊断 / 补全 / 跳转 / 悬停 / 改名 / 签名提示 / 大纲 /
lint 快速修复 / 格式化 / 工作区符号搜索开箱即用，无需再配客户端。

server 启动命令解析（`ft.serverCommand` 设置为空时自动探测）：

1. 工作区根含 `ft/__init__.py`（仓库检出）→ `python -m ft lsp --stdio`，cwd = 工作区根；
2. 否则 → PATH 上的 `ft lsp --stdio`（scoop/brew/zipapp shim），spawn 失败（ENOENT）时回退 `python -m ft lsp --stdio`。

设置项：`ft.serverCommand`（精确命令数组，覆盖自动探测）、
`ft.pythonPath`（`python -m ft` 用的解释器，默认 `python`）。
启动日志在 Output 面板 **FT** 通道。

### 高级：手动接入其它客户端

不使用内置客户端、或接入其它编辑器时，任何能起 stdio server 的 LSP
客户端均可，最小 `package.json` 启动配置示例：

```jsonc
{
  "activationEvents": ["onLanguage:ft"],
  "contributes": {
    "languages": [{ "id": "ft", "extensions": [".ft"] }]
  }
}
```

客户端侧（`extension.ts` 示意）：

```ts
const serverOptions = {
  command: "python",
  args: ["-m", "ft", "lsp"],
  transport: TransportKind.stdio,
};
const clientOptions = {
  documentSelector: [{ scheme: "file", language: "ft" }],
};
new LanguageClient("ft", "FT Language Server", serverOptions, clientOptions).start();
```

## Neovim（0.8+）

语法高亮与 `.ft` filetype 检测由仓库 [`editors/nvim/`](../editors/nvim/)
插件提供（`ftdetect` + `syntax` + `ftplugin`），可先把它加入
`runtimepath` 再配 LSP；下面的 `vim.filetype.add` 行在只装 LSP、
不装语法插件时仍需要。

`~/.config/nvim/lua/ft_lsp.lua`（或放进 `after/lsp/ft.lua`）：

```lua
vim.filetype.add({ extension = { ft = "ft" } })

vim.api.nvim_create_autocmd("FileType", {
  pattern = "ft",
  callback = function(args)
    vim.lsp.start({
      name = "ft-lsp",
      cmd = { "python", "-m", "ft", "lsp" },
      root_dir = vim.fs.dirname(vim.fs.find({ "ft.json", ".git" }, { upward = true })[1]),
    }, { bufnr = args.buf })
  end,
})
```

常用命令：`gd` 跳转定义、`K` hover、`<C-x><C-o>` 或补全插件触发补全。

## 诊断来源

| 来源 | 码 | 说明 |
|---|---|---|
| 词法 | E005 | `unterminated string` 等 |
| 语法 | E004 | `expected ...` |
| 静态检查 | E001–E003 / W101–W104 | 未定义名、参数个数、记录字段等 |

完整码表见 `ft_docs/DIAG_CODES.md`。LSP `Diagnostic.code` 与
`python -m ft check --json` 的 `code` 字段一致。

## 限制 / Limits（1.3.x 最小实现）

- 文档同步为全量（不做增量 diff）
- 补全已做**服务端前缀过滤与相关性排序**（光标前标识符串为前缀，子序列匹配是客户端模糊打分的超集；空前缀仍返回全量；词法走 `isalnum`+`_` 的 best-effort，字符串字面量内的光标由客户端词法模式最终裁决）；作用域名字为文件级 best-effort；补全已含**导入闭包**的公开 `F`/`R` 名（当前文档 ∪ `I "..."` 传递闭包，打开缓冲优先于磁盘，私有 `_` 名按 E202 不列，当前文档同名标签优先）与导入文件的**模块级赋值名**（`collect_module_vars`，kind Variable、detail `imported variable · <file>`）
- 定义跳转覆盖**局部绑定**（参数 / `V`/`for` 循环变量 / 赋值目标 / 模块级赋值 → 当前文档首个绑定位，与 references/rename 同一作用域模型）与 `F`/`R` 名字（跨文件 definition 覆盖 `I "..."` 导入闭包：当前文档优先，未声明再查导入文件，打开缓冲优先于磁盘）；字段访问/类型标注等非绑定位置不跳
- signatureHelp 的 callee 解析已跨文件（当前文档 → 内建 → 导入闭包的 `F` 声明，打开缓冲优先于磁盘，本地遮蔽抑制导入）；references / rename 已**作用域消歧**——按 `F`/lambda 作用域解析绑定（模块 / 函数局部两层 + 参数、`V`/`for` 循环变量、赋值、嵌套 `F` 名），同名局部互不串、遮蔽绑定不误伤、字段访问/记录字段标签/类型标注不参与改名（这些位置的 rename 拒绝、references 回退词法）；作用域为词法近似（函数内任一处赋值即视为该函数局部，镜像 VM 槽位语义的静态化；编辑中途的不完整源码 best-effort）；references 已跨文件——模块级符号范围 = 当前文档 ∪ 导入闭包 ∪ 已打开且导入声明文件的文档（与 rename 同一 `_global_docs` 助手）∪ **磁盘上未打开的传递导入方**（`_disk_importers`：从当前文档目录向上找 `ft.json`/`.git` 项目根，整树扫 `.ft` 直接导入边做反向 BFS；打开缓冲优先于磁盘——缓冲不导入则磁盘版不入列；best-effort 上限 5000 文件 / 单文件 1MB，隐藏目录与 `node_modules`/`__pycache__` 跳过，当前文档不在磁盘上时跳过扫描）；rename 同范围（拒绝关键字与内建名）
- hover 覆盖内置元数与关键字；用户函数显示**完整签名**（`F name(a, b: n) ret`，取自 `collect_signatures`，未标注参数/返回类型即省略）、记录显示**字段列表**（`collect_record_fields` 词法提取 `R Name{f, g: t}`，逐字段 `- f` / `- f: type`，空记录回退种类）；声明查询已跨文件——当前文档未声明时按导入闭包查找（打开缓冲优先于磁盘，本地遮蔽优先于导入）
- documentSymbol 为词法近似的大纲：只列模块级绑定与嵌套 `F`/记录字段，重名绑定按文档序各列一条（每条 `F` 用自己的声明签名、变量每个绑定点一条，同层 detail 无法区分时加 `line N` 后缀）、不列函数局部与 lambda；范围由 token 位置推得（best-effort，编辑中途的不完整源码可能缺项）
- codeAction 的 lint 快速修复为**整文档替换**（lint 规则按 fixpoint 组合改写，一次应用全部安全修复；`quickfix` 标题只列命中行的规则码）；lint 规则码**不进 `publishDiagnostics`**（诊断仍是 `check_source` 的 checker 信号），灯泡靠客户端对 codeAction 的按需请求（Ctrl+. / lightbulb）触发
- workspace/symbol 为**词法近似的工作区扫描**：符号取自 `collect_document_symbols`（与文档大纲同一来源，编辑中途的不完整源码 best-effort），无 workspace 根（initialize 未给且无打开的文件文档）返回 `[]`；结果截断 200 条、私有 `_` 名不列；打开缓冲胜磁盘但**未保存的新建文档**仅在有打开文档可推根时参与

## 进程内自测 / In-process tests

无需编辑器：

```bash
python -m pytest ft_tests/test_lsp.py -q            # server 协议
python -m pytest ft_tests/test_vscode_lsp_client.py -q  # VS Code 客户端（含 node 环回真 server）
```

`ft.lsp.LSPHandler.handle(msg)` 直接接收 JSON-RPC 消息对象并返回待发送消息列表，
适合单元测试与嵌入。

## 传输细节 / Framing

标准 LSP 帧：

```text
Content-Length: <n>\r\n
\r\n
<n bytes of UTF-8 JSON>
```

一个请求一个响应；诊断推送是无 `id` 的 notification
（`textDocument/publishDiagnostics`）。
