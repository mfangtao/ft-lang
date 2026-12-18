"""Run medium generation benchmark v2 (post short-circuit fix): 4 new one-shot tasks.

Protocol: every FT/Py file was written COMPLETE before the first execution below.
Failures on that first run count against first-pass. See ft_bench/med_report_v2.md.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft_bench.med2_tasks import TASKS  # noqa: E402

MED = ROOT / "ft_bench" / "med2"
PYTHON = os.environ.get("MIMO_PYTHON") or sys.executable


def norm(s: str) -> str:
    return "".join(s.split())


def run_ft(path: Path) -> str:
    import contextlib
    import io

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        from ft.api import run_file

        run_file(str(path))
    return buf.getvalue()


def run_py(path: Path) -> str:
    r = subprocess.run(
        [PYTHON, str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(ROOT),
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr or r.stdout)
    return r.stdout


def main() -> None:
    rows = []
    for task in TASKS:
        for lang, runner, ext in (("ft", run_ft, ".ft"), ("python", run_py, ".py")):
            path = MED / f"{task['id']}{ext}"
            if not path.exists():
                rows.append(
                    {
                        "id": task["id"],
                        "lang": lang,
                        "ok": False,
                        "error": "missing",
                        "chars": 0,
                        "lines": 0,
                    }
                )
                print(task["id"], lang, "FAIL missing")
                continue
            src = path.read_text(encoding="utf-8")
            out = ""
            try:
                out = runner(path)
                nout = norm(out)
                ok = all(norm(c) in nout for c in task["checks"])
                err = "" if ok else f"checks failed, out={out!r}"
            except Exception as e:
                ok = False
                err = f"{type(e).__name__}: {e}"
            rows.append(
                {
                    "id": task["id"],
                    "lang": lang,
                    "ok": ok,
                    "error": err,
                    "chars": len(src),
                    "lines": src.count("\n") + (0 if src.endswith("\n") else 1),
                    "src": src,
                    "out": out,
                }
            )
            print(task["id"], lang, "OK" if ok else "FAIL", err[:120])

    payload = [
        {"id": r["id"], "lang": r["lang"], "text": r.get("src", "")}
        for r in rows
        if r.get("src") is not None
    ]
    (ROOT / "ft_bench" / "med2_payload.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )

    summary = {}
    for r in rows:
        s = summary.setdefault(r["lang"], {"ok": 0, "total": 0})
        s["total"] += 1
        if r["ok"]:
            s["ok"] += 1
    results = {
        "summary": summary,
        "rows": [{k: v for k, v in r.items() if k not in ("src", "out")} for r in rows],
    }
    (ROOT / "ft_bench" / "med2_results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    fp = ROOT / "ft_bench" / "med2_results_firstpass.json"
    if not fp.exists():
        fp.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
