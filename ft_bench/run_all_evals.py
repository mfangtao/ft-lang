"""Run every FT generation-eval suite and print one summary table.

Suites covered (the four families in ft_bench/):
  gen        ft_bench/run_gen.py                     -> gen_results.json
  med..med8  ft_bench/run_med.py ... run_med8.py     -> med*_results.json
  multimodel ft_bench/multimodel/run_multimodel.py   -> multimodel_results.json
  golden     ft_bench/run_golden.py                  -> stdout "golden: N/N"

Each runner executes in a fresh subprocess and rewrites its own
*_results.json (the frozen *_results_firstpass.json records are never
touched — those runners only create them when missing). The table below
aggregates the per-language ok/total the runners just produced.

Usage:
    python ft_bench/run_all_evals.py

Prints one PASS/FAIL summary table and exits 0 iff every suite is fully
green in every language it checks (ft / python / javascript).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "ft_bench"
PY = sys.executable

# (label, runner argv, results JSON path or None) — None means parse stdout
SUITES: list[tuple[str, list[str], Path | None]] = [
    ("gen", [str(BENCH / "run_gen.py")], BENCH / "gen_results.json"),
    ("med", [str(BENCH / "run_med.py")], BENCH / "med_results.json"),
    ("med2", [str(BENCH / "run_med2.py")], BENCH / "med2_results.json"),
    ("med3", [str(BENCH / "run_med3.py")], BENCH / "med3_results.json"),
    ("med4", [str(BENCH / "run_med4.py")], BENCH / "med4_results.json"),
    ("med5", [str(BENCH / "run_med5.py")], BENCH / "med5_results.json"),
    ("med6", [str(BENCH / "run_med6.py")], BENCH / "med6_results.json"),
    ("med7", [str(BENCH / "run_med7.py")], BENCH / "med7_results.json"),
    ("med8", [str(BENCH / "run_med8.py")], BENCH / "med8_results.json"),
    ("multimodel", [str(BENCH / "multimodel" / "run_multimodel.py")],
     BENCH / "multimodel" / "multimodel_results.json"),
    ("golden", [str(BENCH / "run_golden.py")], None),
]

LANGS = ("ft", "python", "javascript")
GOLDEN_RE = re.compile(r"golden:\s*(\d+)\s*/\s*(\d+)")


def read_summary(path: Path) -> dict[str, tuple[int, int]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, tuple[int, int]] = {}
    for lang, s in data.get("summary", {}).items():
        out[lang] = (int(s.get("ok", 0)), int(s.get("total", 0)))
    return out


def run_suite(label: str, argv: list[str], res: Path | None) -> dict:
    r = subprocess.run([PY, *argv], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=str(ROOT))
    record: dict = {"suite": label, "rc": r.returncode, "langs": {},
                    "error": ""}
    tail = (r.stdout or "").strip().splitlines()[-3:]
    if res is not None:
        try:
            record["langs"] = read_summary(res)
        except Exception as e:
            record["error"] = f"results unreadable: {e}"
            record["tail"] = tail
            return record
    else:
        m = GOLDEN_RE.search(r.stdout or "")
        if not m:
            record["error"] = "no 'golden: N/N' line in output"
            record["tail"] = tail
            return record
        record["langs"] = {"ft": (int(m.group(1)), int(m.group(2)))}
    if r.returncode != 0 and not record["error"]:
        record["error"] = f"runner exit {r.returncode}"
        record["tail"] = tail
    return record


def fmt_cell(t: tuple[int, int] | None) -> str:
    if t is None:
        return "-"
    ok, total = t
    return f"{ok}/{total}"


def suite_green(rec: dict) -> bool:
    langs = rec["langs"]
    if rec["error"] or not langs:
        return False
    return all(ok == total for ok, total in langs.values())


def main() -> int:
    records = [run_suite(label, argv, res) for label, argv, res in SUITES]

    widths = (12, 5, 9, 9, 9, 7)
    header = ("suite", "N", "ft", "python", "js", "status")
    print("FT eval kit — all suites")
    print("  ".join(h.ljust(w) for h, w in zip(header, widths)))
    print("-" * (sum(widths) + 2 * (len(widths) - 1)))

    tot = {lang: [0, 0] for lang in LANGS}  # [ok, total]
    all_green = True
    for rec in records:
        langs = rec["langs"]
        n = max((t for _, t in langs.values()), default=0)
        cells = []
        for lang in LANGS:
            t = langs.get(lang)
            cells.append(fmt_cell(t))
            if t is not None:
                tot[lang][0] += t[0]
                tot[lang][1] += t[1]
        green = suite_green(rec)
        all_green = all_green and green
        status = "PASS" if green else "FAIL"
        row = (rec["suite"], str(n) if n else "-", *cells, status)
        print("  ".join(c.ljust(w) for c, w in zip(row, widths)))
        if not green:
            note = rec["error"] or "not all green"
            print(f"    ! {note}")
            for line in rec.get("tail", []):
                print(f"      {line}")

    print("-" * (sum(widths) + 2 * (len(widths) - 1)))
    n_all = max((t for _, t in tot.values() if t), default=0)
    total_row = ("ALL", str(n_all) if n_all else "-",
                 fmt_cell(tuple(tot["ft"]) if tot["ft"][1] else None),
                 fmt_cell(tuple(tot["python"]) if tot["python"][1] else None),
                 fmt_cell(tuple(tot["javascript"]) if tot["javascript"][1] else None),
                 "PASS" if all_green else "FAIL")
    print("  ".join(c.ljust(w) for c, w in zip(total_row, widths)))
    return 0 if all_green else 1


if __name__ == "__main__":
    raise SystemExit(main())
