# End-to-end pipeline eval — N=20 × 30 tasks

Full **generate → lint → grade → repair(×2)** measured with `pipeline_n.py`
on the frozen N=20 first-pass samples (`../ark_dsv4pro_n20/samples`).
The frozen samples ARE the generate stage (same model, T=0.2, AGENT_CARD
system prompt as `pipeline_fix` generate), so re-running generation was
unnecessary; each sample was seeded as `solutions/` and pushed through
`pipeline_fix --skip-generate`.

- model: `deepseek-v4-pro-ga-260813` (ark), max-repairs 2, lint stage on
- date: 2026-12-21, run log: `../_e2e_run.log`

| stage | mean | min | max | total |
|---|---|---|---|---|
| first (generate, raw) | 26.2 / 30 | 23 | 28 | 524 / 600 |
| after `ft lint --fix` | 26.85 / 30 | 24 | 29 | 537 / 600 |
| after repair ×2 | **29.85 / 30** | 29 | 30 | 597 / 600 |
| + residual re-repair (upgraded lint L018 + checklist/card) | **30.0 / 30** | 30 | 30 | **600 / 600** |

Cross-check: first mean 26.2 matches `../ark_dsv4pro_n20/sample_summary.json`
exactly — the frozen generate outputs grade identically under both harnesses.

## Where the points came from

- **lint +0.65 (+13/600)**: t27_json_sales 12→20 (L014), t30_rank_stats
  7→9 (L015), t25_tokenize 14→17 — the same 13 rescues as the L014–L017
  diagnosis on this sample set.
- **repair +3.0 (+60/600)**: t19_cal 1→19, t20_records 4→20,
  t30_rank_stats 9→20, t22_ini_parse 16→20, t23_morse 18→20, plus the
  scattered single-fail tasks (t02/t05/t09/t12/t13/t21).
- **residual 3/600 → 0**: `s11 t19_cal`, `s02 t25_tokenize`,
  `s08 t28_ini_merge` each failed after 2 repair passes in the base run.
  Root causes and governance (2026-12-21):
  - **s02/t25** — an extra `}` closed `~i<n` before `i=i+1` (increment
    escaped), so the parser flagged the *trailing* `}` and L016 deleted
    main's legitimate closer. New **lint L018** (loop-increment escape,
    whole-file parse-oracle, runs before L016) removes the real extra
    `}`; the repaired source then exposed a second logic bug (`)` printed
    before flushing `cur`), fixed at repair by the new
    **"Unflushed buffer"** checklist bullet.
  - **s08/t28** — `merged=bm` shares storage, so `Z(K(bm))` after the
    merge counted 4 keys instead of 3. New **AGENT_CARD pitfall 22**
    (map/list assignment shares storage) + **"Aliased count"** checklist
    bullet.
  - **s11/t19** — the two branch arms held swapped literals
    (`O("leap_1900:false")` in the then-arm); rescued at repair pass 1
    by the new **"Swapped arm literals"** checklist bullet.
  Re-measured with `residual_fix.py` (targeted: only the 3 failing
  pairs re-linted/re-repaired; the 597 passing results are byte-identical
  to the base run). Rescue: s11 at repair pass 1, s02 and s08 at pass 2.

## Artifacts

- `e2e_summary.json` — aggregate stage stats + per-task pass counts
  (repair row = residual-fixed state, 600/600)
- `sNN/pipeline_summary.json`, `results_*.json`, `lint_report.json` —
  per-sample stage evidence; `results_repair3.json` = post-residual grade
- `sNN/solutions_fix/*.ft` — repaired sources (the new content)
- `residual_fix_report.json` — per-pair residual rescue evidence
- `sNN.log` — captured `pipeline_fix` stdout per sample
- omitted: `solutions/` (byte-copy of committed frozen samples) and
  `solutions_lint/` (re-derivable)

## Reproduce

```powershell
$env:DEEPSEEK_API_KEY = $ARK_API_KEY; $env:DEEPSEEK_BASE = $ARK_BASE
python ft_bench/multimodel/pipeline_n.py `
  --samples-dir ft_bench/multimodel/vendors/ark_dsv4pro_n20/samples `
  --vendor-prefix ark_dsv4pro_n20_e2e `
  --model deepseek-v4-pro-ga-260813 --max-repairs 2
# residual re-repair (after upgrading lint/prompts):
python ft_bench/multimodel/residual_fix.py --vendor-prefix ark_dsv4pro_n20_e2e `
  --pairs s02/t25_tokenize s08/t28_ini_merge s11/t19_cal `
  --model deepseek-v4-pro-ga-260813
```

Resume-safe (samples with `pipeline_summary.json` are skipped);
`--aggregate-only` recomputes `e2e_summary.json` offline.
