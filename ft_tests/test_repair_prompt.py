"""Tests for the repair-turn evidence upgrade in pipeline_fix.

N=20 diagnosis showed t19/t20 logic failures (branch polarity, duplicate
emission) are invisible to lint; the repair prompt must therefore carry a
line-level diff and a named failure-mode checklist. Offline only: no API.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIPELINE = ROOT / "ft_bench" / "multimodel" / "pipeline_fix.py"


def _load_pipeline():
    spec = importlib.util.spec_from_file_location("pipeline_fix_rp", PIPELINE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---- line_diff ---------------------------------------------------------------

def test_line_diff_reports_mismatch_only():
    mod = _load_pipeline()
    d = mod.line_diff("a\nb\nc", "a\nX\nc")
    assert d == "L2: expected='b' got='X'"


def test_line_diff_missing_lines():
    mod = _load_pipeline()
    d = mod.line_diff("a\nb", "a")
    assert d == "L2: expected='b' got='<missing>'"


def test_line_diff_truncates():
    mod = _load_pipeline()
    exp = "\n".join(f"e{i}" for i in range(30))
    got = "\n".join(f"g{i}" for i in range(30))
    d = mod.line_diff(exp, got)
    assert d.count("\n") == 12  # 12 mismatches + truncation marker line
    assert "(diff truncated)" in d


def test_line_diff_identical_is_empty():
    mod = _load_pipeline()
    assert mod.line_diff("x\ny", "x\ny") == ""


# ---- repair_user_message -----------------------------------------------------

def _task_row():
    t = {
        "id": "t19_cal",
        "prompt": "print leap years",
        "expected": "leap_1900:false\nleap_2000:true",
    }
    row = {
        "error": "stdout mismatch (1/2 lines match)",
        "diff": "L1: expected='leap_1900:false' got='leap_1900:true'",
    }
    src = 'F main(){O("leap_1900:true")}'
    return t, src, row


def test_repair_message_carries_diff_and_checklist():
    mod = _load_pipeline()
    t, src, row = _task_row()
    msg = mod.repair_user_message(t, src, row)
    assert "## Line diff (expected vs got)" in msg
    assert "L1: expected='leap_1900:false' got='leap_1900:true'" in msg
    assert "Step 1 — diagnose" in msg
    assert "AT MOST ONCE" in msg
    assert "leap_1900" in msg          # checklist names the diagnosed case
    assert src in msg
    assert t["expected"] in msg
    assert msg.rstrip().endswith("one fenced block.")


def test_repair_message_shows_actual_stdout():
    mod = _load_pipeline()
    t, src, row = _task_row()
    row["out"] = "leap_1900:true\nleap_2000:true"
    msg = mod.repair_user_message(t, src, row)
    assert "## What your program actually printed" in msg
    assert "leap_1900:true" in msg


def test_repair_message_without_diff_still_valid():
    mod = _load_pipeline()
    t = {"id": "x", "prompt": "p", "expected": "1"}
    msg = mod.repair_user_message(t, "F main(){O(1)}",
                                  {"error": "stdout mismatch (0/1 lines match)"})
    assert "## Line diff" not in msg
    assert "## What your program actually printed" not in msg
    assert "How to fix" in msg


# ---- pass-2 stuck / counter-evidence -----------------------------------------

def test_stuck_flag_appends_counter_evidence():
    mod = _load_pipeline()
    t, src, row = _task_row()
    row["out"] = "leap_1900:true\nleap_2000:true"
    msg = mod.repair_user_message(t, src, row, stuck=True)
    assert "## Counter-evidence" in msg
    assert "IDENTICAL" in msg
    assert "operand by operand" in msg
    assert "arithmetic from your source wins" in msg
    # still carries the pass-1 evidence blocks
    assert "## Line diff (expected vs got)" in msg
    assert "Step 1 — diagnose" in msg


def test_default_message_has_no_counter_evidence():
    mod = _load_pipeline()
    t, src, row = _task_row()
    msg = mod.repair_user_message(t, src, row)          # stuck defaults False
    msg2 = mod.repair_user_message(t, src, row, stuck=False)
    assert "## Counter-evidence" not in msg
    assert "## Counter-evidence" not in msg2


def test_counter_evidence_position_before_checklist():
    mod = _load_pipeline()
    t, src, row = _task_row()
    msg = mod.repair_user_message(t, src, row, stuck=True)
    i_counter = msg.index("## Counter-evidence")
    i_checklist = msg.index("## How to fix")
    assert i_counter < i_checklist
    assert i_counter > msg.index("## Line diff")


# ---- extract_ft_repair (diagnosis-first replies may have snippet fences) -----

def test_extract_ft_repair_prefers_main_block():
    mod = _load_pipeline()
    raw = ("Diagnosis: the branch arm is swapped.\n"
           "```\nT isleap(1900){O(\"x\")}\n```\n"
           "Fixed:\n```ft\nF isleap(y)=y%4==0\nF main(){O(1)}\n```\n")
    out = mod.extract_ft_repair(raw)
    assert "F main" in out
    assert out.startswith("F isleap")


def test_extract_ft_repair_longest_when_no_main():
    mod = _load_pipeline()
    raw = "```\nshort\n```\nprose\n```ft\nmuch longer block here\n```\n"
    assert mod.extract_ft_repair(raw).strip() == "much longer block here"


def test_extract_ft_repair_fallback_single_fence():
    mod = _load_pipeline()
    raw = "```ft\nF main(){O(1)}\n```"
    assert mod.extract_ft_repair(raw).strip() == "F main(){O(1)}"


# ---- grade rows carry diff ---------------------------------------------------

def test_grade_ft_dir_row_has_diff(tmp_path):
    mod = _load_pipeline()
    tdir = tmp_path / "t_one"
    tdir.mkdir()
    (tdir / "prompt.md").write_text("print 1", encoding="utf-8")
    (tdir / "expected.txt").write_text("1\n", encoding="utf-8")
    sol = tmp_path / "sol"
    sol.mkdir()
    (sol / "t_one.ft").write_text('F main(){O("wrong")}\n', encoding="utf-8")

    out = tmp_path / "results.json"
    g = mod.grade_ft_dir(sol, [{
        "id": "t_one", "prompt": "print 1", "expected": "1\n", "tdir": tdir,
    }], out)
    row = g["rows"][0]
    assert row["ok"] is False
    assert "expected='1'" in row["diff"]
    assert "got='wrong'" in row["diff"]

    # ok rows carry an empty diff
    (sol / "t_one.ft").write_text('F main(){O("1")}\n', encoding="utf-8")
    g2 = mod.grade_ft_dir(sol, [{
        "id": "t_one", "prompt": "print 1", "expected": "1\n", "tdir": tdir,
    }], out)
    assert g2["rows"][0]["ok"] is True
    assert g2["rows"][0]["diff"] == ""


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
