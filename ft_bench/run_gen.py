"""Run generation benchmark: execute all gen solutions, count tokens, score first-try."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft_bench.gen_tasks import TASKS  # noqa: E402
from ft.api import run as ft_run  # noqa: E402

GEN = ROOT / "ft_bench" / "gen"
NODE = os.environ.get("MIMO_NODE") or "node"
PYTHON = os.environ.get("MIMO_PYTHON") or sys.executable


def norm(s: str) -> str:
    """Whitespace-insensitive match space (spaces, tabs, newlines all ignored)."""
    return "".join(s.split())


def run_ft(path: Path) -> str:
    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        ft_run(path.read_text(encoding="utf-8"))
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


def run_js(path: Path) -> str:
    r = subprocess.run(
        [NODE, str(path)],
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
        for lang, runner in (("ft", run_ft), ("python", run_py), ("javascript", run_js)):
            ext = {"ft": ".ft", "python": ".py", "javascript": ".js"}[lang]
            path = GEN / f"{task['id']}{ext}"
            if not path.exists():
                rows.append({"id": task["id"], "lang": lang, "ok": False, "error": "missing", "chars": 0})
                continue
            src = path.read_text(encoding="utf-8")
            try:
                out = runner(path)
                nout = norm(out)
                ok = all(norm(c) in nout for c in task["checks"])
                err = "" if ok else f"checks failed, out={out!r}"
            except Exception as e:
                ok = False
                err = str(e)
            rows.append({
                "id": task["id"],
                "lang": lang,
                "ok": ok,
                "error": err,
                "chars": len(src),
                "src": src,
            })
        print(task["id"], "done")

    # token count via node
    payload = [{"id": r["id"], "lang": r["lang"], "text": r.get("src", "")} for r in rows if r.get("src")]
    (ROOT / "ft_bench" / "gen_payload.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    summary = {}
    for r in rows:
        s = summary.setdefault(r["lang"], {"ok": 0, "total": 0})
        s["total"] += 1
        if r["ok"]:
            s["ok"] += 1
    results = {"summary": summary, "rows": [{k: v for k, v in r.items() if k != "src"} for r in rows]}
    (ROOT / "ft_bench" / "gen_results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    # Snapshot the earliest full run as the "first pass" record; repair-cost
    # accounting in count_gen.mjs reads this file.
    fp = ROOT / "ft_bench" / "gen_results_firstpass.json"
    if not fp.exists():
        fp.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
