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
| after repair ×2 | **29.85 / 30** | 29 | 30 | **597 / 600** |

Cross-check: first mean 26.2 matches `../ark_dsv4pro_n20/sample_summary.json`
exactly — the frozen generate outputs grade identically under both harnesses.

## Where the points came from

- **lint +0.65 (+13/600)**: t27_json_sales 12→20 (L014), t30_rank_stats
  7→9 (L015), t25_tokenize 14→17 — the same 13 rescues as the L014–L017
  diagnosis on this sample set.
- **repair +3.0 (+60/600)**: t19_cal 1→19, t20_records 4→20,
  t30_rank_stats 9→20, t22_ini_parse 16→20, t23_morse 18→20, plus the
  scattered single-fail tasks (t02/t05/t09/t12/t13/t21).
- **residual 3/600**: `s11 t19_cal`, `s02 t25_tokenize`, `s08 t28_ini_merge`
  — each still failing after 2 repair passes (candidates for the next
  lint/repair-governance increment).

## Artifacts

- `e2e_summary.json` — aggregate stage stats + per-task pass counts
- `sNN/pipeline_summary.json`, `results_*.json`, `lint_report.json` —
  per-sample stage evidence
- `sNN/solutions_fix/*.ft` — repaired sources (the new content)
- `sNN.log` — captured `pipeline_fix` stdout per sample
- omitted: `solutions/` (byte-copy of committed frozen samples) and
  `solutions_lint/` (deterministic lint of those, re-derivable)

## Reproduce

```powershell
$env:DEEPSEEK_API_KEY = $ARK_API_KEY; $env:DEEPSEEK_BASE = $ARK_BASE
python ft_bench/multimodel/pipeline_n.py `
  --samples-dir ft_bench/multimodel/vendors/ark_dsv4pro_n20/samples `
  --vendor-prefix ark_dsv4pro_n20_e2e `
  --model deepseek-v4-pro-ga-260813 --max-repairs 2
```

Resume-safe (samples with `pipeline_summary.json` are skipped);
`--aggregate-only` recomputes `e2e_summary.json` offline.
