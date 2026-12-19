"""Multimodel: generate all → grade exact → one repair pass on failures.

Usage:
  DEEPSEEK_API_KEY=... DEEPSEEK_BASE=... \
    python ft_bench/multimodel/pipeline_fix.py --vendor name --model MODEL
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MM = Path(__file__).resolve().parent
sys.path.insert(0, str(MM))

from score_vendor import api_chat, extract_ft, load_tasks  # noqa: E402


def grade(sol_dir: Path, out_json: Path) -> dict:
    subprocess.run(
        [sys.executable, str(MM / "run_multimodel.py"),
         "--solutions", str(sol_dir), "--out", str(out_json)],
        cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
    )
    if not out_json.exists():
        return {"ok": -1, "total": -1, "rows": []}
    data = json.loads(out_json.read_text(encoding="utf-8"))
    rows = data.get("rows", [])
    summary = data.get("summary", {}).get("ft", {})
    return {
        "ok": summary.get("ok", sum(1 for r in rows if r.get("ok"))),
        "total": summary.get("total", len(rows)),
        "rows": rows,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vendor", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--temperature", type=float, default=0.2)
    ap.add_argument("--skip-generate", action="store_true")
    args = ap.parse_args()

    api_key = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("set DEEPSEEK_API_KEY", file=sys.stderr)
        return 2

    card = (ROOT / "ft_docs" / "AGENT_CARD.md").read_text(encoding="utf-8")
    sys_msg = (
        "You write programs in FT language only. "
        "Output a single fenced code block or raw .ft source. No prose.\n\n"
        "# FT agent card (authoritative)\n" + card
    )
    tasks = load_tasks()
    vdir = MM / "vendors" / args.vendor
    sol0 = vdir / "solutions"
    sol1 = vdir / "solutions_fix"
    sol0.mkdir(parents=True, exist_ok=True)
    sol1.mkdir(parents=True, exist_ok=True)

    # 1) first-pass generation
    if not args.skip_generate:
        for i, t in enumerate(tasks, 1):
            tid = t.get("id") or f"t{i:02d}"
            dest = sol0 / f"{tid}.ft"
            if dest.exists() and dest.stat().st_size > 20:
                print(f"[{i}/{len(tasks)}] {tid} skip")
                continue
            prompt = (MM / tid / "prompt.md").read_text(encoding="utf-8")
            print(f"[{i}/{len(tasks)}] {tid} gen...", flush=True)
            raw = api_chat(api_key, args.model, prompt, args.temperature, system=sys_msg)
            dest.write_text(extract_ft(raw), encoding="utf-8")

    g0 = grade(sol0, vdir / "results_first.json")
    print(f"\nfirst-pass exact: {g0['ok']}/{g0['total']}")
    fails = [r for r in g0.get("rows", []) if not r.get("ok")]
    for r in fails:
        print(f"  FAIL {r['id']}: {r.get('error','')[:100]}")

    # 2) copy all to repair dir, then repair only failures
    for f in sol0.glob("*.ft"):
        (sol1 / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")

    for r in fails:
        tid = r["id"]
        prompt = (MM / tid / "prompt.md").read_text(encoding="utf-8")
        expected = (MM / tid / "expected.txt").read_text(encoding="utf-8")
        src = (sol0 / f"{tid}.ft").read_text(encoding="utf-8")
        print(f"repair {tid} ...", flush=True)
        raw = api_chat(
            api_key, args.model,
            "Your FT program failed exact-output grading. Fix it.\n"
            f"## Task\n{prompt}\n"
            f"## Current source\n```\n{src}\n```\n"
            f"## Actual error / mismatch\n{r.get('error') or r.get('diff') or 'see task expected'}\n"
            f"## Expected stdout (must match exactly)\n```\n{expected}\n```\n"
            "Output ONLY the full corrected FT program in one fenced block.",
            args.temperature,
            system=sys_msg,
        )
        (sol1 / f"{tid}.ft").write_text(extract_ft(raw), encoding="utf-8")

    g1 = grade(sol1, vdir / "results_repair.json")
    print(f"after 1 repair : {g1['ok']}/{g1['total']}")
    summary = {
        "model": args.model,
        "first": {"ok": g0["ok"], "total": g0["total"]},
        "repair": {"ok": g1["ok"], "total": g1["total"]},
        "first_fails": [r["id"] for r in g0.get("rows", []) if not r.get("ok")],
        "repair_fails": [r["id"] for r in g1.get("rows", []) if not r.get("ok")],
    }
    (vdir / "pipeline_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
