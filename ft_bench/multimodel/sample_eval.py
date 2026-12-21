"""N-sample first-pass sampling eval for a Pro-tier vendor (mean / variance).

Repeatedly runs the blind first-pass protocol (prompt.md only + optional
AGENT_CARD in system, temperature T) over the multimodel kit, grades each
sample against expected.txt, and reports mean / sample-variance / std of the
first-pass score plus per-task pass rates.

Usage (env carries the key; never logged):
  DEEPSEEK_API_KEY=... DEEPSEEK_BASE=... python ft_bench/multimodel/sample_eval.py \
    --vendor ark_dsv4pro_n20 --model deepseek-v4-pro-ga-260813 --n 20 --card

Artifacts under ft_bench/multimodel/vendors/<vendor>/:
  samples/sNN/<task_id>.ft   frozen sources per sample
  sample_progress.json       appended after every sample (resume-safe)
  sample_summary.json        final stats (mean/var/std/min/max + per-task rates)
  sample_report.md           narrative report
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from run_multimodel import norm_text, run_ft  # noqa: E402
import score_vendor  # noqa: E402
from multimodel_tasks import TASKS  # noqa: E402


def api_chat_retry(api_key: str, model: str, user: str, temperature: float,
                   system: str, retries: int = 2) -> str:
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return score_vendor.api_chat(api_key, model, user, temperature,
                                         system=system)
        except Exception as e:  # noqa: BLE001 — network/API surface
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"api failed after {retries + 1} tries: {last}")


def grade_dir(sol_dir: Path, tasks: list[dict]) -> list[dict]:
    rows = []
    for t in tasks:
        tid = t["id"]
        exp = HERE / tid / "expected.txt"
        src = sol_dir / f"{tid}.ft"
        if not exp.exists():
            rows.append({"id": tid, "ok": False, "error": "missing expected.txt"})
            continue
        if not src.exists():
            rows.append({"id": tid, "ok": False, "error": "missing solution"})
            continue
        expected = norm_text(exp.read_text(encoding="utf-8"))
        try:
            out = norm_text(run_ft(src))
            ok = out == expected
            err = "" if ok else "stdout mismatch"
        except Exception as e:  # noqa: BLE001 — FT runtime errors are data
            ok, err = False, f"{type(e).__name__}: {e}"
        rows.append({"id": tid, "ok": ok, "error": err})
    return rows


def stats(scores: list[int]) -> dict:
    n = len(scores)
    mean = sum(scores) / n
    if n > 1:
        var = sum((x - mean) ** 2 for x in scores) / (n - 1)
    else:
        var = 0.0
    return {
        "n": n,
        "mean": round(mean, 4),
        "variance": round(var, 4),
        "std": round(math.sqrt(var), 4),
        "min": min(scores),
        "max": max(scores),
        "total": sum(scores),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vendor", default="ark_dsv4pro_n20")
    ap.add_argument("--model", default="deepseek-v4-pro-ga-260813")
    ap.add_argument("--n", type=int, default=20, help="number of samples (>=20)")
    ap.add_argument("--temperature", type=float, default=0.2)
    ap.add_argument("--card", action="store_true",
                    help="prepend AGENT_CARD to the system prompt")
    ap.add_argument("--jobs", type=int, default=3,
                    help="parallel generation workers per sample")
    ap.add_argument("--limit", type=int, default=0, help="cap task count")
    args = ap.parse_args()

    api_key = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("ARK_API_KEY")
    if not api_key:
        print("error: set DEEPSEEK_API_KEY or ARK_API_KEY", file=sys.stderr)
        return 2

    sys_prompt = (
        "You write programs in FT language only. "
        "Output a single fenced code block or raw .ft source. No prose."
    )
    if args.card:
        card = (ROOT / "ft_docs" / "AGENT_CARD.md").read_text(encoding="utf-8")
        sys_prompt += "\n\n# FT agent card (authoritative)\n" + card

    tasks = TASKS[: args.limit] if args.limit else list(TASKS)
    vdir = HERE / "vendors" / args.vendor
    progress_path = vdir / "sample_progress.json"
    vdir.mkdir(parents=True, exist_ok=True)

    progress: dict = {
        "model": args.model,
        "temperature": args.temperature,
        "card": bool(args.card),
        "n_target": args.n,
        "task_count": len(tasks),
        "protocol": "blind first-pass: prompt.md only + AGENT_CARD in system",
        "samples": [],
    }
    done_k: set[int] = set()
    if progress_path.exists():
        old = json.loads(progress_path.read_text(encoding="utf-8"))
        # same config only; otherwise start fresh
        if (old.get("model") == args.model
                and old.get("temperature") == args.temperature
                and old.get("card") == bool(args.card)
                and old.get("task_count") == len(tasks)):
            progress = old
            done_k = {s["k"] for s in progress["samples"]}
            print(f"resume: {len(done_k)} samples already done")

    def gen_one(tid: str, dest: Path) -> None:
        if dest.exists() and "api error" not in dest.read_text(encoding="utf-8"):
            return
        prompt = (HERE / tid / "prompt.md").read_text(encoding="utf-8")
        try:
            raw = api_chat_retry(api_key, args.model, prompt,
                                 args.temperature, sys_prompt)
            src = score_vendor.extract_ft(raw)
        except Exception as e:  # noqa: BLE001
            src = f"// api error: {e}\n"
        dest.write_text(src, encoding="utf-8")

    for k in range(1, args.n + 1):
        if k in done_k:
            print(f"[sample {k}/{args.n}] skip (done)", flush=True)
            continue
        sdir = vdir / "samples" / f"s{k:02d}"
        sdir.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        print(f"[sample {k}/{args.n}] generating {len(tasks)} tasks "
              f"jobs={args.jobs} ...", flush=True)
        with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            futs = {pool.submit(gen_one, t["id"], sdir / f"{t['id']}.ft"): t["id"]
                    for t in tasks}
            for f in as_completed(futs):
                f.result()
        rows = grade_dir(sdir, tasks)
        ok = sum(1 for r in rows if r["ok"])
        entry = {
            "k": k,
            "ok": ok,
            "total": len(tasks),
            "seconds": round(time.time() - t0, 1),
            "per_task": {r["id"]: r["ok"] for r in rows},
            "errors": {r["id"]: r["error"] for r in rows if not r["ok"]},
        }
        progress["samples"] = [s for s in progress["samples"] if s["k"] != k]
        progress["samples"].append(entry)
        progress["samples"].sort(key=lambda s: s["k"])
        progress_path.write_text(
            json.dumps(progress, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[sample {k}/{args.n}] {ok}/{len(tasks)} "
              f"({entry['seconds']}s)", flush=True)

    # final stats
    samples = progress["samples"]
    scores = [s["ok"] for s in samples]
    st = stats(scores)
    per_task = {}
    for t in tasks:
        tid = t["id"]
        c = sum(1 for s in samples if s["per_task"].get(tid))
        per_task[tid] = {"pass": c, "n": len(samples),
                         "rate": round(c / len(samples), 4)}
    summary = {
        "model": args.model,
        "temperature": args.temperature,
        "card": bool(args.card),
        "date": time.strftime("%Y-%m-%d"),
        "task_count": len(tasks),
        "score_stats": st,
        "scores": scores,
        "per_task": per_task,
    }
    (vdir / "sample_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    # report
    lines = [
        f"# N-sample first-pass eval — {args.model}",
        "",
        f"- date: {summary['date']} · temperature {args.temperature} · "
        f"tasks {len(tasks)} · samples **{st['n']}**",
        f"- protocol: blind first-pass (prompt.md only; "
        f"{'AGENT_CARD in system' if args.card else 'no card'})",
        f"- vendor dir: `ft_bench/multimodel/vendors/{args.vendor}/`",
        "",
        "## Score distribution (first-pass, exact stdout)",
        "",
        f"- mean **{st['mean']}/{len(tasks)}** · sample var **{st['variance']}** "
        f"· std **{st['std']}** · min {st['min']} · max {st['max']}",
        "",
        "| sample | score |",
        "|---:|---:|",
    ]
    for s in samples:
        lines.append(f"| s{s['k']:02d} | {s['ok']}/{s['total']} |")
    lines += ["", "## Per-task pass rate", "",
              "| task | pass | rate |", "|---|---:|---:|"]
    for tid, v in sorted(per_task.items()):
        lines.append(f"| {tid} | {v['pass']}/{v['n']} | {v['rate']} |")
    weak = [tid for tid, v in per_task.items() if v["rate"] < 1.0]
    lines += ["", f"Tasks never 100% stable: {', '.join(weak) if weak else 'none'}",
              ""]
    (vdir / "sample_report.md").write_text("\n".join(lines), encoding="utf-8")

    print("\n=== SAMPLE EVAL SUMMARY ===")
    print(json.dumps(st, indent=2))
    print(f"report: {vdir / 'sample_report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
