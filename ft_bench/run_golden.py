"""Run the golden suite: ft_examples/golden/*.ft vs *.expected.

Each tiny program's stdout must match its hand-authored .expected file.
Normalization: CRLF->LF and strip trailing newlines on both sides before compare.
Prints a PASS/FAIL table and an N/N summary; exits non-zero if not all pass.
"""
from __future__ import annotations

import contextlib
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

GOLD = ROOT / "ft_examples" / "golden"


def norm(s: str) -> str:
    return s.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")


def run_ft(path: Path) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        from ft.api import run_file

        run_file(str(path))
    return buf.getvalue()


def main() -> int:
    cases = sorted(GOLD.glob("*.ft"))
    if not cases:
        print("no golden cases found", file=sys.stderr)
        return 1
    passed = 0
    rows = []
    for ft in cases:
        exp_path = ft.with_suffix(".expected")
        name = ft.stem
        if not exp_path.exists():
            rows.append((name, "FAIL", "missing .expected"))
            continue
        expected = exp_path.read_text(encoding="utf-8")
        try:
            out = run_ft(ft)
            if norm(out) == norm(expected):
                passed += 1
                rows.append((name, "PASS", ""))
            else:
                rows.append(
                    (name, "FAIL", f"got={norm(out)!r} want={norm(expected)!r}")
                )
        except Exception as e:
            rows.append((name, "FAIL", f"{type(e).__name__}: {e}"))

    for name, status, note in rows:
        print(f"{name:16} {status}  {note}")
    total = len(cases)
    print(f"\ngolden: {passed}/{total}")
    # Persist a results file so `ft stats` (and any *results*.json consumer)
    # can surface the golden suite alongside gen/med*/… (ROADMAP30_I #252).
    import json
    results = {
        "summary": {"ft": {"ok": passed, "total": total}},
        "rows": [
            {"id": name, "lang": "ft", "ok": status == "PASS", "error": note}
            for name, status, note in rows
        ],
    }
    (ROOT / "ft_bench" / "golden_results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
