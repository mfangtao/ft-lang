"""Tests for the N-sample end-to-end pipeline driver (pipeline_n).

Offline only: aggregate math + solution seeding, no API.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "ft_bench" / "multimodel" / "pipeline_n.py"


def _load():
    spec = importlib.util.spec_from_file_location("pipeline_n_t", DRIVER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _summary(first: int, lint: int, repair: int,
             first_fails=(), lint_fails=(), repair_fails=(),
             tasks=("tA", "tB", "tC")) -> dict:
    return {
        "model": "m", "max_repairs": 2, "lint_stage": "on",
        "first": {"ok": first, "total": len(tasks)},
        "lint": {"ok": lint, "total": len(tasks)},
        "repair": {"ok": repair, "total": len(tasks)},
        "first_fails": list(first_fails),
        "lint_fails": list(lint_fails),
        "repair_fails": list(repair_fails),
        "_all_tasks": list(tasks),
    }


def test_aggregate_empty():
    mod = _load()
    assert mod.aggregate([]) == {"n_samples": 0}


def test_aggregate_stage_means_and_deltas():
    mod = _load()
    s1 = _summary(24, 26, 29)
    s2 = _summary(26, 27, 30)
    agg = mod.aggregate([s1, s2])
    assert agg["n_samples"] == 2
    assert agg["stages"]["first"]["mean"] == 25.0
    assert agg["stages"]["lint"]["mean"] == 26.5
    assert agg["stages"]["repair"]["mean"] == 29.5
    assert agg["stages"]["first"]["min"] == 24
    assert agg["stages"]["repair"]["max"] == 30
    assert agg["deltas"]["lint_minus_first"] == 1.5
    assert agg["deltas"]["repair_minus_lint"] == 3.0
    assert agg["deltas"]["repair_minus_first"] == 4.5


def test_aggregate_per_task_pass_counts():
    mod = _load()
    s1 = _summary(2, 3, 3, first_fails=["tA", "tB"], lint_fails=["tA"],
                  repair_fails=[])
    s2 = _summary(3, 3, 3)
    agg = mod.aggregate([s1, s2])
    assert agg["per_task"]["tA"] == {"first": 1, "lint": 1, "repair": 2}
    assert agg["per_task"]["tB"] == {"first": 1, "lint": 2, "repair": 2}
    assert agg["per_task"]["tC"] == {"first": 2, "lint": 2, "repair": 2}


def test_aggregate_empty_fails_lists_still_counts_all():
    mod = _load()
    # a summary without _all_tasks falls back to the union of task_ids
    s = {"first": {"ok": 2, "total": 2}, "lint": {"ok": 2, "total": 2},
         "repair": {"ok": 2, "total": 2},
         "first_fails": [], "lint_fails": [], "repair_fails": []}
    agg = mod.aggregate([s], task_ids=["x", "y"])
    assert agg["per_task"]["x"] == {"first": 1, "lint": 1, "repair": 1}


def test_seed_solutions_copies_only_ft(tmp_path: Path):
    mod = _load()
    sample = tmp_path / "s01"
    sample.mkdir()
    (sample / "tA.ft").write_text("F main {}\n", encoding="utf-8")
    (sample / "notes.txt").write_text("skip", encoding="utf-8")
    sol = tmp_path / "solutions"
    n = mod.seed_solutions(sample, sol)
    assert n == 1
    assert (sol / "tA.ft").exists()
    assert not (sol / "notes.txt").exists()


def test_seed_solutions_overwrites_stale(tmp_path: Path):
    mod = _load()
    sample = tmp_path / "s01"
    sample.mkdir()
    (sample / "tA.ft").write_text("new\n", encoding="utf-8")
    sol = tmp_path / "solutions"
    sol.mkdir()
    (sol / "tA.ft").write_text("old\n", encoding="utf-8")
    mod.seed_solutions(sample, sol)
    assert (sol / "tA.ft").read_text(encoding="utf-8") == "new\n"


def test_e2e_summary_schema_roundtrip(tmp_path: Path):
    mod = _load()
    vdir = tmp_path / "v"
    vdir.mkdir()
    (vdir / "s01").mkdir()
    sm = _summary(1, 2, 3, tasks=("only",))
    (vdir / "s01" / "pipeline_summary.json").write_text(
        json.dumps(sm), encoding="utf-8")
    loaded = mod._load_summaries(vdir)
    assert len(loaded) == 1
    agg = mod.aggregate(loaded)
    assert agg["stages"]["repair"]["mean"] == 3.0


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
