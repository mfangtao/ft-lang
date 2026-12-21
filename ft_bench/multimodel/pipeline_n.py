"""N-sample end-to-end pipeline eval: generate→lint→grade→repair.

Seeds each frozen sample_eval sample (samples/sNN/*.ft) as pipeline_fix
`solutions/`, runs `pipeline_fix --skip-generate` per sample (lint → grade
→ repair passes), and aggregates first/lint/repair stage means across
samples.

The frozen samples ARE the generate stage (same model, T, and AGENT_CARD
system prompt as pipeline_fix generate), so reusing them measures the full
pipeline without re-rolling N×30 generations.

Usage (env carries the key; never logged):
  DEEPSEEK_API_KEY=... DEEPSEEK_BASE=... \
    python ft_bench/multimodel/pipeline_n.py \
    --samples-dir ft_bench/multimodel/vendors/ark_dsv4pro_n20/samples \
    --vendor-prefix ark_dsv4pro_n20_e2e \
    --model deepseek-v4-pro-ga-260813

Artifacts under ft_bench/multimodel/vendors/<vendor-prefix>/:
  sNN/                    per-sample pipeline_fix output (resume-safe)
  sNN.log                 captured pipeline_fix stdout/stderr
  e2e_summary.json        aggregate stage stats + per-task pass counts

--aggregate-only recomputes e2e_summary.json from existing
pipeline_summary.json files without calling the API.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PIPELINE = HERE / "pipeline_fix.py"


def seed_solutions(sample_dir: Path, sol_dir: Path) -> int:
    """Copy frozen first-pass .ft files into a pipeline_fix solutions dir."""
    sol_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    for f in sorted(sample_dir.glob("*.ft")):
        shutil.copyfile(f, sol_dir / f.name)
        n += 1
    return n


def run_pipeline_fix(sample_name: str, vendor_path: str, model: str,
                     out_root: Path, max_repairs: int, temperature: float,
                     log_path: Path) -> int:
    """Run pipeline_fix --skip-generate for one sample; return exit code."""
    cmd = [
        sys.executable, str(PIPELINE),
        "--vendor", vendor_path,
        "--model", model,
        "--skip-generate",
        "--max-repairs", str(max_repairs),
        "--temperature", str(temperature),
        "--out-root", str(out_root),
    ]
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "w", encoding="utf-8") as fh:
        fh.write(f"# {sample_name}: {' '.join(cmd)}\n")
        fh.flush()
        proc = subprocess.run(cmd, cwd=str(ROOT), stdout=fh,
                              stderr=subprocess.STDOUT, text=True)
    return proc.returncode


def _stage_row(summaries: list[dict], key: str) -> dict:
    oks = [s[key]["ok"] for s in summaries]
    totals = {s[key]["total"] for s in summaries}
    total = totals.pop() if len(totals) == 1 else max(totals) if totals else 0
    n = len(oks)
    return {
        "n": n,
        "mean": round(sum(oks) / n, 4) if n else None,
        "min": min(oks) if oks else None,
        "max": max(oks) if oks else None,
        "total_ok": sum(oks),
        "total_per_sample": total,
    }


def aggregate(summaries: list[dict], task_ids: list[str] | None = None) -> dict:
    """Aggregate per-sample pipeline_summary dicts into stage stats.

    Each summary carries first/lint/repair {ok,total} plus *_fails lists
    (pipeline_fix schema). _all_tasks (optional, stashed by main) lists the
    task ids a run graded; without it every id in task_ids counts as ran.
    """
    if not summaries:
        return {"n_samples": 0}
    stages = {k: _stage_row(summaries, k) for k in ("first", "lint", "repair")}
    all_tasks: set[str] = set(task_ids or [])
    for s in summaries:
        all_tasks.update(s.get("_all_tasks", []))
        for key in ("first_fails", "lint_fails", "repair_fails"):
            all_tasks.update(s.get(key, []))
    per_task: dict[str, dict[str, int]] = {}
    for tid in sorted(all_tasks):
        row = {}
        for stage, fails_key in (("first", "first_fails"),
                                 ("lint", "lint_fails"),
                                 ("repair", "repair_fails")):
            ran = failed = 0
            for s in summaries:
                ran_tasks = s.get("_all_tasks") or list(all_tasks)
                if tid not in ran_tasks:
                    continue
                ran += 1
                if tid in s.get(fails_key, []):
                    failed += 1
            row[stage] = ran - failed
        per_task[tid] = row

    first_mean = stages["first"]["mean"] or 0
    lint_mean = stages["lint"]["mean"] or 0
    repair_mean = stages["repair"]["mean"] or 0
    return {
        "n_samples": len(summaries),
        "model": summaries[0].get("model"),
        "max_repairs": summaries[0].get("max_repairs"),
        "lint_stage": summaries[0].get("lint_stage"),
        "stages": stages,
        "deltas": {
            "lint_minus_first": round(lint_mean - first_mean, 4),
            "repair_minus_lint": round(repair_mean - lint_mean, 4),
            "repair_minus_first": round(repair_mean - first_mean, 4),
        },
        "per_task": per_task,
    }


def _load_summaries(vdir: Path) -> list[dict]:
    out = []
    for sp in sorted(vdir.glob("*/pipeline_summary.json")):
        try:
            out.append(json.loads(sp.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            continue
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples-dir", type=Path, required=True,
                    help="sample_eval samples dir (sNN/*.ft)")
    ap.add_argument("--vendor-prefix", required=True,
                    help="vendors subdir for e2e runs (e.g. ark_dsv4pro_n20_e2e)")
    ap.add_argument("--model", required=True)
    ap.add_argument("--temperature", type=float, default=0.2)
    ap.add_argument("--max-repairs", type=int, default=2)
    ap.add_argument("--n", type=int, default=0, help="limit samples (0=all)")
    ap.add_argument("--out-root", type=Path, default=None,
                    help="vendors root (default: ft_bench/multimodel/vendors)")
    ap.add_argument("--force", action="store_true",
                    help="re-run samples even if pipeline_summary.json exists")
    ap.add_argument("--aggregate-only", action="store_true",
                    help="only recompute e2e_summary.json from existing runs")
    args = ap.parse_args()

    out_root = (args.out_root or HERE / "vendors").resolve()
    vdir = out_root / args.vendor_prefix
    samples = sorted(p for p in args.samples_dir.iterdir() if p.is_dir())
    if args.n > 0:
        samples = samples[: args.n]
    if not samples:
        print(f"no samples under {args.samples_dir}", file=sys.stderr)
        return 2

    if not args.aggregate_only:
        import os
        if not (os.environ.get("DEEPSEEK_API_KEY")
                or os.environ.get("OPENAI_API_KEY")):
            print("set DEEPSEEK_API_KEY", file=sys.stderr)
            return 2
        for i, sdir in enumerate(samples, 1):
            dest = vdir / sdir.name
            summary_path = dest / "pipeline_summary.json"
            if summary_path.exists() and not args.force:
                print(f"[{i}/{len(samples)}] {sdir.name} skip (done)")
                continue
            n_seeded = seed_solutions(sdir, dest / "solutions")
            print(f"[{i}/{len(samples)}] {sdir.name} run "
                  f"({n_seeded} solutions)...", flush=True)
            t0 = time.time()
            rc = run_pipeline_fix(
                sdir.name, f"{args.vendor_prefix}/{sdir.name}",
                args.model, out_root, args.max_repairs, args.temperature,
                dest.with_suffix(".log") if dest.suffix else Path(str(dest) + ".log"),
            )
            dt = time.time() - t0
            if rc != 0:
                print(f"  pipeline_fix exit {rc} ({dt:.0f}s) — see "
                      f"{args.vendor_prefix}/{sdir.name}.log")
            else:
                try:
                    sm = json.loads(summary_path.read_text(encoding="utf-8"))
                    print(f"  first={sm['first']['ok']} "
                          f"lint={sm['lint']['ok']} "
                          f"repair={sm['repair']['ok']} "
                          f"({dt:.0f}s)")
                except Exception as e:  # noqa: BLE001
                    print(f"  summary unreadable: {e} ({dt:.0f}s)")

    summaries = _load_summaries(vdir)
    if not summaries:
        print("no pipeline_summary.json found", file=sys.stderr)
        return 2
    # record which tasks each run graded (from repair_fails complement we
    # cannot know total; pipeline grade rows are the source — stash ids)
    task_ids: set[str] = set()
    for s in summaries:
        for key in ("first_fails", "lint_fails", "repair_fails"):
            task_ids.update(s.get(key, []))
    # full task list: read from one results file if present
    any_results = next(iter(sorted(vdir.glob("*/results_first.json"))), None)
    all_tasks: list[str] = []
    if any_results is not None:
        data = json.loads(any_results.read_text(encoding="utf-8"))
        all_tasks = [r["id"] for r in data.get("rows", [])]
    for s in summaries:
        s["_all_tasks"] = all_tasks or sorted(task_ids)

    agg = aggregate(summaries, all_tasks or sorted(task_ids))
    agg["samples_dir"] = str(args.samples_dir)
    agg["vendor_prefix"] = args.vendor_prefix
    out_path = vdir / "e2e_summary.json"
    out_path.write_text(json.dumps(agg, indent=2, ensure_ascii=False),
                        encoding="utf-8")
    stages = agg["stages"]
    print(json.dumps({
        "n_samples": agg["n_samples"],
        "model": agg.get("model"),
        "stages": {k: {"mean": v["mean"], "min": v["min"], "max": v["max"]}
                   for k, v in stages.items()},
        "deltas": agg["deltas"],
    }, indent=2, ensure_ascii=False))
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
