"""Re-test repair on the N=20 diagnosed logic failures (t19/t20).

Loads every failing t19_cal / t20_records source from a sample_eval vendor
dir, runs repair turns with the upgraded prompt (line diff + failure-mode
checklist), lints, grades, and reports rescue counts.

Pass 2 (default --max-repairs 2): samples whose pass-1 reply was byte-
identical to its input ("stuck", residual fixed wrong beliefs) get the
REPAIR_COUNTER counter-evidence prompt; changed-but-still-failing samples
get a normal second turn.

Usage:
  DEEPSEEK_API_KEY=... DEEPSEEK_BASE=... \
    python ft_bench/multimodel/repair_eval.py \
    --samples-dir ft_bench/multimodel/vendors/ark_dsv4pro_n20/samples \
    --model deepseek-v4-pro-ga-260813

Writes `repair_eval_t19t20.json` beside the samples dir.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))

from pipeline_fix import extract_ft_repair, repair_user_message  # noqa: E402
from score_vendor import api_chat  # noqa: E402

TASKS = ("t19_cal", "t20_records")


def run_stdout(src: Path) -> str:
    from ft.api import run_file  # noqa: PLC0415

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run_file(str(src))
    out = buf.getvalue().replace("\r\n", "\n").replace("\r", "\n")
    return out[:-1] if out.endswith("\n") else out


def grade(src: Path, expected: str) -> tuple[bool, str]:
    try:
        out = run_stdout(src)
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {e}"
    exp = expected.replace("\r\n", "\n").replace("\r", "\n")
    if exp.endswith("\n"):
        exp = exp[:-1]
    if out == exp:
        return True, ""
    el, gl = exp.split("\n"), out.split("\n")
    parts = []
    for i in range(max(len(el), len(gl))):
        e = el[i] if i < len(el) else "<missing>"
        g = gl[i] if i < len(gl) else "<missing>"
        if e != g:
            parts.append(f"L{i + 1}: expected={e!r} got={g!r}")
    return False, "\n".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples-dir", type=Path, required=True)
    ap.add_argument("--model", default="deepseek-v4-pro-ga-260813")
    ap.add_argument("--temperature", type=float, default=0.2)
    ap.add_argument("--tasks-root", type=Path, default=HERE)
    ap.add_argument("--max-repairs", type=int, default=2,
                    help="repair passes; pass 2 adds counter-evidence for stuck")
    args = ap.parse_args()

    api_key = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("ARK_API_KEY")
    if not api_key:
        print("set DEEPSEEK_API_KEY or ARK_API_KEY", file=sys.stderr)
        return 2

    card = (ROOT / "ft_docs" / "AGENT_CARD.md").read_text(encoding="utf-8")
    system = (
        "You write programs in FT language only. "
        "Output a single fenced code block or raw .ft source. No prose.\n\n"
        "# FT agent card (authoritative)\n" + card
    )

    from ft.lint import lint_source  # noqa: PLC0415

    def stdout_of(text: str, sdir: Path, tid: str) -> str:
        """stdout of an in-memory source (probe file beside the sample)."""
        tmp = sdir / f"_{tid}_probe.ft"
        tmp.write_text(text, encoding="utf-8")
        try:
            return run_stdout(tmp)
        except Exception:  # noqa: BLE001
            return ""
        finally:
            tmp.unlink(missing_ok=True)

    # Collect the diagnosed failures (ok0 False) as pass-1 work items.
    work: list[dict] = []
    for tid in TASKS:
        tdir = args.tasks_root / tid
        prompt = (tdir / "prompt.md").read_text(encoding="utf-8")
        expected = (tdir / "expected.txt").read_text(encoding="utf-8")
        for sdir in sorted(args.samples_dir.iterdir()):
            src = sdir / f"{tid}.ft"
            if not src.exists():
                continue
            ok0, err0 = grade(src, expected)
            if ok0:
                continue  # only repair the diagnosed failures
            work.append({
                "task": tid, "sample": sdir.name, "tdir": tdir,
                "prompt": prompt, "expected": expected, "src_path": src,
                "orig_src": src.read_text(encoding="utf-8"),
                "before_err": err0, "pass": {}, "stuck": False,
            })

    def repair_turn(item: dict, pass_no: int) -> bool:
        """One repair turn on item; grade result; return True if rescued."""
        tid = item["task"]
        src_text = item["src"]  # current source for this pass
        actual = stdout_of(src_text, item["src_path"].parent, tid)
        row = {"error": item.get("err") or "stdout mismatch",
               "diff": item.get("diff") or item["before_err"],
               "out": actual}
        try:
            raw = api_chat(
                api_key, args.model,
                repair_user_message(
                    {"id": tid, "prompt": item["prompt"],
                     "expected": item["expected"]},
                    src_text, row, stuck=item["stuck"],
                ),
                args.temperature, system=system,
            )
        except Exception as e:  # noqa: BLE001
            item["pass"][pass_no] = {
                "ok": False, "stuck": item["stuck"],
                "after_err": f"API {type(e).__name__}: {e}",
            }
            print(f"{tid} {item['sample']} p{pass_no}: API error {e}")
            return False
        fixed, _ = lint_source(extract_ft_repair(raw))
        tmp = item["src_path"].parent / f"_{tid}_repair.ft"
        tmp.write_text(fixed, encoding="utf-8")
        ok1, err1 = grade(tmp, item["expected"])
        tmp.unlink(missing_ok=True)
        item["pass"][pass_no] = {
            "ok": ok1, "stuck": item["stuck"], "after_err": err1,
            "identical_to_input": fixed.strip() == src_text.strip(),
        }
        item["fixed_src"] = fixed
        print(f"{tid} {item['sample']} p{pass_no}"
              f"{' [stuck]' if item['stuck'] else ''}: "
              f"{'RESCUED' if ok1 else 'still fail'}"
              f" | {err1.splitlines()[0] if err1 else ''}")
        return ok1

    # pass 1: original evidence prompt
    for item in work:
        item["src"] = item["orig_src"]
        item["stuck"] = False
        repair_turn(item, 1)

    # pass 2+: unchanged-input samples get counter-evidence
    for pass_no in range(2, max(1, args.max_repairs) + 1):
        pending = [it for it in work
                   if pass_no - 1 in it["pass"]
                   and not it["pass"][pass_no - 1]["ok"]]
        if not pending:
            break
        print(f"\n--- repair pass {pass_no} ({len(pending)} fails) ---")
        for item in pending:
            prev = item["pass"][pass_no - 1]
            item["src"] = item.get("fixed_src", item["orig_src"])
            item["stuck"] = prev.get("identical_to_input", False)
            item["err"] = prev.get("after_err") or "stdout mismatch"
            item["diff"] = item["err"]
            repair_turn(item, pass_no)

    # Flatten rows (one per diagnosed sample, final outcome) for the report.
    rows = []
    for item in work:
        final = item["pass"][max(item["pass"])]
        rows.append({
            "task": item["task"], "sample": item["sample"],
            "before_err": item["before_err"],
            "ok": bool(final["ok"]),
            "after_err": final.get("after_err", ""),
            "passes": item["pass"],
            "rescued_at": next((p for p, r in sorted(item["pass"].items())
                                if r["ok"]), None),
        })

    n = len(rows)
    rescued = sum(1 for r in rows if r["ok"])
    by_task = {}
    for tid in TASKS:
        sub = [r for r in rows if r["task"] == tid]
        by_task[tid] = {
            "failed_before": len(sub),
            "rescued": sum(1 for r in sub if r["ok"]),
        }
    p1 = [r for r in rows if 1 in r["passes"]]
    summary = {
        "model": args.model,
        "prompt": ("repair_user_message pass1=evidence+diagnosis, "
                   "pass2+=+REPAIR_COUNTER when input unchanged"),
        "tasks": list(TASKS),
        "max_repairs": args.max_repairs,
        "failed_before": n,
        "rescued": rescued,
        "rescue_rate": round(rescued / n, 4) if n else None,
        "pass1_rescued": sum(1 for r in p1 if r["passes"][1]["ok"]),
        "pass2_attempted": sum(1 for r in rows if 2 in r["passes"]),
        "pass2_rescued": sum(1 for r in rows if 2 in r["passes"]
                             and r["passes"][2]["ok"]),
        "stuck_attempts": sum(1 for r in rows
                              for p in r["passes"].values() if p.get("stuck")),
        "by_task": by_task,
        "rows": rows,
    }
    out = args.samples_dir.parent / "repair_eval_t19t20.json"
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False),
                   encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"},
                     indent=2, ensure_ascii=False))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
