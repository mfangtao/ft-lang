"""Token measurement for Mint vs other languages.

Metrics:
1. characters / utf-8 bytes — objective
2. lexer tokens (Mint) and whitespace/punct token estimate — objective-ish
3. LLM tokens via tiktoken if available, else calibrated code-BPE estimator

The estimator mimics cl100k/o200k behavior on source code:
- greedy longest match against a piece vocabulary of common code fragments
- leftover identifier/number/text runs split into ~3-char chunks
Calibration notes are in docs/DESIGN.md.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / ".vendor"))

from benchmark.snippets import SNIPPETS  # noqa: E402


# --- optional real tokenizer -----------------------------------------------
def real_token_count(text: str) -> tuple[int, str]:
    try:
        import tiktoken
        enc = tiktoken.get_encoding("o200k_base")
        return len(enc.encode(text)), "tiktoken:o200k_base"
    except Exception:
        pass
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text)), "tiktoken:cl100k_base"
    except Exception:
        return estimate_token_count(text), "estimator:code-bpe-v1"


# --- calibrated estimator ---------------------------------------------------
PIECES = sorted(
    [
        # keywords / common words (usually 1 token each in code)
        "function", "return", "console", "local", "print", "def", "for", "if",
        "else", "elif", "while", "true", "false", "null", "none", "None",
        "True", "False", "const", "let", "var", "class", "this", "self",
        "lambda", "case", "when", "then", "end", "and", "or", "not", "in",
        "range", "split", "string", "pairs", "ipairs", "tostring", "require",
        "from", "import", "dataclass", "str", "int", "float", "bool", "list",
        "dict", "void", "async", "await", "new", "typeof", "instanceof",
        # type-ish and short ids frequent in our snippets
        "fib", "main", "sum", "process", "grade", "fizz", "buzz", "word",
        "count", "greet", "dist", "hello", "range",
        # operators / punctuation clusters (often merged)
        "===", "!==", "==", "!=", "<=", ">=", "&&", "||", "->", "=>",
        "+=", "-=", "*=", "/=", ":=", "::", "...", "++", "--",
        "(", ")", "{", "}", "[", "]", ";", ",", ".", ":", "=", "<", ">",
        "+", "-", "*", "/", "%", "!", "?", "|", "&", "^", "~", "#", "@",
        "'", '"',
    ],
    key=len,
    reverse=True,
)

# multi-char pieces that BPE often merges in English/code
WORD = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
NUM = re.compile(r"\d+")
WS = re.compile(r"\s+")


def estimate_token_count(text: str) -> int:
    """Approximate BPE token count for source code."""
    n = 0
    i = 0
    s = text
    N = len(s)
    while i < N:
        # whitespace: runs often 1 token (or ignored after newline)
        m = WS.match(s, i)
        if m:
            run = m.group(0)
            # count newlines as 0-1, spaces as chunks of 4-8
            n += max(1, (len(run) + 3) // 4) if run.strip() else (1 if "\n" in run else 0)
            if run == "\n":
                n += 0  # newline often part of prior token; keep light
            i = m.end()
            continue
        # words
        m = WORD.match(s, i)
        if m:
            w = m.group(0)
            i = m.end()
            if w in ("fib", "main", "sum", "print", "def", "for", "if", "else",
                     "return", "function", "local", "case", "let", "const", "true",
                     "false", "null", "None", "True", "False", "str", "int", "split",
                     "range", "pair", "dataclass", "class", "self", "this", "void"):
                n += 1
                continue
            # common short words 1 token, else ~3 chars/token
            if len(w) <= 4:
                n += 1
            else:
                n += max(1, (len(w) + 2) // 3)
            continue
        # numbers
        m = NUM.match(s, i)
        if m:
            w = m.group(0)
            i = m.end()
            n += max(1, (len(w) + 2) // 3)
            continue
        # string literal content
        if s[i] in "\"'":
            q = s[i]
            j = i + 1
            while j < N and s[j] != q:
                if s[j] == "\\":
                    j += 1
                j += 1
            inner = s[i + 1 : j]
            # quote tokens + content
            n += 2 + max(1, (len(inner) + 2) // 3) if inner else 2
            i = min(N, j + 1)
            continue
        # operators / punctuation: greedy piece match
        matched = False
        for p in PIECES:
            if s.startswith(p, i):
                n += 1
                i += len(p)
                matched = True
                break
        if not matched:
            n += 1
            i += 1
    return n


def mint_lexer_tokens(src: str) -> int:
    from mint.lexer import tokenize
    return max(0, len(tokenize(src)) - 1)  # minus eof


def measure_text(label: str, text: str) -> dict:
    real_n, backend = real_token_count(text)
    return {
        "label": label,
        "chars": len(text),
        "bytes": len(text.encode("utf-8")),
        "llm_tokens": real_n,
        "backend": backend,
        "chars_per_token": round(len(text) / real_n, 2) if real_n else None,
    }


def main() -> None:
    rows = []
    for name, langs in SNIPPETS.items():
        base = measure_text(f"{name}/mint", langs["mint"])
        base["case"] = name
        base["lang"] = "mint"
        try:
            base["mint_lex"] = mint_lexer_tokens(langs["mint"])
        except Exception:
            base["mint_lex"] = None
        rows.append(base)
        for lang in ("python", "javascript", "lua", "sexpr"):
            m = measure_text(f"{name}/{lang}", langs[lang])
            m["case"] = name
            m["lang"] = lang
            rows.append(m)

    # summary: total tokens per language
    totals: dict[str, dict] = {}
    for r in rows:
        t = totals.setdefault(r["lang"], {"llm_tokens": 0, "chars": 0, "bytes": 0})
        t["llm_tokens"] += r["llm_tokens"]
        t["chars"] += r["chars"]
        t["bytes"] += r["bytes"]

    mint_tok = totals["mint"]["llm_tokens"]
    summary = []
    for lang, t in totals.items():
        summary.append({
            "lang": lang,
            "llm_tokens": t["llm_tokens"],
            "chars": t["chars"],
            "bytes": t["bytes"],
            "vs_mint": round(t["llm_tokens"] / mint_tok, 3),
            "save_vs_mint_pct": round((1 - mint_tok / t["llm_tokens"]) * 100, 1) if t["llm_tokens"] else None,
        })
    summary.sort(key=lambda x: x["llm_tokens"])

    out = {
        "method": {
            "preferred": "tiktoken o200k_base",
            "fallback": "estimator:code-bpe-v1 (calibrated greedy piece match + 3-char id chunks)",
            "note": "If backend starts with estimator, absolute numbers are approximate; ratios across languages remain informative.",
        },
        "totals": summary,
        "cases": rows,
    }

    dest = ROOT / "benchmark" / "results.json"
    dest.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    # markdown report
    lines = [
        "# Token 计量结果",
        "",
        f"后端：`{rows[0]['backend']}`",
        "",
        "## 总计（6 个等价算法片段）",
        "",
        "| 语言 | LLM Tokens | 相对 Mint | 比 Mint 多用 | 字符 |",
        "|---|---:|---:|---:|---:|",
    ]
    for s in summary:
        extra = s["llm_tokens"] - mint_tok
        lines.append(
            f"| {s['lang']} | {s['llm_tokens']} | {s['vs_mint']}x | +{extra} ({s['save_vs_mint_pct']}% mint 节省) | {s['chars']} |"
        )
    lines += ["", "## 分案例", ""]
    lines.append("| 案例 | mint | python | javascript | lua | sexpr | mint 最短? |")
    lines.append("|---|---:|---:|---:|---:|---:|:---:|")
    by_case: dict[str, dict[str, int]] = {}
    for r in rows:
        by_case.setdefault(r["case"], {})[r["lang"]] = r["llm_tokens"]
    for case, d in by_case.items():
        best = min(d, key=d.get)
        lines.append(
            f"| {case} | {d['mint']} | {d['python']} | {d['javascript']} | {d['lua']} | {d['sexpr']} | {best} |"
        )
    md = "\n".join(lines) + "\n"
    (ROOT / "benchmark" / "results.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
