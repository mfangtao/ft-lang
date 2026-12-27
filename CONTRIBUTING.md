# Contributing to FT

感谢关注 FT。完整贡献清单（语言表面改动的六处分发点、PR checklist、测试与门禁要求）见：

**→ [ft_docs/CONTRIBUTING.md](ft_docs/CONTRIBUTING.md)**

## 快速开始

1. Fork 并 clone 本仓库，使用 Python 3（无需第三方依赖即可跑测试）。
2. 改代码前先读：
   - [ft_docs/SPEC.md](ft_docs/SPEC.md) — 语言规范
   - [ft_docs/AGENT_CARD.md](ft_docs/AGENT_CARD.md) — 给 LLM 的语法/陷阱卡
   - [ft_docs/BREAKING.md](ft_docs/BREAKING.md) — 什么算破坏性变更
3. 本地门禁（至少与改动相关的部分）：

   ```bash
   python -m ft check ft_examples/hello.ft
   python ft_bench/acceptance2.py
   # 可选全量
   python -m pytest -q
   ```

4. 提交信息建议：`fix: …` / `feat: …` / `docs: …`，说明动机与门禁数字。
5. 打开 Pull Request；CI（三平台 acceptance2 + perf gate）必须绿。

## 报告问题

- Bug / 功能 / 使用问题请用 [Issue 模板](https://github.com/mfangtao/ft-lang/issues/new/choose)。
- 安全问题请勿开公开 issue，见 [SECURITY.md](SECURITY.md)。

## 行为准则

参与即表示同意 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。
