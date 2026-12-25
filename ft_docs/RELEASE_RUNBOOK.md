# FT 发布流程 Runbook（#437）

**Scope:** ROADMAP_ECOSYSTEM X5 #437 — 发布流程 runbook（文档）。
**读者:** 维护者 / 发版值班人。
**关联:** [`BREAKING.md`](BREAKING.md)（版本语义与破坏面）· [`CONTRIBUTING.md`](CONTRIBUTING.md)
（PR checklist）· [`.github/workflows/release.yml`](../.github/workflows/release.yml) ·
[`.github/workflows/bump-taps.yml`](../.github/workflows/bump-taps.yml) ·
[`scripts/bump_taps.py`](../scripts/bump_taps.py)

发布 = **推一个 `vX.Y.Z` tag**。`release.yml` 构建三份资产并挂 GitHub Release，
随后 `workflow_call` 直接跑 `bump-taps` 更新 Scoop / Homebrew（不依赖
`release: published` webhook——默认 `GITHUB_TOKEN` 发的 release 不触发该事件）。

---

## 0. 前置条件（一次性）

| 项 | 要求 |
|---|---|
| 版本真源 | 只改 [`ft/version.py`](../ft/version.py) 的 `__version__`（`ft --version` / LSP 同源） |
| Secrets | repo secret **`TAP_TOKEN`**：fine-grained PAT，对 `mfangtao/ft-scoop` + `mfangtao/homebrew-ft` 的 Contents: Read and write。缺省时 bump-taps **警告并跳过**（不 fail），可事后本地补 bump |
| 本地门禁 | Python 3.11+；`python ft_bench/acceptance2.py` 全绿（CI 三平台同门禁） |
| 破坏性变更 | 按 [`BREAKING.md`](BREAKING.md)：MINOR/PATCH 不得含破坏面；破坏必须走弃用→下一 MAJOR |

---

## 1. 发版前清单（Pre-flight）

在 `main` 上、**打 tag 之前**完成：

1. **CHANGELOG**
   - 把 `## Unreleased`（或未归档条目）收成 `## X.Y.Z — YYYY-MM-DD (主题)`；
   - 与本轮交付一致（工具链 / 语言面 / 修复 / 文档），勿写空话。
   - 起草可用 `python -m ft changelog --from-git [TAG..HEAD]`（按 conventional 提交自动分组出 Markdown 草稿，`--release X --date D`）；
   - 改完用 `python -m ft changelog --check` 自检：顶部版本必须等于 `ft/version.py`、无重复版本、条目非空、顶部带日期（不满足 exit 1）。
2. **版本号**
   ```powershell
   # 编辑 ft/version.py
   __version__ = "X.Y.Z"
   ```
   - **MAJOR/MINOR/PATCH** 语义见 `BREAKING.md` §版本号。
   - 破坏性变更 → 必须是 MAJOR，且迁移说明齐（SPEC / AGENT_CARD / CHANGELOG Breaking）。
3. **硬门禁本地过一遍**
   ```bash
   python ft_bench/acceptance2.py     # 必须 PASS（三平台 CI 同一入口）
   python ft_bench/run_cookbook.py    # 可选：cookbook 全绿
   python ft_bench/build_dist.py      # 可选：本地预演 zipapp
   python ft_bench/build_portable.py  # 可选：本地预演 portable
   ```
4. **README / 安装链接（若版本号出现在徽章或 download URL）**
   - `README.md` / `README.en.md` 的 `version-…` 徽章、`releases/download/v…` 链接；
   - `docs/INSTALL_VERIFY.md` 可在发版后补实测，非阻塞。
5. **PR / commit**
   - 走 `CONTRIBUTING.md` checklist（含 CHANGELOG、acceptance2、BREAKING 判断）；
   - push `main` → 等 **CI（`ci.yml`）conclusion = success** 再打 tag。

---

## 2. 打 tag 并发布

```bash
# 确认 HEAD = origin/main 且 CI 绿
git status
git pull origin main

git tag -a vX.Y.Z -m "ft vX.Y.Z"
git push origin vX.Y.Z
```

触发：`.github/workflows/release.yml`（`on.push.tags: v*`，亦可 `workflow_dispatch`）。

### 流水线结构

| Job | Runner | 产物 / 动作 |
|---|---|---|
| `build-portable` | ubuntu | `build_dist.py` → `ft.pyz`；`build_portable.py` → `ft-portable.zip` |
| `build-native-demo` | windows | `python -m ft buildx ft_examples/fib.ft` → `ftvm-fib-demo.exe`（冒烟输出须含 `55` 与 `6765`） |
| `release` | ubuntu | 拼 `release_body.md`（native VM 说明 + `NATIVE_VM.md`）→ `softprops/action-gh-release` 挂三资产 + `generate_release_notes` |
| `bump-taps` | ubuntu | `workflow_call` [`bump-taps.yml`](../.github/workflows/bump-taps.yml)：`scripts/bump_taps.py vX.Y.Z` 改两 tap 的 version+SHA256 并 push |

监视：

```bash
gh run list --repo mfangtao/ft-lang --limit 5
gh run watch <release-run-id> --repo mfangtao/ft-lang --exit-status
```

**判定：`conclusion == success` 才算发布成功。** 失败则
`gh run view <id> --repo mfangtao/ft-lang --log-failed` 定位 job 后本地修复 →
重新推 tag（或删错 tag 后再推；已发布 Release 资产勿在无人值守时强推覆盖）。

---

## 3. 发布后验证（Post-flight）

### 3.1 GitHub Release 资产

| 资产 | 检查 |
|---|---|
| `ft.pyz` | `python ft.pyz --version` → `X.Y.Z`；`python ft.pyz run ft_examples/hello.ft` |
| `ft-portable.zip` | 解压后 `bin/ft.cmd` / `bin/ft.sh` 或 README 指引可跑 |
| `ftvm-fib-demo.exe` | 运行输出含 fib(10)=55、fib(20)=6765 |

直链形态：
`https://github.com/mfangtao/ft-lang/releases/download/vX.Y.Z/ft.pyz`

### 3.2 Scoop / Homebrew taps

- workflow 日志：`Bumping taps to ft-lang X.Y.Z`，随后 `ft-scoop` / `homebrew-ft` 各有新 commit。
- 缺 `TAP_TOKEN` 时日志有 `::warning title=TAP_TOKEN missing::`，**本步跳过**。补救：
  ```bash
  # 本地具备两 tap 克隆与写权限时
  python scripts/bump_taps.py vX.Y.Z --scoop-dir ../ft-scoop --brew-dir ../homebrew-ft
  git -C ../ft-scoop push
  git -C ../homebrew-ft push
  ```
  或在 Actions 手动 `workflow_dispatch` bump-taps（填 `version=X.Y.Z`）。
- 安装冒烟（可选）：`scoop update ft-lang` / `brew update && brew upgrade ft-lang` → `ft --version`。

### 3.3 文档与记分（按需）

- 发布说明长文（可选）：仿 [`RELEASE_1_4.md`](RELEASE_1_4.md) 落 `ft_docs/RELEASE_X_Y.md`（门禁数字 + 新能力表 + 安装）。
- 更新 `docs/INSTALL_VERIFY.md` 实测表（非阻塞）。
- 若动了公开承诺面，回看 `BREAKING.md`「1.x 稳定性承诺」与 `ACCEPTANCE_ECOSYSTEM.md`。

---

## 4. 失败模式速查

| 症状 | 处置 |
|---|---|
| CI（push main）红 | **禁止打 tag**。本地修 → 再 push → watch 到 success。 |
| `build-native-demo` 断言失败 | 检查 fib 输出 / MSVC 环境；本地 `python -m ft buildx ft_examples/fib.ft -o t.exe` 复现。 |
| Release 无资产 | 看 `build-portable` artifact 是否 `if-no-files-found: error`；检查 `ft/dist/`、`dist/` 产物路径。 |
| bump-taps 警告 skip | 补 `TAP_TOKEN` 后 re-run，或本地 `bump_taps.py`（§3.2）。 |
| bump-taps 报 `uncommitted changes left` | 脚本未干净应用；在干净 tap 工作区重跑，勿手改半成品后 push。 |
| tag 打错版本 | **尚未**生成 Release：`git push origin :refs/tags/vX.Y.Z` 删远端 tag，修正后重打。**已**生成 Release：走 BREAKING 弃用/补丁流程发下一 PATCH，不重写历史 tag。 |
| 需要重跑流水线 | Actions → Release → Re-run；`workflow_dispatch` 可无 tag 触发构建（bump-taps 回落到 latest release）。 |

---

## 5. 与门禁 / 版本政策的关系

- **acceptance2** 是发布硬门禁（`CONTRIBUTING` checklist + CI 三平台 + 本 runbook §1.3）。
- **perf gate**（`ft_bench/perf_gate.py`）在 ubuntu acceptance job 单独一步；阈值灾难级，红则先修性能回归再发版。
- **破坏面**一律 `BREAKING.md`；本 runbook 不替代其弃用流程。
- **不承诺**字节码布局 / 私有 API / 性能绝对值（见 BREAKING「1.x 稳定性承诺」）。

---

## 6. 最小命令备忘

```bash
# pre
python ft_bench/acceptance2.py

# release
# 1) bump ft/version.py + CHANGELOG section + commit + push + CI green
git tag -a vX.Y.Z -m "ft vX.Y.Z"
git push origin vX.Y.Z

# watch
gh run list --repo mfangtao/ft-lang --limit 5
gh run watch <run-id> --repo mfangtao/ft-lang --exit-status
```

发布说明样例：[`RELEASE_1_4.md`](RELEASE_1_4.md) · 安装实测：[`../docs/INSTALL_VERIFY.md`](../docs/INSTALL_VERIFY.md)。
