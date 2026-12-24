# FT 语言体检（完整性 / 扩展性 / 性能）

日期：2026-12-19 · 版本 **1.4.7** · 本机 Windows 实测

## 1. 完整性

| 维度 | 状态 | 证据 |
|---|---|---|
| 核心语法 | 完整可用 | F/R/V/T/return/break/解构/Fmt/Guard/并发 |
| 标准库 | 覆盖脚本/工具 | 137 内置名；文件/JSON/时间/通配 |
| 后端 | 5 条 | Python VM · JS · buildc C99 · wasm freestanding · **native ftvm** |
| C/VM 内置对齐 | **139/139** | `codegen_c` 与 `ftvm` 全量 |
| 测试门禁 | **acceptance2 46/46** | 含 multimodel_10、native_vm |
| 评测面 | 97 题 | gen 22 + med 28 + multimodel 10 + golden 30 |
| 真实示例 | 4 CLI | wordtool / logtool / csvq / mdstats |

**已知缺口（完整性）**

- JS 后端部分边角与 VM 不同（历史 xfail 已修大头；`[]` 真值等曾文档化）
- wasm freestanding：无字符串/超出 int32/部分内置（有意子集）
- C 后端大整数 wrap vs VM bigint（策略已钉死）
- 非主流后端（浏览器真 wasm 二进制）依赖本机 clang，未进默认 CI 矩阵

## 2. 扩展性

| 路径 | 难度 | 说明 |
|---|---|---|
| 加内置 | 中 | **6 处同步**：builtins、VM、codegen_js、codegen_c、ftvm、checker 元数 |
| 加语法 | 中高 | lexer → parser → compiler/VM + JS/C + fmt/checker |
| 加包 | 低 | `ft.pkg` / `ft pkg publish|install`、路径依赖 |
| 加示例/教程 | 低 | cookbook runner 自动收集 |
| 加后端 | 高 | 字节码协议已稳定（`compiler.py`），可接 JIT/WASM 全量 |

**扩展性瓶颈**：多后端 parity 税（改语义要 3–5 端同步 + 差分测试）；文档 SPEC/AGENT_CARD/PITFALLS 需跟改。

## 3. 性能（本机热路径）

| 运行时 | fib(22) | sum(1e5) | 备注 |
|---|---:|---:|---|
| Python VM | **~45 ms** | ~95 ms | 进程内 `ft.api.run`，含编译（`python -m ft run` 子进程另含解释器启动，fib22 ~200–290 ms） |
| **native ftvm** | **~7 ms** | ~8 ms | 发布用路径（exe 子进程实测；帧池 2026-12-22 后 ~10→~7 ms） |
| Node JS | ~20–80 ms 量级 | — | JIT |
| 原生 C 源 | ~4 ms 量级 | — | `buildc`/`native` |
| wasm freestanding | 与 JS 同量级 | — | i32 子集 |

**差距根因**：默认 VM 是 Python 解释字节码；`buildx`/`nativevm` 提供 fib22 约 6×、sum1e5 约 12× 提速（2026-12-22 两轮复测：VM superop/Frame/free 池/shape-1 微雕 171→75→68→45 ms；native 帧池后 fib22 10→7 ms；12-19 旧值已过时）。

**再提速选项（按 ROI）**

1. **文档+默认推荐 native**（零代码）——教程/示例默认 `buildx`  
2. Python VM 槽位化局部变量 / 闭包缓存（预计再 10–30%）  
3. 全量 WASM（字符串+宽整数）或 JIT（投入大）

## 4. 建议优先级

| 优先级 | 项 | 影响 | 工作量 |
|---|---|---|---|
| **P0** | 示例/README 默认走 `nativevm`/`buildx` 性能叙事 | 用户感知 | 低 |
| **P0** | 第三方模型跑 `multimodel` 协议 | 真实生成可信度 | 中 |
| **P1** | 多后端 parity 自动化扩到 wasm 字符串子集 | 完整性 | 中 |
| **P1** | 6 端加内置脚手架（生成模板） | 扩展性 | 中 |
| **P2** | VM 热点再优化 / WASM 全量 | 性能 | 高 |
| **P2** | LSP 增强、pkg 远程注册表 | 生态 | 中 |

## 5. 结论

- **完整性**：脚本/工具/中等规模开发已闭环；缺口集中在非主流后端与数值边界。  
- **扩展性**：语法扩展成本高（多端同步）；库/包/示例扩展顺畅。  
- **性能**：默认 VM 一般；**native ftvm 已达可用工程速度**，应作为性能主叙事。  
