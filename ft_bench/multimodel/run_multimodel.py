"""Grade FT solutions against `expected.txt` for the multi-model kit.

Usage:
    python ft_bench/multimodel/run_multimodel.py
        grade gold.ft in each task dir (default)

    python ft_bench/multimodel/run_multimodel.py --solutions DIR
        grade DIR/<task_id>.ft instead (for a vendor / self-eval set)

    python ft_bench/multimodel/run_multimodel.py --freeze PATH
        also copy every graded .ft into PATH/ before running
        (the one-shot freeze step; do this BEFORE any repair)

Writes `multimodel_results.json` next to this script. If
`multimodel_results_firstpass.json` does not exist yet, it is written too
(that is the frozen honest first-pass record).

Grading: exact match of normalized stdout vs expected.txt
(CRLF->LF, single trailing newline stripped). Also reports per-line hits
for diagnostics; those do not affect pass/fail.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from ft_bench.multimodel.multimodel_tasks import TASKS  # noqa: E402


def norm_text(s: str) -> str:
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    if s.endswith("\n"):
        s = s[:-1]
    return s


def run_ft(path: Path) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        from ft.api import run_file

        run_file(str(path))
    return buf.getvalue()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--solutions", type=Path, default=None,
                    help="dir holding <task_id>.ft (default: gold.ft beside each prompt)")
    ap.add_argument("--freeze", type=Path, default=None,
                    help="copy each graded .ft here before running")
    ap.add_argument("--out", type=Path, default=HERE / "multimodel_results.json")
    args = ap.parse_args()

    sol_dir = args.solutions
    rows = []
    for task in TASKS:
        tid = task["id"]
        tdir = HERE / tid
        exp = tdir / "expected.txt"
        if sol_dir is not None:
            src = sol_dir / f"{tid}.ft"
        else:
            src = tdir / "gold.ft"
        if not exp.exists():
            rows.append({"id": tid, "ok": False, "error": "missing expected.txt"})
            print(f"{tid:22} FAIL missing expected.txt")
            continue
        if not src.exists():
            rows.append({"id": tid, "ok": False, "error": f"missing {src.name}"})
            print(f"{tid:22} FAIL missing {src.name}")
            continue

        if args.freeze is not None:
            args.freeze.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, args.freeze / f"{tid}.ft")

        text = src.read_text(encoding="utf-8")
        expected = norm_text(exp.read_text(encoding="utf-8"))
        try:
            out = norm_text(run_ft(src))
            ok = out == expected
            exp_lines = expected.split("\n") if expected else []
            got_lines = out.split("\n") if out else []
            hits = sum(1 for i, ln in enumerate(exp_lines)
                       if i < len(got_lines) and got_lines[i] == ln)
            err = "" if ok else (
                f"stdout mismatch ({hits}/{len(exp_lines)} lines match)"
            )
            # line-level diff feeds the repair turn (pipeline_fix)
            diff = ""
            if not ok:
                parts = []
                for i in range(max(len(exp_lines), len(got_lines))):
                    e = exp_lines[i] if i < len(exp_lines) else "<missing>"
                    g = got_lines[i] if i < len(got_lines) else "<missing>"
                    if e != g:
                        parts.append(f"L{i + 1}: expected={e!r} got={g!r}")
                    if len(parts) >= 12:
                        parts.append("... (diff truncated)")
                        break
                diff = "\n".join(parts)
        except Exception as e:
            out, ok, hits = "", False, 0
            err = f"{type(e).__name__}: {e}"
            diff = ""
        rows.append({
            "id": tid, "ok": ok, "error": err, "diff": diff,
            "chars": len(text), "lines": text.count("\n") + (0 if text.endswith("\n") else 1),
            "src": text, "out": out,
        })
        print(f"{tid:22} {'OK' if ok else 'FAIL'} {err}")

    payload = [{"id": r["id"], "lang": "ft", "text": r.get("src", "")} for r in rows if "src" in r]
    (HERE / "multimodel_payload.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    n_ok = sum(1 for r in rows if r["ok"])
    results = {
        "summary": {"ft": {"ok": n_ok, "total": len(rows)}},
        # `out` is kept: pipeline_fix's repair turn shows actual stdout as
        # evidence. `src` stays out (large, and repair re-reads the file).
        "rows": [{k: v for k, v in r.items() if k != "src"} for r in rows],
    }
    args.out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    fp = HERE / "multimodel_results_firstpass.json"
    if not fp.exists():
        fp.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(results["summary"], indent=2))
    return 0 if n_ok == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
