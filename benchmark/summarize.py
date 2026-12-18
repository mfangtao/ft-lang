import json
from pathlib import Path
from collections import defaultdict

rows = json.loads(Path("benchmark/real_tokens.json").read_text(encoding="utf-8"))
tot = defaultdict(lambda: {"o200k": 0, "chars": 0})
by = defaultdict(dict)
for r in rows:
    tot[r["lang"]]["o200k"] += r["o200k"]
    tot[r["lang"]]["chars"] += r["chars"]
    by[r["case"]][r["lang"]] = r["o200k"]

mint = tot["mint"]["o200k"]
print("TOTALS (o200k_base, 6 cases)")
for lang, t in sorted(tot.items(), key=lambda x: x[1]["o200k"]):
    print(f"{lang:12} {t['o200k']:4} tokens  {t['chars']:5} chars  vs_mint={t['o200k']/mint:.3f}")

print()
print("PER CASE")
for case, d in by.items():
    best = min(d, key=d.get)
    print(
        f"{case:12} mint={d['mint']:3} py={d['python']:3} js={d['javascript']:3} "
        f"lua={d['lua']:3} sx={d['sexpr']:3} best={best}"
    )

# markdown
lines = [
    "# Mint Token 实测结果",
    "",
    "计量后端：`gpt-tokenizer` / **o200k_base**（GPT-4o / o-series 同款 BPE）",
    "",
    "## 总计（6 个等价算法）",
    "",
    "| 语言 | Tokens | 字符 | 相对 Mint |",
    "|---|---:|---:|---:|",
]
for lang, t in sorted(tot.items(), key=lambda x: x[1]["o200k"]):
    lines.append(f"| {lang} | {t['o200k']} | {t['chars']} | {t['o200k']/mint:.3f}x |")
lines += ["", "## 分案例", "", "| 案例 | Mint | Python | JS | Lua | S-expr | 最优 |", "|---|---:|---:|---:|---:|---:|---|"]
for case, d in by.items():
    best = min(d, key=d.get)
    lines.append(
        f"| {case} | {d['mint']} | {d['python']} | {d['javascript']} | {d['lua']} | {d['sexpr']} | {best} |"
    )
Path("benchmark/results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\nwrote benchmark/results.md")
