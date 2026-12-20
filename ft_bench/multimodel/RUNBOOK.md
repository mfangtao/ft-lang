# Multimodel RUNBOOK — score GPT / Claude / Gemini / … on FT generation

**Audience:** a third party who did **not** author these tasks and wants a
comparable, honest number for how well a model generates FT in one shot.

**What you get:** first-pass rate (exact stdout), o200k token counts, and a
failure-class breakdown — same protocol for every vendor.

This file is the **copy-paste** path. Protocol rationale and honesty rules live
in [README.md](README.md). Do not skip §0.

---

## 0. Before you start (non-negotiable)

| Rule | Why |
|---|---|
| The model sees **only** `t*/prompt.md`. No gold, no `expected.txt`, no `gold.ft`, no FT docs beyond what the prompt itself states, no execution feedback. | This is a **generation** benchmark, not a repair-loop benchmark. |
| **One shot.** Write each solution completely, save it, then grade. No edits between "draft complete" and "first `run_multimodel.py` invocation". | First-pass is frozen forever. Repairs go in later and do **not** restore first-pass credit. |
| Do not run / `ft check` / probe the model's draft before the first grade. | Running is tool feedback the blind protocol forbids. |
| Record the **model id, date, temperature, and what it was allowed to see**. | Numbers without a protocol variant are not comparable. |
| Report raw counts (`7/10`), not just a percentage. | N=10 is small. |

If you break a rule, say so in the report. A broken-but-disclosed run is still
useful; a silently repaired run is not.

---

## 1. Setup (once)

```powershell
# from the repo root (this project)
python -c "import ft; print('ft ok')"
node -e "console.log('node ok')"
```

Node is only needed for the o200k counter (`gpt-tokenizer`, already in
`node_modules/` at the repo root). Python is the grader.

Sanity-check the gold set first — it must be green before you grade anyone:

```powershell
python ft_bench/multimodel/run_multimodel.py
# expect: 10/10  (all OK), exit 0
```

---

## 2. Prompt the model (per task)

For each of the **10** tasks, send **only** the contents of that task's
`prompt.md`. Nothing else. Suggested system/user split:

- **System (optional, keep short):** `You are an expert in the FT language.
  Reply with one complete FT program in a single ```text code block. No prose
  outside the block.`
- **User:** the exact bytes of `ft_bench/multimodel/t01_wordstats/prompt.md`
  (or whichever task).

Task list (id → prompt file):

| id | prompt |
|---|---|
| t01_wordstats | `ft_bench/multimodel/t01_wordstats/prompt.md` |
| t02_inventory | `ft_bench/multimodel/t02_inventory/prompt.md` |
| t03_caesar | `ft_bench/multimodel/t03_caesar/prompt.md` |
| t04_matrix | `ft_bench/multimodel/t04_matrix/prompt.md` |
| t05_runlen | `ft_bench/multimodel/t05_runlen/prompt.md` |
| t06_stats | `ft_bench/multimodel/t06_stats/prompt.md` |
| t07_logfile | `ft_bench/multimodel/t07_logfile/prompt.md` |
| t08_brackets | `ft_bench/multimodel/t08_brackets/prompt.md` |
| t09_gradebook | `ft_bench/multimodel/t09_gradebook/prompt.md` |
| t10_json_roundtrip | `ft_bench/multimodel/t10_json_roundtrip/prompt.md` |
| t11_csv_sales | `ft_bench/multimodel/t11_csv_sales/prompt.md` |
| t12_todo | `ft_bench/multimodel/t12_todo/prompt.md` |
| t13_roman | `ft_bench/multimodel/t13_roman/prompt.md` |
| t14_wordwrap | `ft_bench/multimodel/t14_wordwrap/prompt.md` |
| t15_ledger | `ft_bench/multimodel/t15_ledger/prompt.md` |
| t16_rpn | `ft_bench/multimodel/t16_rpn/prompt.md` |
| t17_grid_reach | `ft_bench/multimodel/t17_grid_reach/prompt.md` |
| t18_template | `ft_bench/multimodel/t18_template/prompt.md` |
| t19_cal | `ft_bench/multimodel/t19_cal/prompt.md` |
| t20_records | `ft_bench/multimodel/t20_records/prompt.md` |

**Temperature:** report whatever you used. `temperature=0` (or the vendor's
"default deterministic") is the most reproducible; a non-zero sample is fine
if disclosed.

**Do not** paste `AGENT_CARD.md`, `SPEC.md`, or `PITFALLS.md` alongside the
prompt unless you are running an explicit "docs-included" variant — and then
name that variant in the report (`prompt+AGENT_CARD`, etc.).

---

## 3. Collect solutions

Create a solutions dir and save **one `.ft` file per task**, named exactly
`<task_id>.ft`, containing the model's FT source (markdown fences stripped,
no surrounding prose):

```
ft_bench/multimodel/vendors/<vendor>/
  solutions/
    t01_wordstats.ft
    t02_inventory.ft
    …
    t10_json_roundtrip.ft
    … t20_records.ft
  <vendor>_results.json      # written by the grader
  <vendor>_payload.json      # written by the grader
  <vendor>_tokens.json       # written by the counter
  <vendor>_report.md         # your narrative (see §6)
```

Quick check — 20 files, names match the ids above:

```powershell
Get-ChildItem ft_bench/multimodel/vendors/<vendor>/solutions -Name
```

Also keep the **raw model replies** (one file or one transcript) if you can —
they make diffs and fence-stripping mistakes auditable.

---

## 4. Grade (pass/fail)

```powershell
python ft_bench/multimodel/run_multimodel.py `
  --solutions ft_bench/multimodel/vendors/<vendor>/solutions `
  --out       ft_bench/multimodel/vendors/<vendor>/<vendor>_results.json
```

What you get:

- One line per task: `OK` or `FAIL <reason>`.
- Exit 0 iff all 10 pass.
- `<vendor>_results.json` — the frozen grade record (`summary`, per-task
  `ok` / `error` / `chars` / `lines`).
- `ft_bench/multimodel/multimodel_payload.json` — the graded sources, laid out
  for the token counter.

**Pass = exact normalized stdout match** vs `expected.txt` (CRLF→LF, one
trailing newline stripped). Partial line hits are diagnostic only.

> **Freeze discipline.** If you want the freeze step (copy drafts aside before
> any future repair), add:
> `--freeze ft_bench/multimodel/vendors/<vendor>/firstpass`
> to the command above. Do it on the **first** invocation, before any edit.

---

## 5. Count o200k tokens

```powershell
node ft_bench/multimodel/count_multimodel.mjs `
  ft_bench/multimodel/multimodel_payload.json `
  ft_bench/multimodel/vendors/<vendor>/<vendor>_tokens.json `
  ft_bench/multimodel/vendors/<vendor>/<vendor>_results.json
```

Args: `payload` → `tokens-out` → `results` (optional; use the **vendor's**
results file so the repair-cost model reflects *their* pass/fail, not gold's).

Read from `<vendor>_tokens.json`:

- `rows[].o200k` — tokens per solution (o200k_base via `gpt-tokenizer`).
- `rows[].total_cost` — `o200k × 1.25` on failures only (same repair model as
  `ft_bench/med*_report.md`).
- `tot.avg_o200k`, `tot.o200k` — the numbers that go in the results table.

**Also record the vendor API's own token counts** (prompt + completion per
call, or the usage the API returns). Those are what the bill reflects.
`count_multimodel.mjs` measures only the **solution source**.

---

## 6. Classify failures and report

For every `FAIL`, open `gold.ft` vs the vendor draft and write **one line** of
cause. Class (exactly one):

| class | meaning |
|---|---|
| `syntax` | does not parse / does not run |
| `contract` | runs, wrong stdout vs `expected.txt` |
| `pitfall` | a known FT trap (floor `/`, `T`-tail discard, type-strict `==`, map miss, float print form, `Guard` thunk, no `pop`, bare `{` is a map literal, …) |
| `scope` | misunderstood the contract (order, tie-break, …) |

Fill the **per-task** sheet from `results_template.csv` (copy it into your
vendor dir), then the **summary** row:

| Vendor | N | First-pass (exact) | Rate | o200k / solution | API tokens (in/out) | Notes |
|---|---:|---:|---:|---:|---:|---|
| MiMo self-eval (kit baseline) | 10 | 10/10 | 100% | 298 avg (2978 total) | n/a | `multimodel_report_self.md` — **not** a blind vendor score |
| GPT-… | | | | | | |
| Claude-… | | | | | | |

Report must state:

1. Model id / date / temperature / what the model was allowed to see.
2. Raw counts (`7/10`), not just a percentage.
3. Whether any `expected.txt` was found wrong (check bug). If so, report
   **both** numbers: rate vs checks and rate of true solution correctness.
   Never wash a 7/10 into an 8/10 silently.
4. Per-task table + failure classes.

---

## 7. Minimal end-to-end copy-paste

```powershell
# 0) gold must be green
python ft_bench/multimodel/run_multimodel.py

# 1) after collecting solutions into vendors/<vendor>/solutions/*.ft
python ft_bench/multimodel/run_multimodel.py `
  --solutions ft_bench/multimodel/vendors/<vendor>/solutions `
  --out       ft_bench/multimodel/vendors/<vendor>/<vendor>_results.json

# 2) tokens (payload is written by the grader in step 1)
node ft_bench/multimodel/count_multimodel.mjs `
  ft_bench/multimodel/multimodel_payload.json `
  ft_bench/multimodel/vendors/<vendor>/<vendor>_tokens.json `
  ft_bench/multimodel/vendors/<vendor>/<vendor>_results.json

# 3) fill results_template.csv + write <vendor>_report.md, then quote the
#    summary row. Done.
```

---

## 8. Baseline (what you are comparing against)

| | |
|---|---|
| Kit self-eval | 10/10, o200k **2978** total / **298** avg (see `multimodel_report_self.md`) |
| Interpretation | **upper bound / toolchain-consistency check** — same agent designed prompts and wrote gold. Not a blind vendor score. |
| Repair model | `total_cost = o200k × 1.25` on first-pass failures only |
| Token standard | o200k_base via `gpt-tokenizer` (`count_multimodel.mjs`) |

A real vendor number is expected to be **lower** than 10/10. That is the
point of the kit.

---

## 9. Troubleshooting

| Symptom | Fix |
|---|---|
| `missing t0X_….ft` in the grader | Solutions must be named exactly `<task_id>.ft`, not `t01.ft` or `solution1.ft`. |
| `gpt-tokenizer` not found | `npm install` at the repo root (the counter resolves it from root `node_modules/`). |
| Grader exits 1 with some FAIL | Expected when the model is imperfect. Read `<vendor>_results.json` `rows[].error`. |
| Want to re-grade after repairs | Re-run §4 with `--out <vendor>_results_final.json`. Keep the **first** results file; first-pass is not recomputed. |
| `expected.txt` suspected wrong | Do **not** edit it in place mid-run. Report it as a check bug (§6.3), show your hand computation, and open an issue/PR. |

---

## See also

| File | Role |
|---|---|
| [README.md](README.md) | protocol, honesty rules, task authoring notes |
| [results_template.csv](results_template.csv) | fill-in per-task + summary sheet |
| `run_multimodel.py` | grader |
| `count_multimodel.mjs` | o200k counter |
| `multimodel_tasks.py` | task index |
| `multimodel_report_self.md` | kit baseline (MiMo self-eval, not blind) |
| [`docs/GEN_PIPELINE.md`](../../docs/GEN_PIPELINE.md) | **official generate→grade→repair protocol** (after first-pass) |
| [`scripts/gen_pipeline.py`](../../scripts/gen_pipeline.py) | wrapper for any `.ft` task dir |
| `pipeline_fix.py` | core generate→grade→repair runner |

> **Repair is a separate, official stage.** This RUNBOOK freezes the
> blind first-pass number. To continue into grade→repair (and report
> `first X/N → after repair Y/N`), follow
> [`docs/GEN_PIPELINE.md`](../../docs/GEN_PIPELINE.md). First-pass credit
> is never restored by a repair.
