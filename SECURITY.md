# Security Policy

## Reporting a vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Prefer one of:

1. **GitHub Security Advisories**（仓库 → Security → Report a vulnerability）
2. 若不便使用 Advisory：通过仓库 maintainer 的 GitHub profile 联系方式私下说明

请包含：影响版本、复现步骤、预期/实际行为、潜在影响。维护者会在合理时间内确认并协调修复与披露。

## Scope

- FT 运行时（VM / JS / C / native ftvm / wasm 子集）
- 工具链 CLI（`ft run/build/check/...`）与发布产物（`ft.pyz`、Scoop/Homebrew tap）
- 生成流水线脚本中**不应**被提交的密钥处理方式

## Secrets & local config

- API key 等机密**只**放在本机 `.env.secrets` / 环境变量；该文件已 gitignore，**禁止**提交到仓库或贴进 issue/PR/聊天记录。
- 报告问题时请脱敏：截掉 token、`.env*`、私有模型 endpoint 凭据。

## Supported versions

以 [latest release](https://github.com/mfangtao/ft-lang/releases) 与 `main` 分支最新提交为准；1.x 遵循 [ft_docs/BREAKING.md](ft_docs/BREAKING.md) 的稳定性承诺。
