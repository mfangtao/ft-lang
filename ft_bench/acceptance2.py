"""Comprehensive acceptance runner for FT 1.2.

Covers every release gate: unit suites, cookbook (30), examples, toolchain
flags, gen_pipeline smoke, the 50-program differential runner, invariants,
and a quick fuzz (seed 50, n 200).

Usage:
    python ft_bench/acceptance2.py

Prints a PASS/FAIL table and exits 0 iff every row is PASS.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

# bundled node used by prior acceptance runs; fall back to PATH `node`
_NODE_CANDIDATES = [
    r"C:\Users\fangtao\AppData\Roaming\Xiaomi MiMo\resources\runtimes\win32-x64\node\node.exe",
    "node",
]
NODE = None
for _n in _NODE_CANDIDATES:
    try:
        r = subprocess.run([_n, "--version"], capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            NODE = _n
            break
    except Exception:
        continue


# (label, cmd, expect_in_stdout, expect_code)
# cmd is a full argv; use {PY} placeholder for the interpreter.
ROWS: list[tuple] = []


def add(label: str, cmd: list, expect=None, expect_code: int = 0):
    ROWS.append((label, cmd, expect, expect_code))


def add_fn(label: str, fn):
    ROWS.append((label, fn, None, 0))


# ---- unit suites ----------------------------------------------------------
for _mod in (
    "ft_tests.test_ft",
    "ft_tests.test_ft_extra",
    "ft_tests.test_stdlib",
    "ft_tests.test_ctrl",
    "ft_tests.test_return",
    "ft_tests.test_multi",
    "ft_tests.test_guard",
    "ft_tests.test_sc",
    "ft_tests.test_notes",
    "ft_tests.test_io_time",
    "ft_tests.test_toolchain",
    "ft_tests.test_lint_fix",
    "ft_tests.test_pipeline_lint",
    "ft_tests.test_fmt",
    "ft_tests.test_project",
    "ft_tests.test_crlf_paths",
    "ft_tests.test_l2_lang",
    "ft_tests.test_lsp",
    "ft_tests.test_repl",
    "ft_tests.test_result",
    "ft_tests.test_checker_v2",
    "ft_tests.test_vis",
    "ft_tests.test_concurrency",
    "ft_tests.test_pkg",
    "ft_tests.test_parse_maps",
    "ft_tests.test_floatbox",
    "ft_tests.test_semdec_j1",
    "ft_tests.test_ops_matrix",
    "ft_tests.test_stdlib_more",
    "ft_tests.test_errors_matrix",
    "ft_tests.test_parse_matrix",
    "ft_tests.test_backends_more",
    "ft_tests.test_wasm_min",
    "ft_tests.test_wasm_more",
    "ft_tests.test_wasm_parity",
    "ft_tests.test_native_vm",
    "ft_tests.test_cli_todo",
    "ft_tests.test_cli_inv",
    "ft_tests.test_cli_notes",
    "ft_tests.test_cli_logs",
    "ft_tests.test_cli_wc",
    "ft_tests.test_gentask",
    "ft_tests.test_json_store",
    "ft_tests.test_doc",
    "ft_tests.test_debug",
    "ft_tests.test_cover",
    "ft_tests.test_repair_prompt",
    "ft_tests.test_pipeline_n",
    "ft_tests.test_perf_gate",
    "ft_tests.test_vscode_ext",
    "ft_tests.test_vscode_lsp_client",
    "ft_tests.test_nvim_ext",
    "ft_tests.test_sublime_ext",
    "ft_tests.test_syntax_hl",
    "ft_tests.test_rename",
    "ft_tests.test_ftc_cache",
    "ft_tests.test_optimize",
    "ft_tests.test_deps",
    "ft_tests.test_conf",
    "ft_tests.test_props",
    "ft_tests.test_props_backends",
    "ft_tests.test_docs_card",
    "ft_tests.test_index",
    "ft_tests.test_changelog",
    "ft_tests.test_watch",
    "ft_tests.test_completion",
    "ft_tests.test_wc_head",
    "ft_tests.test_stdin",
    "ft_tests.test_readme_fresh",
):
    add(_mod.replace("ft_tests.", ""), [PY, "-m", _mod])

# ---- cookbook (30) --------------------------------------------------------
add("cookbook_30", [PY, str(ROOT / "ft_bench" / "run_cookbook.py")])

# ---- golden suite (30) ----------------------------------------------------
add("golden_30", [PY, str(ROOT / "ft_bench" / "run_golden.py")])
add("multimodel_30", [PY, str(ROOT / "ft_bench" / "multimodel" / "run_multimodel.py")])

# ---- examples -------------------------------------------------------------
add("hello", [PY, "-m", "ft", "run", "ft_examples/hello.ft"], expect=["hi"])
add("feat_demo", [PY, "-m", "ft", "run", "ft_examples/feat_demo.ft"],
    expect=["a=1 b=2", "-1", "3", "4"])

# ---- toolchain flags ------------------------------------------------------
add("check --json", [PY, "-m", "ft", "check", "--json", "ft_examples/fib.ft"],
    expect=["["])


def _fmt_check_smoke() -> None:
    """fmt --check must exit 0 on canonical source and 1 on dirty source."""
    with tempfile.TemporaryDirectory() as d:
        clean = Path(d) / "clean.ft"
        dirty = Path(d) / "dirty.ft"
        clean.write_text("F main() = O(1)\n", encoding="utf-8")
        dirty.write_text("F main(){O(1)}\n", encoding="utf-8")
        r1 = subprocess.run(
            [PY, "-m", "ft", "fmt", "--check", str(clean)],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        )
        if r1.returncode != 0:
            raise RuntimeError(f"clean file should pass fmt --check: {r1.stderr}")
        r2 = subprocess.run(
            [PY, "-m", "ft", "fmt", "--check", str(dirty)],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        )
        if r2.returncode != 1:
            raise RuntimeError(f"dirty file should fail fmt --check (got {r2.returncode})")


add_fn("fmt --check", _fmt_check_smoke)

# ---- gen_pipeline smoke ---------------------------------------------------
add("gen_pipeline", [PY, str(ROOT / "ft_bench" / "gen_pipeline.py"),
                     str(ROOT / "ft_examples" / "fib.ft")])


def _gen_cli_smoke() -> None:
    """ft gen: good file exits 0; bad file exits non-zero."""
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        good = Path(d) / "good.ft"
        good.write_text("F main() = O(1)\n", encoding="utf-8")
        r1 = subprocess.run(
            [PY, "-m", "ft", "gen", str(good)],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        )
        if r1.returncode != 0:
            raise RuntimeError(f"ft gen good should exit 0: {r1.stderr}")
        if "[gen] ok" not in r1.stdout:
            raise RuntimeError(f"ft gen good missing ok marker: {r1.stdout}")
        bad = Path(d) / "bad.ft"
        bad.write_text("F main(){O(nope)}\n", encoding="utf-8")
        r2 = subprocess.run(
            [PY, "-m", "ft", "gen", str(bad)],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        )
        if r2.returncode == 0:
            raise RuntimeError("ft gen bad should exit non-zero")


add_fn("ft gen", _gen_cli_smoke)


def _buildc_unknown_builtin() -> None:
    """ft buildc gate: every VM builtin is in the C runtime — unsupported set
    must be empty (gate itself stays armed for future builtins; see
    ft_tests.test_c_codegen.test_gate_rejects_missing_name)."""
    sys.path.insert(0, str(ROOT))
    from ft.codegen_c import find_unsupported_builtins
    from ft.parser import parse
    src = (
        'F main(){p="_acc_io.txt" Write(p,"x") O(Read(p)) O(Exist(p)) '
        'App(p,"y") O(Lines("a")) O(Pad("b",2)) Log("info","acc") O(Conf(p))'
        ' O(Wc("a b")) O(Head("a\\nb",1))}\n'
    )
    uns = find_unsupported_builtins(parse(src))
    if uns:
        raise RuntimeError(f"unsupported builtins should be empty: {uns}")
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "io.ft"
        f.write_text(src, encoding="utf-8")
        r = subprocess.run(
            [PY, "-m", "ft", "buildc", str(f)],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        )
        if r.returncode != 0:
            raise RuntimeError(f"buildc of file builtins must succeed: {r.stderr}")


add_fn("buildc unknown builtin", _buildc_unknown_builtin)

# ---- run_diff (52 differential programs on VM) ----------------------------
add("run_diff", [PY, str(ROOT / "ft_bench" / "run_diff.py")])

# ---- invariants + quick fuzz ---------------------------------------------
add("run_invariants", [PY, str(ROOT / "ft_bench" / "run_invariants.py")])
add("fuzz_small", [PY, str(ROOT / "ft_bench" / "fuzz_small.py"),
                   "--seed", "50", "--n", "200"])


# ---- executors ------------------------------------------------------------
def run_row(label: str, item) -> tuple[bool, str]:
    cmd_or_fn, expect, expect_code = item
    if callable(cmd_or_fn):
        try:
            cmd_or_fn()
            return True, ""
        except Exception as e:
            return False, f"{type(e).__name__}: {e}"
    try:
        r = subprocess.run(
            cmd_or_fn, cwd=str(ROOT), capture_output=True, text=True,
            encoding="utf-8", timeout=360,
        )
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    out = r.stdout or ""
    err = r.stderr or ""
    if r.returncode != expect_code:
        # keep a generous slice: CI annotations are the only place the full
        # traceback of a subprocess row ever surfaces
        return False, (err or out)[:4000]
    if expect:
        missing = [e for e in expect if e not in out]
        if missing:
            return False, f"missing {missing!r}; got {out[:200]!r}"
    return True, ""


def main() -> int:
    print(f"FT acceptance2  root={ROOT}  node={NODE or 'MISSING'}")
    print(f"{'RESULT':<6} {'LABEL':<22} DETAIL")
    print("-" * 72)
    results = []
    for label, cmd, expect, expect_code in ROWS:
        item = cmd if callable(cmd) else (cmd, expect, expect_code)
        # callable rows are stored as (fn, None, 0)
        if callable(cmd):
            item = (cmd, None, 0)
        else:
            item = (cmd, expect, expect_code)
        ok, detail = run_row(label, item)
        results.append((label, ok, detail))
        status = "PASS" if ok else "FAIL"
        print(f"{status:<6} {label:<22} {detail if not ok else ''}")
    n_ok = sum(1 for _, ok, _ in results if ok)
    n_fail = len(results) - n_ok
    print("-" * 72)
    summary = f"==== {n_ok} passed, {n_fail} failed, {len(results)} total ===="
    print(summary)
    return 1 if n_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
