"""Probe which Ark chat models are activated (tiny request each)."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KEY = os.environ["DEEPSEEK_API_KEY"]
BASE = os.environ.get("DEEPSEEK_BASE", "https://ark.cn-beijing.volces.com/api/v3")


def probe(model: str) -> str:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": "hi"}],
        "max_tokens": 8,
        "thinking": {"type": "disabled"},
    }
    req = urllib.request.Request(
        BASE.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            json.loads(resp.read().decode())
            return "OK"
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="replace")
        if "ModelNotOpen" in raw:
            return "NOT_OPEN"
        if "NotFound" in raw or "does not exist" in raw:
            return "NOT_FOUND"
        return f"HTTP{e.code}"
    except Exception as e:
        return f"ERR:{type(e).__name__}"


def main() -> int:
    models = json.loads((ROOT / "ft_bench/multimodel/_ark_models.json").read_text())["data"]
    chat = [m["id"] for m in models if "chat/completions" in (m.get("api_supported") or {})]
    print(f"{'status':10} model")
    ok, other = [], {}
    for mid in chat:
        st = probe(mid)
        print(f"{st:10} {mid}")
        if st == "OK":
            ok.append(mid)
        else:
            other.setdefault(st, []).append(mid)
    print("\n=== ACTIVATED ===")
    for m in ok:
        print(m)
    print(f"activated={len(ok)} / {len(chat)}")
    out = ROOT / "ft_bench/multimodel/vendors/ark_available.json"
    out.write_text(json.dumps({"activated": ok, "other": other}, indent=2), encoding="utf-8")
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
