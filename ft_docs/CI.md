# FT CI Matrix · 跨平台持续集成（E1）

**Scope:** X1 #399 — CI 矩阵说明 + 样例 workflow。样例文件：`ci/ci.yml`
（未接入 GitHub 仓库时仅作参考；推送到 GitHub 后可复制为
`.github/workflows/ci.yml` 启用）。

## 矩阵 · Matrix

| Job | OS | Python | 命令 |
|---|---|---|---|
| `unit-win` | `windows-latest` | 3.11 | `python -m pytest ft_tests -q` |
| `unit-linux` | `ubuntu-latest` | 3.11 | `python -m pytest ft_tests -q` |
| `unit-macos` | `macos-latest` | 3.11 | `python -m pytest ft_tests -q` |
| `acceptance` | `ubuntu-latest` | 3.11 | `python ft_bench/acceptance2.py`（含 unit、acceptance2 全套） |
| `cookbook` | `ubuntu-latest` | 3.11 | `python ft_bench/run_cookbook.py`（cookbook 42/42） |
| `pkg` | `ubuntu-latest` | 3.11 | `python -m pytest ft_tests/test_pkg.py -q` |
| `diff-fuzz` | `ubuntu-latest` | 3.11 | `python ft_bench/run_diff.py` + `python ft_bench/fuzz_small.py --seed 50 --n 50` |

要点：

1. **纯标准库** — FT 解释器/编译器无第三方依赖，CI 只需 `actions/setup-python`。
2. **Node 用于 JS 后端差分** — `diff-fuzz` 安装 Node 20；其余 job 不需要。
3. **C 工具链可选** — `buildc/native` 相关测试自动跳过（无编译器时 skip，不算失败），
   与本机行为一致（见 `ft_docs/C_LIMITS.md`）。
4. **路径/CRLF** — Windows job 专测 `ft_tests/test_crlf_paths.py`；
   全平台跑同一套 `ft_tests`（655+ 用例，collect 口径见 E9）。
5. **WASM 工具链不进 CI**（emcc/wasi-sdk 缺失时 `buildw` 出 JS 回退并打印
   blocker，见 `ft_docs/WASM.md`）。

## 样例 workflow

完整文件见 [`ci/ci.yml`](../ci/ci.yml)。内嵌副本：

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
      - name: Cookbook 42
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
        run: python ft_bench/fuzz_small.py --seed 50 --n 50
```

## 本地等价命令 · Local equivalents

```bash
python -m pytest ft_tests -q              # unit matrix (all suites)
python ft_bench/acceptance2.py            # full acceptance gate
python ft_bench/run_cookbook.py           # cookbook 42
python -m pytest ft_tests/test_pkg.py -q  # pkg
python ft_bench/run_diff.py               # differential
python ft_bench/fuzz_small.py --seed 50 --n 50
```

本机（Windows）验证状态见 `ft_docs/ACCEPTANCE_ECOSYSTEM.md` E1 行。

## 接入方门禁 · Adopter gates

上面是 FT 仓库自身的矩阵。**下游仓库**接入 FT 的最小 CI（`ft check` /
`fmt --check` / `gen` / `test`）与 pre-commit 片段见
[`docs/ADOPTION.md`](../docs/ADOPTION.md) 的 *Copy-paste starter kit*，
任务目录模板 [`examples/gentask/`](../examples/gentask/)。
