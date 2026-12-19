"""Tests for the lint stage in the generate→lint→grade→repair pipeline.

Covers `lint_dir` (frozen raw + linted copy + report), the pipeline order
(lint gate before grade/repair, no API needed when lint alone fixes a task),
and lint of repair output. All offline: no vendor dir in the repo is touched
(`--out-root` keeps artifacts in a temp dir) and the repair test stubs
`api_chat`.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
PIPELINE = ROOT / "ft_bench" / "multimodel" / "pipeline_fix.py"


def _load_pipeline():
    spec = importlib.util.spec_from_file_location("pipeline_fix_under_test", PIPELINE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_tasks(root: Path) -> None:
    t = root / "t_print"
    t.mkdir(parents=True)
    (t / "prompt.md").write_text("print 1", encoding="utf-8")
    (t / "expected.txt").write_text("1\n", encoding="utf-8")
    t2 = root / "t_loop"
    t2.mkdir(parents=True)
    (t2 / "prompt.md").write_text("say hi", encoding="utf-8")
    (t2 / "expected.txt").write_text("hi\n", encoding="utf-8")


# raw first-pass sources that only pass after `lint --fix`
RAW_SOLUTIONS = {
    "t_print.ft": "```ft\nF main(){Print(1)}\n```\n",          # L004 + L007
    "t_loop.ft": 'F main(){\n  V i in Rg(1){\n    O("hi")\n  }\n}\n',  # L005
}


# ---- lint_dir ---------------------------------------------------------------

def test_lint_dir_writes_copy_and_stats(tmp_path):
    mod = _load_pipeline()
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    (src / "a.ft").write_text("F main(){Print(1)}\n", encoding="utf-8")
    (src / "b.ft").write_text("F main(){O(1)}\n", encoding="utf-8")
    stats = mod.lint_dir(src, dst, tmp_path / "lint_report.json")
    # raw frozen
    assert (src / "a.ft").read_text(encoding="utf-8") == "F main(){Print(1)}\n"
    # linted copy
    assert (dst / "a.ft").read_text(encoding="utf-8") == "F main(){O(1)}\n"
    assert (dst / "b.ft").read_text(encoding="utf-8") == "F main(){O(1)}\n"
    assert stats == {"a": {"rules": ["L007"], "n_fixes": 1}}
    rep = json.loads((tmp_path / "lint_report.json").read_text(encoding="utf-8"))
    assert rep == stats


def test_lint_dir_missing_src(tmp_path):
    mod = _load_pipeline()
    src = tmp_path / "empty"
    src.mkdir()
    stats = mod.lint_dir(src, tmp_path / "dst")
    assert stats == {}
    assert (tmp_path / "dst").is_dir()


# ---- pipeline order: lint gate before grade/repair --------------------------

def test_pipeline_lint_before_grade(tmp_path):
    """Lint turns 0/2 raw into 2/2 gate; nothing left for repair (no API call)."""
    tasks = tmp_path / "tasks"
    _make_tasks(tasks)
    out_root = tmp_path / "vendors"
    vendor = "v_lint"
    sol = out_root / vendor / "solutions"
    sol.mkdir(parents=True)
    for name, text in RAW_SOLUTIONS.items():
        (sol / name).write_text(text, encoding="utf-8")

    env = os.environ.copy()
    env["DEEPSEEK_API_KEY"] = "dummy-key-never-used"
    r = subprocess.run(
        [PY, str(PIPELINE),
         "--vendor", vendor, "--model", "no-api",
         "--tasks-root", str(tasks),
         "--skip-generate", "--max-repairs", "1",
         "--out-root", str(out_root)],
        cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", env=env,
    )
    assert r.returncode == 0, r.stdout + r.stderr

    vdir = out_root / vendor
    summary = json.loads((vdir / "pipeline_summary.json").read_text(encoding="utf-8"))
    assert summary["lint_stage"] == "on"
    assert summary["first"] == {"ok": 0, "total": 2}   # frozen raw: honest model signal
    assert summary["lint"] == {"ok": 2, "total": 2}    # lint gate
    assert summary["repair"] == {"ok": 2, "total": 2}
    assert set(summary["lint_fixes"]) == {"t_print", "t_loop"}
    assert "L004" in summary["lint_fixes"]["t_print"]["rules"]
    assert "L007" in summary["lint_fixes"]["t_print"]["rules"]
    assert "L005" in summary["lint_fixes"]["t_loop"]["rules"]

    # frozen raw untouched
    assert (sol / "t_print.ft").read_text(encoding="utf-8").startswith("```")
    # linted copies are clean
    linted = (vdir / "solutions_lint" / "t_print.ft").read_text(encoding="utf-8")
    assert "Print(" not in linted and not linted.startswith("```")
    # repair dir seeded from linted
    fix = (vdir / "solutions_fix" / "t_loop.ft").read_text(encoding="utf-8")
    assert "V i in" not in fix
    assert (vdir / "results_lint.json").exists()
    assert (vdir / "lint_report.json").exists()
    assert "| 0/2 | 2/2 | 2/2 |" in r.stdout


def test_pipeline_no_lint_flag(tmp_path):
    """--no-lint restores the old order: no solutions_lint/ or lint_report.json."""
    tasks = tmp_path / "tasks"
    _make_tasks(tasks)
    out_root = tmp_path / "vendors"
    vendor = "v_nolint"
    sol = out_root / vendor / "solutions"
    sol.mkdir(parents=True)
    (sol / "t_print.ft").write_text("F main(){O(1)}\n", encoding="utf-8")
    (sol / "t_loop.ft").write_text('F main(){O("hi")}\n', encoding="utf-8")

    env = os.environ.copy()
    env["DEEPSEEK_API_KEY"] = "dummy-key-never-used"
    r = subprocess.run(
        [PY, str(PIPELINE),
         "--vendor", vendor, "--model", "no-api",
         "--tasks-root", str(tasks),
         "--skip-generate", "--max-repairs", "1",
         "--no-lint", "--out-root", str(out_root)],
        cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", env=env,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    vdir = out_root / vendor
    summary = json.loads((vdir / "pipeline_summary.json").read_text(encoding="utf-8"))
    assert summary["lint_stage"] == "off"
    assert summary["first"] == summary["lint"] == {"ok": 2, "total": 2}
    assert summary["repair"] == {"ok": 2, "total": 2}
    assert not (vdir / "solutions_lint").exists()
    assert not (vdir / "lint_report.json").exists()


# ---- repair output is linted before the next grade --------------------------

def test_pipeline_lints_repair_output(tmp_path):
    """Repair draft that again needs lint is canonicalized before re-grade."""
    mod = _load_pipeline()
    tasks = tmp_path / "tasks"
    t = tasks / "t_one"
    t.mkdir(parents=True)
    (t / "prompt.md").write_text("print 1", encoding="utf-8")
    (t / "expected.txt").write_text("1\n", encoding="utf-8")

    out_root = tmp_path / "vendors"
    vendor = "v_rep"
    sol = out_root / vendor / "solutions"
    sol.mkdir(parents=True)
    # fails raw and after lint (wrong value, no lint rule applies)
    (sol / "t_one.ft").write_text('F main(){O("wrong")}\n', encoding="utf-8")

    calls: list[str] = []
    real_api_chat = mod.api_chat

    def fake_api_chat(api_key, model, user, temperature=0.2, system=None):
        calls.append(user)
        # repair draft: fenced + `V i in` + `Print(` — needs lint again
        return "```ft\nF main(){\n  V i in Rg(1){\n    Print(1)\n  }\n}\n```"

    mod.api_chat = fake_api_chat
    old_argv = sys.argv
    old_key = os.environ.get("DEEPSEEK_API_KEY")
    try:
        os.environ["DEEPSEEK_API_KEY"] = "dummy-key-never-used"
        sys.argv = [
            "pipeline_fix.py",
            "--vendor", vendor, "--model", "stub-model",
            "--tasks-root", str(tasks),
            "--skip-generate", "--max-repairs", "2",
            "--out-root", str(out_root),
        ]
        rc = mod.main()
    finally:
        sys.argv = old_argv
        mod.api_chat = real_api_chat
        if old_key is None:
            os.environ.pop("DEEPSEEK_API_KEY", None)
        else:
            os.environ["DEEPSEEK_API_KEY"] = old_key

    assert rc == 0
    assert len(calls) == 1  # exactly one repair turn, then lint fixed it

    vdir = out_root / vendor
    fixed = (vdir / "solutions_fix" / "t_one.ft").read_text(encoding="utf-8")
    assert "Print(" not in fixed
    assert "V i in" not in fixed
    assert "O(1)" in fixed

    summary = json.loads((vdir / "pipeline_summary.json").read_text(encoding="utf-8"))
    assert summary["lint_stage"] == "on"
    assert summary["first"] == {"ok": 0, "total": 1}
    assert summary["lint"] == {"ok": 0, "total": 1}    # raw lint does not fix a wrong value
    assert summary["repair"] == {"ok": 1, "total": 1}
    assert "L005" in summary["lint_fixes"]["t_one"]["rules"]
    assert "L007" in summary["lint_fixes"]["t_one"]["rules"]


if __name__ == "__main__":
    import tempfile

    sys.path.insert(0, str(ROOT))
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            if fn.__code__.co_argcount:
                with tempfile.TemporaryDirectory() as td:
                    fn(Path(td))
            else:
                fn()
            print("OK", name)
    print("all passed")
