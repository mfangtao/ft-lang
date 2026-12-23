# FT 破坏性变更政策（Breaking Change Policy）

版本号语义 · 什么算破坏 · 弃用流程 · 1.x 稳定性承诺
（`ft_docs/ROADMAP_ECOSYSTEM.md` X2 #410；贡献前先读 `ft_docs/CONTRIBUTING.md`）

## 版本号（SemVer 子集）

- 单一真源：`ft/version.py` 的 `__version__`；`ft --version`、LSP `serverInfo`
  读同一值。发布 = git tag `vX.Y.Z` → `.github/workflows/release.yml`
  构建 zipapp / portable / native demo → 自动 bump Scoop 与 Homebrew。
- **MAJOR** — 允许破坏性变更（见下表），且必须附迁移说明。
- **MINOR** — 仅向后兼容的新增：新语法、新内建、新 CLI 子命令或**可选**
  旗标、新诊断码、新 lint 规则（默认只报告）。
- **PATCH** — 仅向后兼容的修复：行为与既有文档/测试不符的 bug、性能、
  文档。

## 什么算破坏性变更

| 类别 | 例子 |
|---|---|
| 语法面 | 让**已发布且此前合法**的程序 parse 失败；改变既有构造的语义（`T`/`?`、`V`、粘连语句、`Rg` 范围） |
| 语义面 | 内建 / 运算符对既有输入改变结果或错误（floor div、`==` 类型严格、缺键抛错、`Or` null 语义） |
| 后端一致 | 任一后端（VM / JS / C / wasm / native）与**已文档化**的参考语义分叉 |
| CLI | 删除或重命名已发布命令 / 必选旗标；改变默认行为或退出码语义 |
| 诊断 | 删除既有诊断码（`E00x` / `W1xx` / `L0xx`）或改变其触发条件，使已发布 CI 门禁失效 |
| 包 | `ft.pkg` 清单或 `ft.lock` 格式不向后兼容 |
| 输出格式 | 被门禁逐字节依赖的格式变化：`O` 渲染、`JsonS`、`fmt --check` 规范形、生成协议的分数行 |

## 什么不算破坏性

- 新增内建 / 语法 / 可选参数 / 新诊断码——旧程序行为不变。
- 性能优化；错误**消息**文案改进（诊断码不变）。
- 让行为**更贴近已发布文档**的修复（以 SPEC / AGENT_CARD / 文档为准）。
- 新增 lint 规则：默认仅报告；`--fix` 不得改写程序语义。

## 弃用流程（先警示，后移除）

1. **MINOR** 版本引入替代物，旧形式标记弃用（诊断码、lint 提示或文档
   Deprecated 段，至少给一行迁移示例）。
2. CHANGELOG「Deprecated」列出：旧写法 → 新写法。
3. **下一个 MAJOR** 才可移除；移除时 CHANGELOG「Breaking」逐条给出
   before/after。
4. 任何破坏性变更必须齐备：SPEC / AGENT_CARD 同步 + 迁移说明 +
   `CONTRIBUTING` checklist 全绿（`python ft_bench/acceptance2.py`）。

## 1.x 稳定性承诺

**承诺保持**（1.x 内不移除、不改义）：

- 语言表面：`SPEC.md` 文法 + `AGENT_CARD.md` 面向生成器的约定。
- 已发布 CLI 命令与旗标：`run check fmt build buildc buildw buildx native
  nativevm gen test lint doc repl debug cover pkg doctor`。
- 生成协议输出：generate→lint→grade→repair 的分数行可解析。
- 三平台 CI 门禁标签（acceptance2 各 row 名）。

**不承诺**（可随时变）：

- 内部字节码布局、`ft disasm` 文本、VM 私有 Python API。
- 未文档化行为、性能绝对值（有 `ft_bench/perf_gate.py` 灾难级阈值守卫）。

## 关联

- 贡献 checklist：[`ft_docs/CONTRIBUTING.md`](CONTRIBUTING.md)
- **发布流程 runbook**：[`ft_docs/RELEASE_RUNBOOK.md`](RELEASE_RUNBOOK.md)
- 发布说明样例：[`ft_docs/RELEASE_1_4.md`](RELEASE_1_4.md) · workflow
  [`.github/workflows/release.yml`](../.github/workflows/release.yml)
- 生态验收 X2：[`ft_docs/ACCEPTANCE_ECOSYSTEM.md`](ACCEPTANCE_ECOSYSTEM.md)
