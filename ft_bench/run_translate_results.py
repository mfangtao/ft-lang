"""Run the translate suite: 5 Python samples translated → run vs Python stdout.

Each `ft_bench/translate/sN.py` is translated with `ft.translate`, executed on
the VM, and compared byte-for-byte (after rstrip) against the real Python run.
Prints a PASS/FAIL table + N/N summary; persists `translate_results.json` so
`ft stats` surfaces the suite alongside gen/med*/golden (ROADMAP30_J #290).
Exit non-zero if any sample fails.
"""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SAMPLES = ROOT / "ft_bench" / "translate"
PY = sys.executable


def run_py(path: Path) -> str:
    return subprocess.run(
        [PY, str(path)], capture_output=True, text=True, encoding="utf-8"
    ).stdout.strip()


def run_ft(py_src: str) -> str:
    from ft.api import run
    from ft.translate import translate_source

    ft_src = translate_source(py_src)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(ft_src)
    return buf.getvalue().strip()


def main() -> int:
    cases = sorted(SAMPLES.glob("s*.py"))
    if not cases:
        print("no translate samples found", file=sys.stderr)
        return 1
    passed = 0
    rows = []
    for py in cases:
        name = py.stem
        try:
            want = run_py(py)
            got = run_ft(py.read_text(encoding="utf-8"))
            if got == want:
                passed += 1
                rows.append((name, "PASS", ""))
            else:
                rows.append((name, "FAIL", f"got={got!r} want={want!r}"))
        except Exception as e:  # noqa: BLE001
            rows.append((name, "FAIL", f"{type(e).__name__}: {e}"))

    for name, status, note in rows:
        print(f"{name:8} {status}  {note}")
    total = len(cases)
    print(f"\ntranslate: {passed}/{total}")
    results = {
        "summary": {"ft": {"ok": passed, "total": total}},
        "rows": [
            {"id": name, "lang": "ft", "ok": status == "PASS", "error": note}
            for name, status, note in rows
        ],
    }
    (ROOT / "ft_bench" / "translate_results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
