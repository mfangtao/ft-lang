# FT → WASM（C→wasm 路径）

E4 运行时目标：把 FT 程序编到 **WebAssembly**（或等价可移植目标），
在浏览器 / Node / wasmtime 中运行。本页是完整工作流与本机工具链探测结果。

## TL;DR

```bash
python -m ft buildw ft_examples/fib.ft -o out/fib.wasm
# 产出（同一 stem）：
#   out/fib.c     C99 源（WASM 首选路径）
#   out/fib.wasm  若本机有 C→wasm 工具链
#   out/fib.js    JS-as-portable 回退（无 wasm 工具链时）
#   out/fib.html  runner HTML（优先 wasm，失败则 JS）

node out/fib.js          # Node 直接跑
# 浏览器：打开 out/fib.html（需静态服务器以便 fetch .wasm）
python -m http.server    # 在 out/ 目录起服，访问 /fib.html
```

### Freestanding 子集（lists as memory）— 已在本机验证

`ft.wasm_min` 产出 **无 libc** 的 wasm32 模块（VS LLVM clang 20），
lists 以 tagged `V{t,v}` 存进线性内存堆。宿主只需两个 import：

| import | 作用 |
|---|---|
| `env.print(i32)` | 打印整数（兼容旧 runner） |
| `env.print_str(ptr,len)` | 打印 `ft_buf` 里的文本（列表格式化结果） |

```bash
# 9 个 cookbook 级程序：FT → freestanding C → .wasm → Node WebAssembly
python -m ft_tests.test_wasm_more
# 或手工：
python -c "from ft.wasm_min import *; open('p.c','w').write(emit_freestanding_c(open('ft_examples/wasm_cookbook/cb_topk.ft').read()))"
clang --target=wasm32 -nostdlib -O2 -Wl,--no-entry -Wl,--export-dynamic -Wl,--allow-undefined -o p.wasm p.c
node ft_examples/run_wasm.js p.wasm
```

## 什么能在 wasm 上跑（矩阵）

| 能力 | freestanding (`wasm_min`) | full C (`buildw`/wasi-sdk) | 说明 |
|---|---|---|---|
| int 算术 / 比较 / 逻辑 | ✅ | ✅ | 地板除 `%` 与 VM 对齐；算术仅收 int（`1+true`/`2*"3"`/`1/0` 与 VM 同报错），比较走 `ft_cmp3`（num/bool、str 字典序、list 递归 eq-first，其余报错） |
| `if` / `while` / `break` / `return` | ✅ | ✅ | 尾赋值返回 null、`T …{…}:…` 两臂尾值与 VM 一致 |
| `for x in Rg(n)` / `Rg(a,b)` / `0..n` | ✅ | ✅ | 展开成 C `for`；界走 `Iv` 强转（`Rg("2","5")` 可用），循环变量赋回提升的 V（循环后保留末值） |
| `for x in list` / `for x in str` | ✅ | ✅ | 堆上迭代；str 逐字符，其它类型报 `not iterable` |
| 列表字面量 / 嵌套列表 | ✅（≤8 元素/字面量） | ✅ | 之后 `P` 扩容 |
| 索引 `xs[i]` / `xs[i]=v`（含负下标） | ✅ | ✅ | 与 VM `index get/set` 同规则：仅 list/str + int/bool 键，负下标回绕，越界/坏键/串赋值报错 |
| `G(o,k[,dflt])` | ✅ | ✅ | 非 list、键不可 `int()`、越界 → 默认值（键串只走十进制，无 0x） |
| `P/Z/Sm/Mn/Mx/Ab/Iv` | ✅ | ✅ | 类型检查与 VM 一致：`Z` 仅 str/list、`Sm` 仅 int/bool 元素、`Mn/Mx` 空表报错、`Iv` 支持 0x/下划线/科学计数截断 |
| `Srt/Rv/Sl` | ✅ | ✅ | `Srt` 走 `ft_cmp3`（str→字符表、混型报错、稳定）；`Rv` 收 list/str；`Sl` 为 Python 切片（负下标回绕、`null` 到尾） |
| `O(...)` 打印 int / list / str | ✅ | ✅ | 格式与 VM 一致；`main` 返回值不打印（与 `ft run` 一致，输出一律走 `O`） |
| 短 ASCII 字符串字面量 | ✅ | ✅ | 非 ASCII 字面量拒绝（见下） |
| `Sv` / `to_str` · `C`/`+` 字符串拼接 | ✅ | ✅ | `to_str` 两侧；`Z`/`==` 支持 str；`C` 非可迭代参数报错 |
| float / map / record | ❌ | ✅（完整 C runtime） | freestanding 刻意排除（编译期 `WasmMinError`） |
| 字符串内置 `Sp`/`J` · UTF-8 长度 | ❌ | ✅ | 码点 vs 字节对齐另立阶段 |
| lambda / `Mp`/`Flt` | ❌ | ✅ | 需闭包 |
| import 多文件 | ❌ | ✅ | 顶层 `I`/`R` 声明直接 `WasmMinError` |
| WASI fd/文件 | ❌ | 需 wasi-sdk | |

### 语义对拍与错误模型（freestanding）

- **对拍门禁**：`ft_tests/test_wasm_parity.py` 三组——CLEAN（4 组程序 stdout 与 VM **逐字节**相等：索引/`G`/切片、比较/排序/`Mn`/`Rv`、`Iv`/`C`/`Sm`/`Z`、控制流/尾值/`Rg` for）、ERROR（27 个错误程序：VM 抛 `FTError`、wasm **trap**，单模块 `f_e{i}` 批量跑 `run_wasm_cases.js`）、SUBSET（11 个子集外构造必须 `WasmMinError`：float/import/record/map/lambda/`in`/多赋值/`Y`/`Ok`/`SrtK`/`Rg` 表达式）。
- **错误模型**：运行时错误经 `ft_die(msg)` 打印消息后 `__builtin_trap()` → node 以非零码退出（**kind 对拍**：与 VM `FTError` 同为「失败」；消息文本与 VM 不同，与 C 后端同一策略）。trap 不毒化实例，后续导出函数仍可调用。
- **子集外 = 编译期拒绝**（`WasmMinError`，不产出 `.wasm`）：浮点字面量、map/记录字面量、lambda、import/顶层 `R` 声明、`in` 操作符、多赋值、`Y`/`Ok`/`SrtK`/`H`/`Cn` 等未接线内建、`Rg` 作表达式（`for … in Rg(…)` 语法糖除外）、非 ASCII 字符串字面量、>8 元素列表字面量。
- **已知 i32 上限**：freestanding `V.v` 为 i32——`2147483647+1` 回绕、超出 i32 的 `Iv` 转换报错（VM 任意精度 / C 后端 int64）。int64 化为独立重构项，对拍语料刻意避开溢出用例。

### Cookbook 程序 × wasm（Node `WebAssembly.instantiate`）

| 程序 | 源 | freestanding .wasm | 与 VM 输出一致 | 备注 |
|---|---|---|---|---|
| primes + gcd | `ft_examples/wasm_cookbook/cb_primes_gcd.ft` | ✅ | ✅ | 列表 push/sum |
| range + sum | `cb_range_sum.ft` | ✅ | ✅ | while 构造列表 |
| binary search | `cb_bsearch.ft` | ✅ | ✅ | 索引 get |
| matrix transpose | `cb_transpose.ft` | ✅ | ✅ | 嵌套列表 |
| matrix add | `cb_matrix_add.ft` | ✅ | ✅ | 嵌套索引 |
| top-k | `cb_topk.ft` | ✅ | ✅ | `Srt`+`Rv`+`Sl` |
| prime sieve | `cb_sieve.ft` | ✅ | ✅ | 列表当布尔标记 + 索引赋值 |
| max subarray (Kadane) | `cb_kadane.ft` | ✅ | ✅ | while + 条件更新 |
| two-sum | `cb_two_sum.ft` | ✅ | ✅ | 嵌套 while + 早退 return |

以上 9 个由 `ft_tests/test_wasm_more.py` 覆盖（无 clang/node 时 skip）。
Freestanding 子集有 int/bool/null/list + **短 ASCII 字符串**（字面量、`Sv`、`C`/`+`、`O`、`Z`、`==`），
cookbook 程序本身仍不依赖字符串/浮点/map。`Sp`/`J` 与 UTF-8 长度语义**不在** freestanding 子集内；
需要完整字符串库时走 `ft buildc` 或 JS 后端。

### 字符串子集 — 决策（已落地最小切片 + 仍保留的硬上限）

**已落地（follow-up 完成）**：
1. `A.Str` 字面量 → `ft_str_from(bytes, len)`（堆上字符串头 + 字节池，ASCII 口径）。
2. `ft_fmt` 支持 `T_STR`：`O("hi")` 原样打印；列表内嵌字符串同样按 `to_str` 渲染。
3. `Sv(x)` = `to_str(x)` 渲染成字符串；`C`/`+` 对字符串做 concat（`to_str` 两侧）。
4. `Z`/`==`/真值（非空）支持 `T_STR`。测试：`ft_tests/test_wasm_more.py::test_wasm_strings_slice`
   （与 VM 参考逐字节对齐）。

**仍排除（硬上限，原因如下）**：
- 真正完整的字符串库需要 UTF-8-vs-码点字节级一致（VM `len("中")=1` 但 UTF-8 是 3 字节）、
  `Sp`/`J` 切分拼接、以及与 VM 相同的 `to_str` 边角（float 尾零、map/record）。任何一项对齐不上
  都会让 wasm 输出与 VM 参考逐字节不等，直接翻红 `test_wasm_more`（acceptance2 单测行）。
- 为保持「无 libc / 仅 2 import / 堆只用 i32 cell」的契约，字符串走手写分配器 + 逐字节拷贝。
- 因此：**非 ASCII 字符串字面量在编译期拒绝**（`WasmMinError`），`Sp`/`J`/UTF-8 长度另立阶段。

在此之前的取舍：需要完整字符串语义请用 `ft buildc`（完整 C runtime）或 JS 后端。

### 工具链（本机 2026-12）

| 工具 | 状态 |
|---|---|
| VS LLVM clang 20.1.8 (`.../VC/Tools/Llvm/x64/bin/clang.exe`) | ✅ 可 `--target=wasm32` |
| wasm-ld（同目录） | ✅ |
| Node v22 `WebAssembly` | ✅ |
| emcc / wasi-sdk / wasmtime | ❌ 未安装 |

`ft.wasm_min.find_clang()` 会探测 PATH 上的 `clang` 以及 VS Community 的 Llvm 路径。


## 两条等价运行时

| 路径 | 产物 | 依赖 | 状态 |
|---|---|---|---|
| **C→wasm**（首选） | `.c` → `.wasm` | emcc / clang-wasm32 / wasi-sdk | 有工具链即编 |
| **JS-as-portable**（回退） | `.js` | Node 或浏览器 | **始终可用，已验证** |

设计取舍：WASM 工具链不是 FT 的硬依赖。`ft buildw` 在缺少工具链时**不失败**，
而是写出 C 源 + JS 可移植产物 + runner HTML，并在 stdout 打印精确 blocker。
这保证「浏览器/node 跑 fib」验收在无 emcc 的机器上仍然成立。

## 工具链探测（`ft buildw` / `ft doctor`）

探测顺序（`ft.wasm.find_wasm_compiler`）：

1. **`emcc`**（Emscripten）— `-O2 -s WASM=1`
2. **`clang --target=wasm32`** — 需能编译空 TU；链接时加 `--no-entry --export-all`
3. **wasi-sdk clang** — `WASI_SDK_PATH` 或 `C:\wasi-sdk` 等常见根；用 `share/wasi-sysroot`

```bash
python -m ft doctor
#   WASM:        no C→wasm toolchain (buildw falls back to JS-as-portable)
#   WASM:        emcc (C:/emsdk/upstream/emscripten/emcc.bat)   # 若已安装
```

### 本机构建时实测（Windows）

| 工具 | 探测 |
|---|---|
| `emcc` | 不在 PATH |
| `clang` / `clang --target=wasm32` | 不在 PATH（MSVC 自带 cl.exe 可用，但无 wasm 目标） |
| `wasm-ld` | 不在 PATH |
| `WASI_SDK_PATH` / wasi-sdk | 未安装 |
| Python `wasmtime` | 未安装 |
| Node | v22 可跑 JS-as-portable |

**精确 blocker**：本机无任何 **C→WASM** 编译器（emcc / clang-wasm32 / wasi-sdk 均缺失）。
MSVC `cl.exe` 仅产原生 PE，不能产 `.wasm`。因此 `ft buildw` 在本机走 **JS-as-portable**，
C99 源仍完整写出，装好工具链后可直接编 wasm（见下）。

## 安装 WASM 工具链（任选其一）

### A. Emscripten（Windows/macOS/Linux）

```bash
# https://emscripten.org/docs/getting_started/downloads.html
git clone https://github.com/emscripten-core/emsdk
cd emsdk && ./emsdk install latest && ./emsdk activate latest
# Windows: emsdk_env.bat   POSIX: source ./emsdk_env.sh
emcc --version
```

### B. wasi-sdk（WASI，适合 CLI/服务端）

```powershell
# 下载 https://github.com/WebAssembly/wasi-sdk/releases 解压到 C:\wasi-sdk
$env:WASI_SDK_PATH = "C:\wasi-sdk"
C:\wasi-sdk\bin\clang.exe --version
```

### C. LLVM clang + wasm-ld

```bash
# 需同时安装 wasm-ld（lld）
clang --target=wasm32 -c t.c -o t.o
wasm-ld t.o -o t.wasm --no-entry --export-all
```

装好后重跑：

```bash
python -m ft buildw ft_examples/fib.ft -o out/fib.wasm
# wrote out/fib.c
# wrote out/fib.wasm  (toolchain: wasi-sdk)
# wrote out/fib.html
```

## 手工编译（等价于 buildw 内部步骤）

```bash
# 1) FT → C
python -m ft buildc ft_examples/fib.ft -o fib.c

# 2a) wasi-sdk
$env:WASI_SDK_PATH = "C:\wasi-sdk"
& "$env:WASI_SDK_PATH\bin\clang" -O2 --sysroot "$env:WASI_SDK_PATH\share\wasi-sysroot" `
  -o fib.wasm fib.c

# 2b) emcc
emcc -O2 -s WASM=1 fib.c -o fib.wasm

# 2c) clang wasm32
clang --target=wasm32 -O2 -nostdlib -Wl,--no-entry -Wl,--export-all fib.c -o fib.wasm
```

## 运行

```bash
# Node（JS-as-portable 或 emcc 产出的 loader）
node fib.js

# wasmtime（.wasm CLI）
wasmtime fib.wasm

# 浏览器 runner（buildw 产物）
python -m http.server 8000
# 打开 http://localhost:8000/fib.html
```

runner HTML 行为：

1. `fetch` 同目录 `*.wasm` 并 `WebAssembly.instantiate`
2. 失败（404 / 解析失败 / import 不匹配）→ 动态加载同目录 `*.js`
3. 页面顶部 tag 显示实际模式：`wasm` 或 `js`

## 产物契约

| 文件 | 何时写 | 说明 |
|---|---|---|
| `<stem>.c` | 总是 | `emit_c` 单文件 C99，含值运行时 |
| `<stem>.wasm` | 工具链成功时 | 二进制 WASM |
| `<stem>.js` | 无 wasm 或编译失败时 | `emit_js` 可移植后端 |
| `<stem>.html` | 总是 | runner，wasm 优先、JS 回退 |

`-o out/fib.wasm` / `-o out/fib.js` / `-o out/fib` 均可：扩展名被忽略，
按 stem 写出上表全部产物。

## 与原生后端的关系

```
FT 源
 ├─ ft run      → Python 栈 VM
 ├─ ft build    → .js（Node/浏览器）
 ├─ ft buildc   → .c（C99 单文件）
 ├─ ft native   → .c → 本机 exe（MSVC/gcc/clang）
 └─ ft buildw   → .c → .wasm（若有工具链） + .js 回退 + .html runner
```

C 运行时同一份（`ft.codegen_c`），因此 native 与 wasm 行为一致；
JS 后端语义对齐（差分测试见 `ft_tests/test_diff_backend.py`）。

## 故障排查

| 症状 | 处理 |
|---|---|
| `no WASM C toolchain found` | 安装 emcc/wasi-sdk/clang-wasm32（上文） |
| `.wasm` 加载后 import 报错 | runner 的 `env` / `wasi_snapshot_preview1` 需与编译目标匹配；wasi-sdk 用 WASI import |
| 浏览器 `fetch` 404 | 用 HTTP 服务打开，不要 `file://` |
| fib 输出不对 | 先 `node fib.js` / `ft run fib.ft` 对照；JS 与 VM 已差分对齐 |
| 想只要 JS | `python -m ft build file.ft -o file.js`（不走 C） |

## 验收对照

| 验收 | 如何满足 |
|---|---|
| 411 WASM 后端或 C→wasm 路径 | `ft buildw` C→wasm 管线 + 工具链探测 |
| 浏览器/node 跑 fib | `node out/fib.js` 已验；浏览器 `out/fib.html` |
| 无工具链仍可交付 | JS-as-portable + 精确 blocker 文档 |
