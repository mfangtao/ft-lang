"""Multimodel: generate all → grade exact → N repair passes on failures.

Official generate→grade→repair pipeline (see docs/GEN_PIPELINE.md).

Usage (multimodel kit, default 10 tasks):
  DEEPSEEK_API_KEY=... DEEPSEEK_BASE=... \
    python ft_bench/multimodel/pipeline_fix.py --vendor name --model MODEL

Usage (any .ft task dir: prompt.md + expected.txt [+ gold.ft]):
  python ft_bench/multimodel/pipeline_fix.py \
    --tasks-root path/to/tasks --vendor name --model MODEL --max-repairs 2

Writes under vendors/<vendor>/:
  solutions/           first-pass sources (frozen)
  solutions_fix/       after repairs
  results_first.json   first-pass grade
  results_repairN.json grade after repair pass N
  pipeline_summary.json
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

from score_vendor import api_chat, extract_ft  # noqa: E402


def discover_tasks(tasks_root: Path) -> list[dict]:
    """Return [{id, prompt, expected, tdir}] for a task root.

    Preferred layout (multimodel kit): tasks_root/<id>/{prompt.md,expected.txt}.
    Also accepts a single task dir that itself contains prompt.md + expected.txt.
    """
    if (tasks_root / "prompt.md").exists() and (tasks_root / "expected.txt").exists():
        tid = tasks_root.name
        return [{
            "id": tid,
            "prompt": (tasks_root / "prompt.md").read_text(encoding="utf-8"),
            "expected": (tasks_root / "expected.txt").read_text(encoding="utf-8"),
            "tdir": tasks_root,
        }]
    tasks = []
    for child in sorted(tasks_root.iterdir()):
        if not child.is_dir():
            continue
        p, e = child / "prompt.md", child / "expected.txt"
        if p.exists() and e.exists():
            tasks.append({
                "id": child.name,
                "prompt": p.read_text(encoding="utf-8"),
                "expected": e.read_text(encoding="utf-8"),
                "tdir": child,
            })
    return tasks


def grade_ft_dir(sol_dir: Path, tasks: list[dict], out_json: Path) -> dict:
    """Exact-stdout grade each sol_dir/<id>.ft against task expected.txt."""
    sys.path.insert(0, str(ROOT))
    from ft.api import run_file  # noqa: PLC0415

    rows = []
    for t in tasks:
        tid = t["id"]
        src = sol_dir / f"{tid}.ft"
        if not src.exists():
            rows.append({"id": tid, "ok": False, "error": f"missing {src.name}"})
            continue
        exp = t["expected"].replace("\r\n", "\n").replace("\r", "\n")
        if exp.endswith("\n"):
            exp = exp[:-1]
        try:
            import contextlib
            import io
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                run_file(str(src))
            out = buf.getvalue().replace("\r\n", "\n").replace("\r", "\n")
            if out.endswith("\n"):
                out = out[:-1]
            ok = out == exp
            exp_lines = exp.split("\n") if exp else []
            got_lines = out.split("\n") if out else []
            hits = sum(1 for i, ln in enumerate(exp_lines)
                       if i < len(got_lines) and got_lines[i] == ln)
            err = "" if ok else f"stdout mismatch ({hits}/{len(exp_lines)} lines match)"
            text = src.read_text(encoding="utf-8")
            rows.append({
                "id": tid, "ok": ok, "error": err,
                "chars": len(text),
                "lines": text.count("\n") + (0 if text.endswith("\n") else 1),
            })
        except Exception as e:
            rows.append({"id": tid, "ok": False, "error": f"{type(e).__name__}: {e}"})

    ok_n = sum(1 for r in rows if r["ok"])
    data = {
        "summary": {"ft": {"ok": ok_n, "total": len(rows)}},
        "rows": rows,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": ok_n, "total": len(rows), "rows": rows}


def grade(sol_dir: Path, out_json: Path, tasks: list[dict] | None,
          tasks_root: Path | None) -> dict:
    """Grade solutions. Multimodel kit keeps run_multimodel.py; else generic."""
    if tasks_root is not None and tasks_root.resolve() != MM.resolve():
        assert tasks is not None
        return grade_ft_dir(sol_dir, tasks, out_json)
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
    ap.add_argument("--skip-generate", action="store_true",
                    help="reuse existing solutions/ (first-pass already frozen)")
    ap.add_argument("--tasks-root", type=Path, default=MM,
                    help="dir of task folders (prompt.md+expected.txt) or one task dir")
    ap.add_argument("--max-repairs", type=int, default=2,
                    help="repair passes on remaining failures (default 2)")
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
    tasks_root = args.tasks_root.resolve()
    tasks = discover_tasks(tasks_root)
    if not tasks:
        print(f"no tasks under {tasks_root}", file=sys.stderr)
        return 2
    print(f"tasks: {len(tasks)} from {tasks_root}")

    vdir = MM / "vendors" / args.vendor
    sol0 = vdir / "solutions"
    sol1 = vdir / "solutions_fix"
    sol0.mkdir(parents=True, exist_ok=True)
    sol1.mkdir(parents=True, exist_ok=True)

    # 1) first-pass generation
    if not args.skip_generate:
        for i, t in enumerate(tasks, 1):
            tid = t["id"]
            dest = sol0 / f"{tid}.ft"
            if dest.exists() and dest.stat().st_size > 20:
                print(f"[{i}/{len(tasks)}] {tid} skip")
                continue
            print(f"[{i}/{len(tasks)}] {tid} gen...", flush=True)
            try:
                raw = api_chat(api_key, args.model, t["prompt"],
                               args.temperature, system=sys_msg)
            except Exception as e:
                dest.write_text(f"// api error: {e}\n", encoding="utf-8")
                print(f"  API error: {e}")
                continue
            dest.write_text(extract_ft(raw), encoding="utf-8")

    g0 = grade(sol0, vdir / "results_first.json", tasks, tasks_root)
    print(f"\nfirst-pass exact: {g0['ok']}/{g0['total']}")
    fails = [r for r in g0.get("rows", []) if not r.get("ok")]
    for r in fails:
        print(f"  FAIL {r['id']}: {r.get('error','')[:100]}")

    # 2) copy all to repair dir, then repair failures (N passes)
    for f in sol0.glob("*.ft"):
        (sol1 / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")

    by_id = {t["id"]: t for t in tasks}
    repair_history: list[dict] = []
    g1 = g0
    for pass_no in range(1, max(1, args.max_repairs) + 1):
        fails = [r for r in g1.get("rows", []) if not r.get("ok")]
        if not fails:
            break
        print(f"\n--- repair pass {pass_no} ({len(fails)} fails) ---")
        for r in fails:
            tid = r["id"]
            t = by_id[tid]
            src = (sol1 / f"{tid}.ft").read_text(encoding="utf-8") \
                if (sol1 / f"{tid}.ft").exists() else (sol0 / f"{tid}.ft").read_text(encoding="utf-8")
            print(f"repair {tid} ...", flush=True)
            try:
                raw = api_chat(
                    api_key, args.model,
                    "Your FT program failed exact-output grading. Fix it.\n"
                    f"## Task\n{t['prompt']}\n"
                    f"## Current source\n```\n{src}\n```\n"
                    f"## Actual error / mismatch\n{r.get('error') or 'see task expected'}\n"
                    f"## Expected stdout (must match exactly)\n```\n{t['expected']}\n```\n"
                    "Output ONLY the full corrected FT program in one fenced block.",
                    args.temperature,
                    system=sys_msg,
                )
            except Exception as e:
                print(f"  API error: {e}")
                continue
            (sol1 / f"{tid}.ft").write_text(extract_ft(raw), encoding="utf-8")

        g1 = grade(sol1, vdir / f"results_repair{pass_no}.json", tasks, tasks_root)
        # keep results_repair.json as pass-1 alias for older readers
        if pass_no == 1:
            (vdir / "results_repair.json").write_text(
                json.dumps({
                    "summary": {"ft": {"ok": g1["ok"], "total": g1["total"]}},
                    "rows": g1["rows"],
                }, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        repair_history.append({
            "pass": pass_no,
            "ok": g1["ok"],
            "total": g1["total"],
            "fails": [x["id"] for x in g1.get("rows", []) if not x.get("ok")],
        })
        print(f"after repair {pass_no}: {g1['ok']}/{g1['total']}")

    summary = {
        "model": args.model,
        "vendor": args.vendor,
        "tasks_root": str(tasks_root),
        "max_repairs": args.max_repairs,
        "first": {"ok": g0["ok"], "total": g0["total"]},
        "repair": {"ok": g1["ok"], "total": g1["total"]},
        "first_fails": [r["id"] for r in g0.get("rows", []) if not r.get("ok")],
        "repair_fails": [r["id"] for r in g1.get("rows", []) if not r.get("ok")],
        "repair_history": repair_history,
    }
    (vdir / "pipeline_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    report_line = (
        f"| {args.model} | {g0['ok']}/{g0['total']} | "
        f"{g1['ok']}/{g1['total']} | {args.vendor} |"
    )
    print(f"\nREPORT_LINE {report_line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
