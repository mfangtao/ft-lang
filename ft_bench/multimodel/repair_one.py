"""One extra repair turn using current failure + expected."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MM = Path(__file__).resolve().parent
sys.path.insert(0, str(MM))
from score_vendor import api_chat, extract_ft

vendor = sys.argv[1]
model = sys.argv[2]
tid = sys.argv[3]
api_key = os.environ["DEEPSEEK_API_KEY"]
base = os.environ.get("DEEPSEEK_BASE", "https://api.deepseek.com")
os.environ["DEEPSEEK_BASE"] = base

card = (ROOT / "ft_docs" / "AGENT_CARD.md").read_text(encoding="utf-8")
sys_msg = "You write FT only. One fenced code block. No prose.\n\n" + card
prompt = (MM / tid / "prompt.md").read_text(encoding="utf-8")
expected = (MM / tid / "expected.txt").read_text(encoding="utf-8")
vdir = MM / "vendors" / vendor
src = (vdir / "solutions_fix" / f"{tid}.ft").read_text(encoding="utf-8")

raw = api_chat(
    api_key, model,
    "Fix this FT program so stdout matches EXPECTED exactly.\n"
    "Use `F name(...){ ... }` block bodies — never `=cond?x:{...}`.\n"
    f"## Task\n{prompt}\n## Source\n```\n{src}\n```\n## EXPECTED\n```\n{expected}\n```\n",
    0.2, system=sys_msg,
)
(vdir / "solutions_fix" / f"{tid}.ft").write_text(extract_ft(raw), encoding="utf-8")

subprocess.run(
    [sys.executable, str(MM / "run_multimodel.py"),
     "--solutions", str(vdir / "solutions_fix"),
     "--out", str(vdir / "results_repair2.json")],
    cwd=str(ROOT),
)
data = json.loads((vdir / "results_repair2.json").read_text())
print(data.get("summary"))
