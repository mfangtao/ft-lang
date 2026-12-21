"""Re-test repair on the N=20 diagnosed logic failures (t19/t20).

Loads every failing t19_cal / t20_records source from a sample_eval vendor
dir, runs ONE repair turn with the upgraded prompt (line diff + failure-mode
checklist), lints, grades, and reports rescue counts.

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

    rows = []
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
            row = {"task": tid, "sample": sdir.name, "before_err": err0}
            try:
                try:
                    actual = run_stdout(src)
                except Exception:  # noqa: BLE001
                    actual = ""
                raw = api_chat(
                    api_key, args.model,
                    repair_user_message(
                        {"id": tid, "prompt": prompt, "expected": expected},
                        src.read_text(encoding="utf-8"),
                        {"error": "stdout mismatch", "diff": err0,
                         "out": actual},
                    ),
                    args.temperature, system=system,
                )
            except Exception as e:  # noqa: BLE001
                row.update(ok=False, after_err=f"API {type(e).__name__}: {e}")
                rows.append(row)
                print(f"{tid} {sdir.name}: API error {e}")
                continue
            fixed, _ = lint_source(extract_ft_repair(raw))
            tmp = sdir / f"_{tid}_repair.ft"
            tmp.write_text(fixed, encoding="utf-8")
            ok1, err1 = grade(tmp, expected)
            tmp.unlink(missing_ok=True)
            row.update(ok=ok1, after_err=err1)
            rows.append(row)
            print(f"{tid} {sdir.name}: {'RESCUED' if ok1 else 'still fail'}"
                  f" | {err1.splitlines()[0] if err1 else ''}")

    n = len(rows)
    rescued = sum(1 for r in rows if r["ok"])
    by_task = {}
    for tid in TASKS:
        sub = [r for r in rows if r["task"] == tid]
        by_task[tid] = {
            "failed_before": len(sub),
            "rescued": sum(1 for r in sub if r["ok"]),
        }
    summary = {
        "model": args.model,
        "prompt": "repair_user_message (line diff + failure-mode checklist)",
        "tasks": list(TASKS),
        "failed_before": n,
        "rescued": rescued,
        "rescue_rate": round(rescued / n, 4) if n else None,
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
