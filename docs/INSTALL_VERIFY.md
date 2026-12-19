# 安装路径实测（v1.4.6 · Windows）

日期：2026-12-19 · 平台：Windows（本机）

## 资产

| 资产 | URL | 实测 |
|---|---|---|
| `ft.pyz` | [v1.4.6 / ft.pyz](https://github.com/mfangtao/ft-lang/releases/download/v1.4.6/ft.pyz) | **PASS** |
| `ft-portable.zip` | [v1.4.6 / ft-portable.zip](https://github.com/mfangtao/ft-lang/releases/download/v1.4.6/ft-portable.zip) | 见下 |
| `ftvm-fib-demo.exe` | 同 Release | CI 构建时已冒烟 |

## ft.pyz（zipapp）

```text
$ python ft.pyz run hello.ft
hi
$ python ft.pyz check hello.ft
ok
```

依赖：仅 Python 3.11+。无需 clone 完整仓库即可运行。

## Scoop / Homebrew

- Windows：`scoop bucket add ft https://github.com/mfangtao/ft-scoop` → `scoop install ft-lang`
- macOS：`brew tap mfangtao/ft` → `brew install ft-lang`

两者在发版时由 `release.yml` → `bump-taps` 自动改 version + SHA256。

## 结论

Release 资产可直接用于安装；与文档中的命令一致。建议团队落地顺序：

1. `scoop install ft-lang` / `brew install ft-lang` 或直接 `ft.pyz`
2. `python -m ft doctor` / `ft --help`
3. 跟 [ADOPTION.md](ADOPTION.md) 流水线接入
