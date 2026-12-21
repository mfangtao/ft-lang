"""Multimodel: generate all → lint --fix → grade exact → N repair passes.

Official generate→lint→grade→repair pipeline (see docs/GEN_PIPELINE.md).

Usage (multimodel kit, default 20 tasks):
  DEEPSEEK_API_KEY=... DEEPSEEK_BASE=... \
    python ft_bench/multimodel/pipeline_fix.py --vendor name --model MODEL

Usage (any .ft task dir: prompt.md + expected.txt [+ gold.ft]):
  python ft_bench/multimodel/pipeline_fix.py \
    --tasks-root path/to/tasks --vendor name --model MODEL --max-repairs 2

Writes under vendors/<vendor>/:
  solutions/           first-pass sources (frozen raw model output)
  solutions_lint/      after `ft lint --fix` (oracle-free canonicalization)
  solutions_fix/       after repairs (seeded from solutions_lint/)
  lint_report.json     per-task lint rules applied
  results_first.json   grade of frozen raw first-pass (model signal)
  results_lint.json    grade after lint (pipeline gate; feeds repair)
  results_repairN.json grade after repair pass N
  pipeline_summary.json

`--no-lint` restores the old generate→grade→repair order (no lint stage).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MM = Path(__file__).resolve().parent
sys.path.insert(0, str(MM))
sys.path.insert(0, str(ROOT))

from score_vendor import api_chat, extract_ft  # noqa: E402

# N=20 diagnosis (ark_dsv4pro_n20): t19/t20 logic failures are never caught by
# lint — branch polarity and duplicate emission. A repair turn that only says
# "stdout mismatch (N/M lines)" rescues 0/19 on t19: the model re-asserts its
# wrong belief (e.g. "1900 is a leap year") and re-emits the same control
# flow. Evidence (diff + actual stdout) plus a forced diagnosis-first step
# rescues the majority (probe: 6/8 on t19, 16/16 on t20).
REPAIR_CHECKLIST = """## How to fix
Step 1 — diagnose: for each mismatching line, name the source line that
produced it, then evaluate THAT line's condition/expressions step by step
from the code as written (never from domain knowledge or what the value
"should" be). State which branch arm actually ran and what it printed.
Step 2 — fix: your current source already produces the output above;
keeping its control flow around the failing line keeps the failure.
- Duplicate emission: each error/label must be emitted AT MOST ONCE per item
  (e.g. email missing both `@` and `.` → one `email`, not `email,email`).
- Swapped arm literals: expected `k:false` but got `k:true` (or the
  reverse) and your source prints those literals in opposite branches —
  the arm that ACTUALLY RAN must print the expected value; move the
  expected literal into that arm (do not trust which arm you meant to run).
- Aliased count: a count/size of the ORIGINAL is wrong after you mutated a
  variable assigned from it (`b=a` then `S(b,...)` / `P(b,...)`) —
  assignment shares storage; copy first or snapshot the count BEFORE
  mutating (see agent card pitfall 22).
- Unflushed buffer: a delimiter (`)` `]` operator) is printed BEFORE the
  buffered value that precedes it in input — flush the buffer (`cur`)
  before emitting the delimiter, not only at end of input.
- Re-read expected.txt line by line and confirm your program produces each
  line literally, in order."""

# Pass-2+ counter-evidence: the model re-emitted byte-identical source and
# failed again (t19 residual: fixed wrong belief such as "1900 is leap").
# Re-asserting the belief cannot help; force literal evaluation of the
# model's OWN condition on the concrete input from the diff.
REPAIR_COUNTER = """## Counter-evidence (stuck: your last fix changed nothing)
Your previous repair reply produced source IDENTICAL to the program that
failed. The diff above comes from that exact program — emitting it again
produces the same wrong output. You must change the code at the failing line.
In your diagnosis, take the concrete input from the first mismatching line
and evaluate YOUR condition expression literally, operand by operand, from
the source as written — show each intermediate value (e.g. year%4,
year%100, year%400 for a leap-year check). If that arithmetic contradicts
what you believe to be true, the arithmetic from your source wins: fix the
source, never the expectation.
"""


def line_diff(exp: str, got: str, cap: int = 12) -> str:
    """Compact line-level diff of expected vs actual stdout (mismatches only)."""
    el = exp.split("\n") if exp else []
    gl = got.split("\n") if got else []
    out = []
    for i in range(max(len(el), len(gl))):
        e = el[i] if i < len(el) else "<missing>"
        g = gl[i] if i < len(gl) else "<missing>"
        if e != g:
            out.append(f"L{i + 1}: expected={e!r} got={g!r}")
        if len(out) >= cap:
            out.append("... (diff truncated)")
            break
    return "\n".join(out)


def repair_user_message(t: dict, src: str, row: dict,
                        stuck: bool = False) -> str:
    """Build the repair-turn user message (task + source + evidence).

    stuck=True appends REPAIR_COUNTER: use on pass 2+ when the previous
    repair reply was byte-identical to its input (re-asserted wrong belief).
    """
    msg = (
        "Your FT program failed exact-output grading. Fix it.\n"
        f"## Task\n{t['prompt']}\n"
        f"## Current source\n```\n{src}\n```\n"
    )
    if row.get("out") is not None:
        msg += f"## What your program actually printed\n```\n{row['out']}\n```\n"
    msg += (
        f"## Actual error / mismatch\n{row.get('error') or 'see task expected'}\n"
    )
    if row.get("diff"):
        msg += f"## Line diff (expected vs got)\n{row['diff']}\n"
    if stuck:
        msg += REPAIR_COUNTER
    msg += (
        f"## Expected stdout (must match exactly)\n```\n{t['expected']}\n```\n"
        f"{REPAIR_CHECKLIST}\n"
        "First write your diagnosis as plain text (no fence), then output the\n"
        "full corrected FT program in one fenced block."
    )
    return msg


def extract_ft_repair(raw: str) -> str:
    """Extract the program from a repair reply that may contain prose +
    several fences (diagnosis-first prompts invite snippet fences).

    Prefers a fenced block containing `F main`, then the longest block,
    then falls back to the generic extractor.
    """
    blocks = re.findall(r"```[a-zA-Z]*\n(.*?)```", raw, re.S)
    if not blocks:
        blocks = re.findall(r"~~~[a-zA-Z]*\n(.*?)~~~", raw, re.S)
    if blocks:
        for b in blocks:
            if "F main" in b:
                return b.strip() + "\n"
        return max(blocks, key=len).strip() + "\n"
    return extract_ft(raw)


def lint_dir(src_dir: Path, dst_dir: Path, report_path: Path | None = None) -> dict:
    """Apply `ft lint --fix` to every .ft in src_dir; write results to dst_dir.

    src_dir is never modified (first-pass raw stays frozen). Returns
    {task_id: {"rules": [...], "n_fixes": int}} for files that changed.
    """
    from ft.lint import lint_source  # noqa: PLC0415

    dst_dir.mkdir(parents=True, exist_ok=True)
    stats: dict = {}
    for f in sorted(src_dir.glob("*.ft")):
        src = f.read_text(encoding="utf-8")
        out, fixes = lint_source(src)
        (dst_dir / f.name).write_text(out, encoding="utf-8")
        if fixes:
            stats[f.stem] = {
                "rules": sorted({x.rule for x in fixes}),
                "n_fixes": len(fixes),
            }
    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    return stats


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
                "diff": "" if ok else line_diff(exp, out),
                "out": out,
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
    ap.add_argument("--no-lint", action="store_true",
                    help="skip the lint stage (old generate→grade→repair order)")
    ap.add_argument("--out-root", type=Path, default=None,
                    help="vendors root (default: ft_bench/multimodel/vendors)")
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

    out_root = args.out_root.resolve() if args.out_root else MM / "vendors"
    vdir = out_root / args.vendor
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

    # 1.5) lint stage: frozen raw solutions/ -> solutions_lint/ (oracle-free).
    #      First-pass honesty: solutions/ is never rewritten; the raw grade
    #      stays the model signal. Lint output is the gate that feeds repair.
    sol_lint = vdir / "solutions_lint"
    lint_stats: dict = {}
    if args.no_lint:
        seed_dir = sol0
    else:
        lint_stats = lint_dir(sol0, sol_lint, vdir / "lint_report.json")
        seed_dir = sol_lint
        for tid, st in lint_stats.items():
            print(f"  lint {tid}: {st['n_fixes']} fix(es) {st['rules']}")

    g0 = grade(sol0, vdir / "results_first.json", tasks, tasks_root)
    print(f"\nfirst-pass raw exact: {g0['ok']}/{g0['total']}")
    fails = [r for r in g0.get("rows", []) if not r.get("ok")]
    for r in fails:
        print(f"  FAIL {r['id']}: {r.get('error','')[:100]}")

    if args.no_lint:
        gl = g0
    else:
        gl = grade(seed_dir, vdir / "results_lint.json", tasks, tasks_root)
        print(f"after lint exact: {gl['ok']}/{gl['total']}")

    # 2) seed the repair dir from the linted sources, then repair failures
    for f in seed_dir.glob("*.ft"):
        (sol1 / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")

    by_id = {t["id"]: t for t in tasks}
    repair_history: list[dict] = []
    prev_in: dict[str, str] = {}
    prev_out: dict[str, str] = {}
    g1 = gl
    for pass_no in range(1, max(1, args.max_repairs) + 1):
        fails = [r for r in g1.get("rows", []) if not r.get("ok")]
        if not fails:
            break
        print(f"\n--- repair pass {pass_no} ({len(fails)} fails) ---")
        for r in fails:
            tid = r["id"]
            t = by_id[tid]
            src = (sol1 / f"{tid}.ft").read_text(encoding="utf-8") \
                if (sol1 / f"{tid}.ft").exists() else (seed_dir / f"{tid}.ft").read_text(encoding="utf-8")
            stuck = (pass_no > 1 and tid in prev_out
                     and prev_out[tid] == prev_in[tid])
            print(f"repair {tid}{' [stuck]' if stuck else ''} ...", flush=True)
            try:
                raw = api_chat(
                    api_key, args.model,
                    repair_user_message(t, src, r, stuck=stuck),
                    args.temperature,
                    system=sys_msg,
                )
            except Exception as e:
                print(f"  API error: {e}")
                continue
            out_src = extract_ft_repair(raw)
            if not args.no_lint:
                from ft.lint import lint_source  # noqa: PLC0415
                out_src, rfixes = lint_source(out_src)
                if rfixes:
                    lint_stats.setdefault(tid, {"rules": [], "n_fixes": 0})
                    lint_stats[tid]["rules"] = sorted(
                        set(lint_stats[tid]["rules"]) | {x.rule for x in rfixes})
                    lint_stats[tid]["n_fixes"] += len(rfixes)
                    print(f"  lint {tid}: {len(rfixes)} fix(es) on repair output")
            (sol1 / f"{tid}.ft").write_text(out_src, encoding="utf-8")
            prev_in[tid] = src
            prev_out[tid] = out_src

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
        "lint_stage": "off" if args.no_lint else "on",
        "first": {"ok": g0["ok"], "total": g0["total"]},
        "lint": {"ok": gl["ok"], "total": gl["total"]},
        "repair": {"ok": g1["ok"], "total": g1["total"]},
        "first_fails": [r["id"] for r in g0.get("rows", []) if not r.get("ok")],
        "lint_fails": [r["id"] for r in gl.get("rows", []) if not r.get("ok")],
        "repair_fails": [r["id"] for r in g1.get("rows", []) if not r.get("ok")],
        "lint_fixes": lint_stats,
        "repair_history": repair_history,
    }
    (vdir / "pipeline_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    report_line = (
        f"| {args.model} | {g0['ok']}/{g0['total']} | "
        f"{gl['ok']}/{gl['total']} | {g1['ok']}/{g1['total']} | {args.vendor} |"
    )
    print(f"\nREPORT_LINE {report_line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
