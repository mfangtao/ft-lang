# FT 1.4.0 发布说明（生态级）

日期：2026-12-18 · 版本：`1.4.0`

## 一句话

FT 从「可开发工具语言」进入 **生态级通用语言**：包管理、LSP、真 WASM、FFI、并发、类型诊断、文档站、1000+ 测试。

## 门禁（可复跑）

```bash
python ft_bench/acceptance2.py    # 43/43
python ft_bench/run_cookbook.py   # 40/40
python ft_bench/run_golden.py     # 30/30
python ft_bench/run_diff.py       # 40/40
python -m ft_tests.test_wasm_min  # 真 .wasm
```

## 新能力

| 域 | 内容 |
|---|---|
| 包 | `ft pkg init/publish/install/list`、`ft.lock` |
| IDE | `ft lsp` 诊断/补全/跳转/悬停 · `ft repl` |
| 运行时 | `ft buildw` 真 wasm（freestanding）+ JS 回退 |
| 互操作 | `ccall`、`ft_embed/`、`FFI.md` |
| 并发 | `Go/Wait/Sleep/Chan/Put/Take/Par` |
| 质量 | E201/W201/E202、Result `Ok/Err` |
| 文档 | `site/docs.html` `api.html` `migrate.html` |

## 记分卡

E1–E10 **✅ 10 / ⚠️ 0**（见 `ft_docs/ACCEPTANCE_ECOSYSTEM.md`）

## 已知边界

见 `ft_docs/LIMITS.md`（如 `JsonP("2.0")` 显示、C 子集 builtin）。

## 安装/试用

```bash
python -m ft new demo && cd demo
python -m ft run main.ft
python -m ft doctor
```
