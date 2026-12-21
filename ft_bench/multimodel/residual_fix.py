"""Re-repair the residual e2e failures with the upgraded lint + prompts.

The N=20 x 30 end-to-end run (`pipeline_n.py`) left 3 residuals
(s11/t19_cal, s02/t25_tokenize, s08/t28_ini_merge). This tool applies
the governance upgrades to exactly those pairs — L018 (loop-increment
escape) in lint, the AGENT_CARD aliasing pitfall, and the three new
REPAIR_CHECKLIST bullets — without re-rolling the 597 already-passing
results (a full pipeline re-run would re-repair those stochastically and
could regress them).

Per pair:
  1. re-lint the frozen first-pass source (deterministic; L018 may fix
     the parse, e.g. s02/t25)
  2. grade the linted source; if it passes, the lint stage rescued it
     (no API)
  3. otherwise run repair passes (API, stuck detection) on the linted
     source with the upgraded prompts
  4. write solutions_fix/<id>.ft + results_repair3.json (full 30-row
     grade) + updated pipeline_summary.json per sample

After all pairs, recompute the aggregate e2e_summary.json.

Usage:
  DEEPSEEK_API_KEY=... DEEPSEEK_BASE=... \
  python ft_bench/multimodel/residual_fix.py \
    --vendor-prefix ark_dsv4pro_n20_e2e \
    --pairs s02/t25_tokenize s08/t28_ini_merge s11/t19_cal \
    --model deepseek-v4-pro-ga-260813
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

from pipeline_fix import (  # noqa: E402
    extract_ft_repair, line_diff, repair_user_message,
)
from score_vendor import api_chat  # noqa: E402


def grade_text(src_text: str, expected: str, tmp: Path) -> tuple[str, str, str]:
    """Run in-memory source from a temp file.

    Returns (status, error, stdout) with pipeline conventions:
      status "ok"           -> error ""
      status "mismatch"     -> error "stdout mismatch (H/N lines match)",
                               detail in the returned diff via grade_row
      status "exception"    -> error "<Type>: <msg>", stdout ""
    """
    from ft.api import run_file  # noqa: PLC0415

    tmp.write_text(src_text, encoding="utf-8")
    exp = expected.replace("\r\n", "\n").replace("\r", "\n")
    if exp.endswith("\n"):
        exp = exp[:-1]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            run_file(str(tmp))
    except Exception as e:  # noqa: BLE001
        return "exception", f"{type(e).__name__}: {e}", ""
    out = buf.getvalue().replace("\r\n", "\n").replace("\r", "\n")
    if out.endswith("\n"):
        out = out[:-1]
    if out == exp:
        return "ok", "", out
    el = exp.split("\n") if exp else []
    gl = out.split("\n") if out else []
    hits = sum(1 for i, ln in enumerate(el)
               if i < len(gl) and gl[i] == ln)
    return "mismatch", f"stdout mismatch ({hits}/{len(el)} lines match)", out


def row_of(status: str, error: str, out: str, expected: str,
           src_text: str) -> dict:
    """Build a results row with pipeline field conventions."""
    exp = expected.replace("\r\n", "\n").replace("\r", "\n")
    if exp.endswith("\n"):
        exp = exp[:-1]
    if status == "ok":
        diff = ""
    elif status == "mismatch":
        diff = line_diff(exp, out)
    else:
        diff, out = "", ""
    return {
        "ok": status == "ok",
        "error": "" if status == "ok" else error,
        "diff": diff,
        "out": out,
        "chars": len(src_text),
        "lines": src_text.count("\n") + (0 if src_text.endswith("\n") else 1),
    }


def load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def save_json(p: Path, data: dict) -> None:
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False),
                 encoding="utf-8")


def _norm(text: str) -> str:
    t = text.replace("\r\n", "\n").replace("\r", "\n")
    return t[:-1] if t.endswith("\n") else t


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vendor-prefix", required=True)
    ap.add_argument("--pairs", nargs="+", required=True,
                    help="sample/task ids, e.g. s02/t25_tokenize")
    ap.add_argument("--model", default="deepseek-v4-pro-ga-260813")
    ap.add_argument("--temperature", type=float, default=0.2)
    ap.add_argument("--max-repairs", type=int, default=2)
    ap.add_argument("--tasks-root", type=Path, default=HERE)
    ap.add_argument("--out-root", type=Path, default=None)
    args = ap.parse_args()

    api_key = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("set DEEPSEEK_API_KEY", file=sys.stderr)
        return 2

    card = (ROOT / "ft_docs" / "AGENT_CARD.md").read_text(encoding="utf-8")
    system = (
        "You write programs in FT language only. "
        "Output a single fenced code block or raw .ft source. No prose.\n\n"
        "# FT agent card (authoritative)\n" + card
    )

    from ft.lint import lint_source  # noqa: PLC0415

    out_root = (args.out_root or HERE / "vendors").resolve()
    vdir = out_root / args.vendor_prefix

    pairs = []
    for spec in args.pairs:
        sample, _, tid = spec.partition("/")
        if not tid:
            print(f"bad pair {spec!r}: want sample/task", file=sys.stderr)
            return 2
        pairs.append((sample, tid))

    results: list[dict] = []
    samples_touched: set[str] = set()

    for sample, tid in pairs:
        sdir = vdir / sample
        tdir = args.tasks_root / tid
        prompt = (tdir / "prompt.md").read_text(encoding="utf-8")
        expected = (tdir / "expected.txt").read_text(encoding="utf-8")
        first = (sdir / "solutions" / f"{tid}.ft").read_text(encoding="utf-8")
        tmp = sdir / f"_residual_{tid}.ft"

        print(f"\n=== {sample}/{tid} ===")

        # 1) re-lint the frozen first-pass (deterministic; L018 may fire)
        linted, lint_fixes = lint_source(first)
        (sdir / "solutions_lint").mkdir(parents=True, exist_ok=True)
        (sdir / "solutions_lint" / f"{tid}.ft").write_text(linted,
                                                           encoding="utf-8")
        lint_rules = sorted({f.rule for f in lint_fixes})
        print(f"  lint: {lint_rules or 'no fixes'}")

        # refresh lint_report entry for this task
        lr_path = sdir / "lint_report.json"
        lr = load_json(lr_path) if lr_path.exists() else {}
        if lint_fixes:
            lr[tid] = {"rules": lint_rules, "n_fixes": len(lint_fixes)}
        elif tid in lr:
            del lr[tid]
        save_json(lr_path, lr)

        # 2) grade the linted source
        lint_status, lint_err, lint_out = grade_text(linted, expected, tmp)
        lint_ok = lint_status == "ok"
        print(f"  lint grade: {'PASS' if lint_ok else 'FAIL'}"
              f"{' | ' + lint_err.splitlines()[0] if lint_err else ''}")

        # refresh results_lint row for this task
        rl_path = sdir / "results_lint.json"
        rl = load_json(rl_path)
        for row in rl["rows"]:
            if row["id"] == tid:
                row.update(row_of(lint_status, lint_err, lint_out,
                                  expected, linted))
        rl["summary"]["ft"]["ok"] = sum(1 for r in rl["rows"] if r["ok"])
        save_json(rl_path, rl)

        rescued_by = None
        final_src = linted
        final_ok = lint_ok
        final_err = lint_err
        final_status = lint_status
        passes: dict = {}

        if lint_ok:
            rescued_by = "lint"
            print("  rescued at LINT stage (no API)")
        else:
            # 3) repair passes on the linted source
            src = linted
            status, err, out = lint_status, lint_err, lint_out
            stuck = False
            for pass_no in range(1, max(1, args.max_repairs) + 1):
                if pass_no > 1:
                    status, err, out = grade_text(src, expected, tmp)
                row = {"error": err or "stdout mismatch",
                       "diff": "" if status == "ok" else line_diff(
                           _norm(expected), out),
                       "out": out}
                try:
                    raw = api_chat(
                        api_key, args.model,
                        repair_user_message(
                            {"id": tid, "prompt": prompt,
                             "expected": expected},
                            src, row, stuck=stuck,
                        ),
                        args.temperature, system=system,
                    )
                except Exception as e:  # noqa: BLE001
                    print(f"  repair p{pass_no}: API error {e}")
                    passes[pass_no] = {"ok": False, "error": str(e)}
                    break
                fixed, _ = lint_source(extract_ft_repair(raw))
                status, err, out = grade_text(fixed, expected, tmp)
                ok = status == "ok"
                identical = fixed.strip() == src.strip()
                passes[pass_no] = {"ok": ok, "error": err,
                                   "identical_to_input": identical}
                print(f"  repair p{pass_no}{' [stuck]' if stuck else ''}: "
                      f"{'RESCUED' if ok else 'still fail'}"
                      f"{' | ' + err.splitlines()[0] if err else ''}")
                src = fixed
                final_src = fixed
                final_ok = ok
                final_err = err
                final_status = status
                stuck = identical
                if ok:
                    rescued_by = f"repair pass {pass_no}"
                    break

        tmp.unlink(missing_ok=True)

        # 4) write artifacts
        (sdir / "solutions_fix" / f"{tid}.ft").write_text(final_src,
                                                          encoding="utf-8")
        if final_ok:
            rescued = True
        else:
            rescued = False
        results.append({
            "sample": sample, "task": tid,
            "lint_ok": lint_ok, "lint_rules": lint_rules,
            "rescued": rescued, "rescued_by": rescued_by,
            "final_error": final_err, "passes": passes,
        })
        samples_touched.add(sample)
        print(f"  => {'RESCUED by ' + rescued_by if rescued else 'STILL FAILING'}")

    # 5) re-grade each touched sample's full solutions_fix -> results_repair3
    for sample in sorted(samples_touched):
        sdir = vdir / sample
        tasks_root = args.tasks_root
        # discover task ids from an existing results file
        any_res = next(iter(sorted(sdir.glob("results_*.json"))), None)
        if any_res is None:
            continue
        old = load_json(any_res)
        task_ids = [r["id"] for r in old["rows"]]
        rows = []
        for tid in task_ids:
            f = sdir / "solutions_fix" / f"{tid}.ft"
            tdir = tasks_root / tid
            expected = (tdir / "expected.txt").read_text(encoding="utf-8")
            if not f.exists():
                rows.append({"id": tid, "ok": False,
                             "error": f"missing solutions_fix/{tid}.ft"})
                continue
            src_text = f.read_text(encoding="utf-8")
            status, err, out = grade_text(src_text, expected,
                                          sdir / f"_regrade_{tid}.ft")
            (sdir / f"_regrade_{tid}.ft").unlink(missing_ok=True)
            row = {"id": tid}
            row.update(row_of(status, err, out, expected, src_text))
            rows.append(row)
        ok_n = sum(1 for r in rows if r["ok"])
        save_json(sdir / "results_repair3.json",
                  {"summary": {"ft": {"ok": ok_n, "total": len(rows)}},
                   "rows": rows})
        print(f"{sample}: results_repair3 {ok_n}/{len(rows)}")

        # update pipeline_summary
        ps_path = sdir / "pipeline_summary.json"
        if ps_path.exists():
            ps = load_json(ps_path)
            fails = [r["id"] for r in rows if not r["ok"]]
            ps["repair"] = {"ok": ok_n, "total": len(rows)}
            ps["repair_fails"] = fails
            hist = ps.get("repair_history", [])
            hist.append({"pass": "residual", "ok": ok_n, "total": len(rows),
                        "fails": fails,
                        "note": "re-repair of residual with upgraded "
                                "lint L018 + checklist/card"})
            ps["repair_history"] = hist
            save_json(ps_path, ps)

    # 6) recompute the aggregate e2e_summary
    sys.path.insert(0, str(HERE))
    import pipeline_n  # noqa: PLC0415
    summaries = pipeline_n._load_summaries(vdir)
    if summaries:
        any_results = next(iter(sorted(vdir.glob("*/results_first.json"))),
                           None)
        all_tasks: list[str] = []
        if any_results is not None:
            data = load_json(any_results)
            all_tasks = [r["id"] for r in data.get("rows", [])]
        task_ids: set[str] = set()
        for s in summaries:
            for key in ("first_fails", "lint_fails", "repair_fails"):
                task_ids.update(s.get(key, []))
        for s in summaries:
            s["_all_tasks"] = all_tasks or sorted(task_ids)
        agg = pipeline_n.aggregate(summaries, all_tasks or sorted(task_ids))
        agg["samples_dir"] = str(vdir.parent / "ark_dsv4pro_n20/samples")
        agg["vendor_prefix"] = args.vendor_prefix
        save_json(vdir / "e2e_summary.json", agg)
        stages = agg["stages"]
        print("\n=== e2e aggregate ===")
        print(json.dumps({
            "n_samples": agg["n_samples"],
            "stages": {k: {"mean": v["mean"], "min": v["min"],
                           "max": v["max"], "total_ok": v["total_ok"]}
                       for k, v in stages.items()},
        }, indent=2, ensure_ascii=False))

    # report
    out = vdir / "residual_fix_report.json"
    save_json(out, {"model": args.model, "pairs": args.pairs,
                    "results": results})
    print(f"wrote {out}")
    n = len(results)
    rescued = sum(1 for r in results if r["rescued"])
    print(f"\nresidual rescue: {rescued}/{n}")
    return 0 if rescued == n else 1


if __name__ == "__main__":
    raise SystemExit(main())
