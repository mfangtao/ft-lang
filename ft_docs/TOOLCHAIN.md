# FT 语言工具链

```bash
python -m ft run file.ft       # 栈式 VM 执行（file 传 `-` 则从 stdin 读源码：UTF-8、I 导入相对 cwd、无 .ftc 缓存；程序 Argv 照常跟在后面）
python -m ft run --no-cache file.ft  # 跳过 .ftc 字节码缓存（二次运行默认命中加速；FT_NOCACHE=1 同效、FT_CACHE_DIR 改目录；flag 须在文件前，文件后属程序 Argv）
python -m ft build file.ft     # 编译为独立 file.js（Node 可跑，无 Python）
python -m ft build --release file.ft  # 三后端一键：file.js + file.c + file.exe（C 同源 O2；-o 为 stem）
python -m ft buildc file.ft    # 编译为独立 file.c（C99，单文件内嵌运行时）
python -m ft native file.ft    # 生成 .c → 调本机 C 编译器（O2）→ 生成 .exe 并运行
python -m ft buildx file.ft    # 字节码链入 ftvm → 独立 exe（O2）
python -m ft nativevm file.ft  # 同 buildx，构建到临时目录并直接运行
python -m ft gen file.ft       # 生成管道：check → fmt --check → run（任一步失败退出非 0）
python -m ft gen --stats file.ft  # 同上 + 逐步耗时行 `[gen] stats check=… fmt=… run=… total=… rc=…`
python -m ft check file.ft [more.ft|dir ...]  # 静态检查（未定义名、参数个数、记录字段；I 导入按文件归因；多文件/目录逐入口，诊断带 file 相对路径；路径传 `-` 从 stdin 读，诊断标 `<stdin>`、I 相对 cwd）
python -m ft check --json file.ft|dir ...  # 同上，JSON 诊断数组（含可选 file 字段，见 DIAG_CODES.md）
python -m ft fmt --check file.ft|dir ...   # CI：已格式化则 0，否则 1 并打印 diff（接受多文件与目录；-w/--diff 同；多文件不带模式报错；路径传 `-` 从 stdin 读——默认出到 stdout、--check/--diff 同款，-w 拒收）
python -m ft test [dir|file]   # 跑 *_test.ft / 含 Assert / // test: 的程序
python -m ft lint --fix file.ft|dir [-w]  # 安全修复：# 注释、?→T、去 let、伪关键字 W/If、裸 map 键、表达式位 T、多余括号、C 三参、循环增量逃逸等 L001–L018（接受多文件与目录；多文件 --fix 必须 -w；路径传 `-` 从 stdin 读——报告标 `<stdin>`，--fix 出到 stdout，-w 拒收）
python -m ft doc file.ft        # 生成 API 文档（Markdown；--format html、-o 文件、--all 含私有）
python -m ft docs --card        # Agent 单页卡（≤8000 字符；语法/坑/142 内建+arity/诊断码/可跑示例，均由源码实时生成；-o 写文件）
python -m ft parse file.ft     # 仅语法
python -m ft disasm file.ft    # 字节码
python -m ft new demo_app      # 脚手架：main.ft + ft.json + README + 测试
python -m ft pack demo_app -o demo_app.ftpack   # 打包为单文件
python -m ft run demo_app.ftpack                # 解压到临时目录并运行入口
python -m ft lsp                # Language Server（stdio JSON-RPC；见 LSP.md）
python -m ft lsp --stdio        # 同上（显式 stdio，便于编辑器配置）
python -m ft repl               # 交互解释器（持久会话；:help :load :quit）
python -m ft debug file.ft      # 行级调试器：断点/步进（-b LINE；(ft-debug) 提示符 c n s bt p l b d q h）
python -m ft cover file.ft      # 行覆盖率：跑一次出报告（--min PCT 不达标退出 1；含 I 导入按文件分行号）
python -m ft watch file.ft      # 源码变更自动重跑（轮询 entry + I 导入闭包 mtime/size；-i SEC 默认 0.3；程序报错不退出，Ctrl+C 停）
python -m ft rename OLD NEW [paths...]   # 作用域感知改名（模块级跨文件；局部/字段/标签不误伤；--dry 预览）
python -m ft rename --anchor a1 NEW [paths...]  # 按稳定锚点 #a1 定位再改名（锚点保留在定义上）
python -m ft deps [entry] [--dir D]      # 本地路径导入锁定 + 重复依赖检测（--lock 写 ft.lock；默认校验 mismatch/stale/重复并 exit 1；--list 只列；--json）
python -m ft index [paths...] [--json] [-o FILE]   # 检索用程序索引：逐文件摘要（行数/F·R 签名+文档注释）+ 倒排词表（标识符、下划线/驼峰子词、注释词，停用词剔除）+ 符号表（名→定义点）；确定性 JSON（sort_keys、无时间戳）
python -m ft index [paths...] --find QUERY [--limit N]  # 检索：按命中词数 + 符号名加权（精确 6 > 子词 4 > 前缀 2 > 子串 1）排序，列出命中文件与符号（--json 出 hits 数组）
python -m ft changelog [FILE]            # 变更日志汇总：解析 CHANGELOG.md 列版本（--version X 单节 / --json / --limit / -o）
python -m ft changelog --check [FILE]    # 发版前门禁：顶部版本须等于 ft/version.py、无重复版本、条目非空、顶部带日期（不满足 exit 1）
python -m ft changelog --from-git [RANGE]  # 从 git log 起草发行说明：默认最近 tag..HEAD，conventional 提交按类分组（--release/--date/--title/--bump/--dir/--json）
python -m ft completion bash               # 打印 bash 补全脚本（子命令/pkg 动词/逐命令 flag；重定向到 bash-completion 目录安装；检入副本 completions/ft.bash）
python -m ft completion powershell         # 打印 PowerShell 补全脚本（-Native 注册；自动移除遮蔽的 ft→Format-Table 别名；flag 补全需 pwsh 7+，5.1 仍补子命令/文件；检入副本 completions/ft.ps1）
python ft/dist/ft.pyz run file.ft   # zipapp，仅需 Python3
```

## 交互与 IDE / REPL & LSP

```bash
python -m ft repl
ft> x=6*7
ft> F add(a,b)=a+b
ft> add(x,1)
43
ft> :load lib.ft
ft> :quit
```

REPL 命令：`:help` / `:load <file>` / `:quit`（另支持 `:clear`）。
变量与 `F`/`R` 定义跨行持久；每行在持久全局帧上求值。

## 调试 / Debug

```bash
python -m ft debug file.ft -b 12      # 在源码第 12 行断点（-b 可重复、可放 file 前后）
(ft-debug)                            # 入口自动停靠；提示符命令：
c 继续到下一断点 | n 步过（不进被调函数）| s 步入 | bt 调用栈
p <名> 打印当前帧取值 | l 列源码 | b/d <行> 增删断点 | q 退出 | h 帮助
空回车重复上一命令（默认 n）
```

行级停靠：`n`/`s` 以「源码行变化」为粒度（一条语句含其调用算一步）；
`bt` 显示每层函数与所在行。仅作用于栈式 VM（`ft run` 同款语义）。

`python -m ft lsp` 提供诊断（复用 `ft check`）、补全（关键字/内置/作用域名）、
跳转定义（`F`/`R`）、hover（内置元数）。VS Code / Neovim 接入步骤见
`ft_docs/LSP.md`。

## 项目与打包 / Project & pack

```text
demo_app/
  main.ft        # 入口
  ft.json        # { "name": "...", "entry": "main.ft", "version": "0.1.0" }
  README.md
  main_test.ft
```

`ft pack` 把目录下全部 `.ft`（以及 `ft.json`）打成 **zip 格式** 的
`.ftpack`。`ft run app.ftpack` 解压到临时目录，按 `ft.json` 的 `entry` →
`main.ft` → 唯一 `.ft` 文件的顺序选择入口后运行。

## 模块

```text
I "lib.ft"          # 导入（展开合并声明）
F main(){O(add(2,3))}
```

## 稳定锚点

```text
F add#a1(a,b)=a+b   # #a1 为稳定 ID，改名时 AI 可锚定，词法忽略
```

改名工具（ROADMAP30 #25）按锚点定位、按作用域改写，锚点字节保留在定义上：

```bash
python -m ft rename --anchor a1 total .   # 找到 name#a1 → 全局改 name→total
python -m ft rename add total src/        # 直接按名改（OLD NEW [paths...]）
python -m ft rename --dry add total .     # 只预览不写盘
```

模块级 `F`/`R`/变量跨给定文件改（同名局部、字段访问、记录字段标签、类型
标注不动）；纯局部名仅在唯一绑定作用域内改，多作用域同名报错（编辑器里用
LSP rename 按光标消歧）。

## 静态检查

- 未定义名 / 未定义函数
- 调用参数个数
- 记录字段是否声明
- 未知类型名（警告）

诊断码 E001–E005 / W101–W104 与 JSON 格式见 ft_docs/DIAG_CODES.md。

## 独立 JS

`ft build` 生成的 `.js` 内嵌运行时，直接：

```bash
node file.js
```


## 原生后端（C99）

ft buildc 把 FT 程序编译成**单个自包含 C99 文件**（内嵌值运行时与已支持内置
O G P C Sp Rg 等），不需要 Python / Node 即可运行。未实现的内置
（`Read/Write/App/Exist/JsonP/JsonS/Now/FmtTime/Since/Match/Lines/Pad`）
在 **编译期报错**，不会静默编成 `env_get`（见 `C_LIMITS.md`）：

```bash
python -m ft buildc file.ft -o file.c
gcc -O2 -std=c99 -o file file.c -lm          # 或 clang / MinGW
# Windows MSVC:
#   vcvars64.bat && cl /nologo /O2 /utf-8 /std:c11 file.c /Fe:file.exe
./file

python -m ft native file.ft                  # 一步：生成 + 编译 + 运行
```

ft native 自动探测编译器（MSVC cl / gcc / clang / tcc）。语义与
ft run（栈式 VM）一致：floor 除法与取模、末表达式为返回值、dict 迭代产出
(k,v) 对、字符串按码点计长。已知限制：整数为 int64（非任意精度），内存只分
不释（短进程无妨）。

本机（开发机）已验证：MSVC 19.50（VS 18 Community + vcvars64）可编译；
ft_examples/fib.ft 原生运行输出 55 / 6765，与 VM 一致。

### 发布构建（O2 release path）

发布二进制一律走 **O2 优化**。**一键三后端**：`python -m ft build --release file.ft`
写出同名 `.js` / `.c` / `.exe`（`.exe` 由刚写出的 `.c` 经 `compile_c_to_exe` 固定 O2
编译，与下方表一致；`-o stem` 指定输出词干）。`ft native` / `ft buildx` 的编译命令由工具链
固定 O2（`ft_tests/test_toolchain.py::test_release_o2_flags` 锁定，不随环境
漂移）；`ft buildc` 产出 C 源，编译器与优化级由你选择，发布时用下方 O2 命令。

| 路径 | 命令 | 默认优化级 |
|---|---|---|
| 一步出货（生成 + 编译 + 运行） | `python -m ft native file.ft` | MSVC `/nologo /O2 /utf-8 /std:c11`；gcc/clang `-O2 -std=c99 -pthread -lm` |
| C 源分发（自己掌控编译） | `python -m ft buildc file.ft -o file.c` + 手动编译 | 自选；发布用下方 O2 命令 |
| 字节码 → ftvm exe | `python -m ft buildx file.ft`（或 `nativevm`） | MSVC `/nologo /O2 /utf-8 /std:c11`；gcc/clang `-O2 -std=gnu99 -D_GNU_SOURCE -lpthread` |

手动编译 `buildc` 产物的 O2 发布命令：

```bash
# gcc / clang / MinGW
gcc -O2 -std=c99 -pthread -o file file.c -lm
# Windows MSVC（vcvars64.bat 环境内）
cl /nologo /O2 /utf-8 /std:c11 file.c /Fe:file.exe
```

- **验证**：产物输出须与 `python -m ft run file.ft` 逐行一致
  （`ft_examples/fib.ft` → 55 / 6765）；C↔VM 差分门禁见
  `ft_tests/test_c_codegen.py`。
- **性能参照**：`ft_docs/PERF.md` — native C fib(24) ~4.4 ms（VM ~1074 ms）。
- 可选强化：手动编译时可追加 `-O3` / `-flto` / `strip`（门禁固定 O2，
  extra 标志不保证所有编译器可用）。
- 调试走 VM 侧：`ft run` / `ft debug`；`native`/`buildx` 产物是优化后的
  release 二进制，不接调试器。
