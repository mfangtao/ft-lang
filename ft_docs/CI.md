# FT CI Matrix · 跨平台持续集成（E1）

**Scope:** X1 #399 — CI 矩阵说明。**Live workflow：`.github/workflows/ci.yml`**
（每次 push 到 `main` 自动跑；PR 也触发）。参考样例 `ci/ci.yml` 保留作
历史模板，实际以 live 文件为准。

## 矩阵 · Matrix（live）

| Job | OS | 命令 |
|---|---|---|
| `acceptance` | `ubuntu-latest` | `python ft_bench/acceptance2.py` + `perf_gate.py` + `run_cookbook.py` + `run_golden.py` |
| `unit-windows` | `windows-latest` | `python ft_bench/acceptance2.py` |
| `unit-macos` | `macos-15-intel` | `python ft_bench/acceptance2.py` |
| `pages` | `ubuntu-latest` | 部署 `site/` + `ft_docs/` 到 GitHub Pages（仅 main push，需 `acceptance` 绿） |

三平台（Win/Linux/macOS）均跑同一硬门禁 `acceptance2`（含 unit、cookbook、
diff、fuzz、CLI 契约等全套）；Linux 额外跑 cookbook 与 golden 回归。

要点：

1. **纯标准库** — FT 解释器/编译器无第三方依赖，CI 只需 `actions/setup-python`。
2. **Node 用于 JS 后端差分** — 三个 unit/acceptance job 都装 Node 20。
3. **C 工具链可选** — `buildc/native` 相关测试自动跳过（无编译器时 skip，不算失败），
   与本机行为一致（见 `ft_docs/C_LIMITS.md`）。
4. **路径/CRLF** — Windows job 专测 `ft_tests/test_crlf_paths.py`；
   全平台跑同一套 `ft_tests`（1490+ 用例，collect 口径见 E9）。
5. **WASM 工具链不进 CI**（emcc/wasi-sdk 缺失时 `buildw` 出 JS 回退并打印
   blocker，见 `ft_docs/WASM.md`）。
6. **pages 竞态防护** — 上传前清本 run 旧 `github-pages` artifact、部署前
   轮询恰 1 个可见（见 workflow 内注释）。
7. **性能回归门（#420）** — `ft_bench/perf_gate.py` 在 acceptance job 单独一步
   跑 fib22 in-process 计时（本地限 200 ms / CI 限 400 ms，灾难级阈值，
   `FT_PERF_GATE_MS` 可覆盖）；同一门以 `ft_tests/test_perf_gate.py` 形式
   挂进三平台 acceptance2。阈值策略与测试见该文件 docstring。

## 样例 workflow（历史模板）

完整文件见 [`ci/ci.yml`](../ci/ci.yml)。它早于 live workflow，含
`unit` 三平台 matrix + `pkg` + `diff-fuzz` 拆分 job；live 版把三平台统一为
`acceptance2` 全门禁并加 `pages`，职责更简单。内嵌副本：

```yaml
name: ci
on:
  push:
    branches: [main]
  pull_request:

jobs:
  unit:
    strategy:
      fail-fast: false
      matrix:
        os: [windows-latest, ubuntu-latest, macos-latest]
        python-version: ["3.11"]
    runs-on: ${{ matrix.os }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
      - name: Unit suites (ft_tests)
        run: python -m pytest ft_tests -q
      - name: Cookbook 45
        run: python ft_bench/run_cookbook.py

  acceptance:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - uses: actions/setup-node@v4
        with:
          node-version: "20"
      - name: acceptance2 full gate
        run: python ft_bench/acceptance2.py

  pkg:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: pkg tests
        run: python -m pytest ft_tests/test_pkg.py -q

  diff-fuzz:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - uses: actions/setup-node@v4
        with:
          node-version: "20"
      - name: VM/JS differential
        run: python ft_bench/run_diff.py
      - name: Fuzz smoke
        run: python ft_bench/fuzz_small.py --seed 50 --n 200
```

## 本地等价命令 · Local equivalents

```bash
python -m pytest ft_tests -q              # unit matrix (all suites)
python ft_bench/acceptance2.py            # full acceptance gate
python ft_bench/run_cookbook.py           # Cookbook 45
python -m pytest ft_tests/test_pkg.py -q  # pkg
python ft_bench/run_diff.py               # differential
python ft_bench/fuzz_small.py --seed 50 --n 200
```

本机（Windows）验证状态见 `ft_docs/ACCEPTANCE_ECOSYSTEM.md` E1 行。

## 接入方门禁 · Adopter gates

上面是 FT 仓库自身的矩阵。**下游仓库**接入 FT 的最小 CI（`ft check` /
`fmt --check` / `gen` / `test`）与 pre-commit 片段见
[`docs/ADOPTION.md`](../docs/ADOPTION.md) 的 *Copy-paste starter kit*，
任务目录模板 [`examples/gentask/`](../examples/gentask/)。
