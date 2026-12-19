"""Score a third-party model on ft_bench/multimodel (DeepSeek / OpenAI-compatible).

Usage:
  DEEPSEEK_API_KEY=... python ft_bench/multimodel/score_vendor.py --vendor deepseek

Writes vendor solutions to ft_bench/multimodel/vendors/<vendor>/solutions/.
Never logs the API key.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MM = Path(__file__).resolve().parent
DEFAULT_BASE = os.environ.get("DEEPSEEK_BASE", "https://api.deepseek.com")
DEFAULT_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")


def api_chat(api_key: str, model: str, user: str, temperature: float = 0.2,
             system: str | None = None) -> str:
    url = DEFAULT_BASE.rstrip("/") + "/chat/completions"
    sys_msg = system or (
        "You write programs in FT language only. "
        "Output a single fenced code block or raw .ft source. No prose."
    )
    body = {
        "model": model,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": user},
        ],
    }
    # Ark / DeepSeek reasoning models: prefer no CoT unless caller wants it
    if os.environ.get("FT_ARC_THINKING", "off") == "off":
        body["thinking"] = {"type": "disabled"}
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=600) as resp:
        data = json.loads(resp.read().decode())
    return data["choices"][0]["message"]["content"]


def extract_ft(text: str) -> str:
    # Prefer any fenced block (```ft / ```text / ``` / ~~~)
    m = re.search(r"```[a-zA-Z]*\n(.*?)```", text, re.S)
    if m:
        return m.group(1).strip() + "\n"
    m = re.search(r"~~~[a-zA-Z]*\n(.*?)~~~", text, re.S)
    if m:
        return m.group(1).strip() + "\n"
    return text.strip() + "\n"


def load_tasks() -> list[dict]:
    import importlib.util
    spec = importlib.util.spec_from_file_location("med_tasks", MM / "multimodel_tasks.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.TASKS if hasattr(mod, "TASKS") else []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vendor", default="deepseek")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--temperature", type=float, default=0.2)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--card", action="store_true",
                    help="prepend ft_docs/AGENT_CARD.md to the system prompt")
    args = ap.parse_args()

    api_key = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("error: set DEEPSEEK_API_KEY", file=sys.stderr)
        return 2

    sys_prompt = (
        "You write programs in FT language only. "
        "Output a single fenced code block or raw .ft source. No prose."
    )
    if args.card:
        card = (ROOT / "ft_docs" / "AGENT_CARD.md").read_text(encoding="utf-8")
        sys_prompt += "\n\n# FT agent card (authoritative)\n" + card

    tasks = load_tasks()
    if args.limit:
        tasks = tasks[: args.limit]
    outdir = MM / "vendors" / args.vendor / "solutions"
    outdir.mkdir(parents=True, exist_ok=True)

    n_ok = 0
    for i, t in enumerate(tasks, 1):
        tid = t.get("id") or f"t{i:02d}"
        prompt_path = MM / tid / "prompt.md"
        prompt = prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else str(t.get("prompt", ""))
        print(f"[{i}/{len(tasks)}] {tid} → {args.model} ...", flush=True)
        dest = outdir / f"{tid}.ft"
        if dest.exists() and "api error" not in dest.read_text(encoding="utf-8"):
            print(f"  skip existing {dest.name}")
            continue
        try:
            raw = api_chat(api_key, args.model, prompt, args.temperature, system=sys_prompt)
        except Exception as e:
            print(f"  API error: {e}")
            dest.write_text(f"// api error: {e}\n", encoding="utf-8")
            continue
        src = extract_ft(raw)
        dest.write_text(src, encoding="utf-8")
        print(f"  wrote {len(src)} chars")
        time.sleep(0.2)

    print(f"\nsolutions: {outdir}")
    print("grade with:")
    print(f"  python {MM / 'run_multimodel.py'} --solutions {outdir} --out {MM / 'vendors' / args.vendor}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
