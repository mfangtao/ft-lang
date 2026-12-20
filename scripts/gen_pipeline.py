#!/usr/bin/env python3
"""Official generate→grade→repair entry for any .ft task dir.

Wraps `ft_bench/multimodel/pipeline_fix.py`. See docs/GEN_PIPELINE.md.

A task dir is:
  <task_id>/
    prompt.md      # contract handed to the model
    expected.txt   # exact stdout oracle (CRLF→LF, one trailing newline stripped)
    gold.ft        # optional reference solution

Examples
--------
# 1) Multimodel kit (20 built-in tasks)
$env:DEEPSEEK_API_KEY = "..."
$env:DEEPSEEK_BASE    = "https://ark.cn-beijing.volces.com/api/v3"   # or DeepSeek
python scripts/gen_pipeline.py --vendor my_model --model deepseek-v4-pro-ga-260813

# 2) Your own task folder (one task; copy examples/gentask/ and edit)
python scripts/gen_pipeline.py --task-dir examples/gentask --vendor me --model MODEL

# 3) A root of many task folders + 2 repair passes (default)
python scripts/gen_pipeline.py --tasks-root ft_bench/multimodel --vendor me --model MODEL

# 4) First-pass already frozen — only grade + repair
python scripts/gen_pipeline.py --vendor me --model MODEL --skip-generate

Artifacts land in ft_bench/multimodel/vendors/<vendor>/:
  solutions/  solutions_lint/  solutions_fix/
  lint_report.json  results_first.json  results_lint.json  results_repairN.json
  pipeline_summary.json

Stage order: generate → lint --fix → grade → repair. The frozen raw
solutions/ keeps the honest first-pass number; solutions_lint/ is the
oracle-free canonicalized gate that feeds repair. Pass --no-lint for the
old generate→grade→repair order.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIPELINE = ROOT / "ft_bench" / "multimodel" / "pipeline_fix.py"


def main() -> int:
    ap = argparse.ArgumentParser(
        description="generate → grade exact → repair (official FT generation protocol)")
    ap.add_argument("--vendor", required=True, help="output dir name under vendors/")
    ap.add_argument("--model", required=True, help="API model id")
    ap.add_argument("--temperature", type=float, default=0.2)
    ap.add_argument("--max-repairs", type=int, default=2)
    ap.add_argument("--skip-generate", action="store_true")
    ap.add_argument("--no-lint", action="store_true",
                    help="skip the lint stage (old generate→grade→repair order)")
    ap.add_argument("--task-dir", type=Path, default=None,
                    help="single task dir (prompt.md + expected.txt)")
    ap.add_argument("--tasks-root", type=Path, default=None,
                    help="root of task dirs (default: ft_bench/multimodel)")
    ap.add_argument("--api-key-env", default="DEEPSEEK_API_KEY",
                    help="env var holding the API key (default DEEPSEEK_API_KEY)")
    ap.add_argument("--base-env", default="DEEPSEEK_BASE",
                    help="env var holding the OpenAI-compatible base URL")
    args = ap.parse_args()

    if args.task_dir is not None:
        tasks_root = args.task_dir.resolve()
    elif args.tasks_root is not None:
        tasks_root = args.tasks_root.resolve()
    else:
        tasks_root = ROOT / "ft_bench" / "multimodel"

    if not (tasks_root / "prompt.md").exists() and not any(
        (d / "prompt.md").exists() for d in tasks_root.iterdir() if d.is_dir()
    ):
        print(f"no prompt.md under {tasks_root}", file=sys.stderr)
        return 2

    # Forward the key under the names pipeline_fix / score_vendor read.
    key = os.environ.get(args.api_key_env) or os.environ.get("DEEPSEEK_API_KEY") \
        or os.environ.get("OPENAI_API_KEY") or ""
    if not key:
        print(f"set {args.api_key_env} (or DEEPSEEK_API_KEY / OPENAI_API_KEY)",
              file=sys.stderr)
        return 2
    env = os.environ.copy()
    env["DEEPSEEK_API_KEY"] = key
    if args.base_env in os.environ and not os.environ.get("DEEPSEEK_BASE"):
        env["DEEPSEEK_BASE"] = os.environ[args.base_env]

    cmd = [
        sys.executable, str(PIPELINE),
        "--vendor", args.vendor,
        "--model", args.model,
        "--temperature", str(args.temperature),
        "--max-repairs", str(args.max_repairs),
        "--tasks-root", str(tasks_root),
    ]
    if args.skip_generate:
        cmd.append("--skip-generate")
    if args.no_lint:
        cmd.append("--no-lint")

    print("gen_pipeline →", " ".join(cmd[2:]))
    r = subprocess.run(cmd, cwd=str(ROOT), env=env)
    summary = ROOT / "ft_bench" / "multimodel" / "vendors" / args.vendor / "pipeline_summary.json"
    if summary.exists():
        print("\n--- pipeline_summary.json ---")
        print(summary.read_text(encoding="utf-8"))
    return r.returncode


if __name__ == "__main__":
    raise SystemExit(main())
