"""Batch-score activated Ark Doubao models on multimodel (AGENT_CARD + thinking off)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
MM = ROOT / "ft_bench" / "multimodel"

MODELS = [
    "doubao-seed-2-1-pro-260915",
    "doubao-seed-2-1-pro-260628",
    "doubao-seed-2-1-turbo-260628",
    "doubao-seed-2-0-pro-260215",
    "doubao-seed-2-0-mini-260428",
    "doubao-seed-evolving",
]


def main() -> int:
    env = os.environ.copy()
    env["DEEPSEEK_API_KEY"] = env.get("DEEPSEEK_API_KEY") or env.get("ARK_API_KEY", "")
    env["DEEPSEEK_BASE"] = env.get("DEEPSEEK_BASE", "https://ark.cn-beijing.volces.com/api/v3")
    if not env["DEEPSEEK_API_KEY"]:
        print("need DEEPSEEK_API_KEY", file=sys.stderr)
        return 2

    summary = []
    for model in MODELS:
        vendor = "ark_" + model.replace(".", "_").replace("-", "_")
        print(f"\n===== {model} =====", flush=True)
        r1 = subprocess.run(
            [PY, str(MM / "score_vendor.py"), "--vendor", vendor, "--model", model, "--card"],
            cwd=str(ROOT), env=env,
        )
        sol = MM / "vendors" / vendor / "solutions"
        out = MM / "vendors" / vendor / "results.json"
        r2 = subprocess.run(
            [PY, str(MM / "run_multimodel.py"), "--solutions", str(sol), "--out", str(out)],
            cwd=str(ROOT), env=env,
        )
        ok = total = -1
        if out.exists():
            data = json.loads(out.read_text(encoding="utf-8"))
            # format may be {ft:{ok,total}} or {rows:[...]}
            if "ft" in data:
                ok, total = data["ft"]["ok"], data["ft"]["total"]
            elif "rows" in data:
                rows = data["rows"]
                ok = sum(1 for x in rows if x.get("ok"))
                total = len(rows)
        summary.append({"model": model, "ok": ok, "total": total, "vendor": vendor})
        print(f"RESULT {model}: {ok}/{total}", flush=True)

    print("\n=== DOUBAO MULTIMODEL SUMMARY ===")
    for s in summary:
        print(f"{s['ok']:>2}/{s['total']:<2}  {s['model']}")
    (MM / "vendors" / "ark_doubao_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
