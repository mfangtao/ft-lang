# Multi-model generation eval kit (FT)

Twenty-five **medium** FT generation tasks for comparing models (GPT / Claude / MiMo /
…) on one-shot FT synthesis. Same prompts to every vendor, grade the same way,
record first-pass rate, tokens, and diffs.

This is a **generation** benchmark: the model sees only `prompt.md` and must
produce a complete `.ft` program. No tool calls, no repair loop, no running the
program while drafting. That constraint is the whole point — see
"Honesty protocol" below.

## Layout

```
ft_bench/multimodel/
  RUNBOOK.md                 # copy-paste steps for a third-party vendor run
  results_template.csv       # fill-in per-task + summary sheet
  README.md                  # this file — the protocol
  multimodel_tasks.py        # task index (id / title / features)
  run_multimodel.py          # the grader
  count_multimodel.mjs       # o200k token counter (gpt-tokenizer)
  t01_wordstats/
    prompt.md                # what you hand the model (task contract)
    gold.ft                  # gold solution — runs green vs expected.txt
    expected.txt             # the oracle: exact stdout
  t02_inventory/  …  t30_rank_stats/
  gold_firstpass/            # frozen one-shot self-eval drafts (see report)
  multimodel_results_firstpass.json
  multimodel_results.json
  multimodel_report_self.md  # honest self-eval numbers (MiMo, not multi-vendor)
```

> **Scoring GPT / Claude / Gemini / …?** Use **[RUNBOOK.md](RUNBOOK.md)** —
> the copy-paste path (prompt → `solutions/` → `run_multimodel.py --solutions`
> → `count_multimodel.mjs` o200k). This README is the protocol rationale;
> the RUNBOOK is the operating procedure.

Tasks cover: maps + `Srt(K)` + true division, CSV parse + `Guard(Iv,…)``,
Caesar (`Od`/`Ch`, `%`, brute force), 2D nested lists, run-length
encode/decode with multi-digit counts, float stats + `Round` half-away,
`Write`/`Read`/`Lines` file round-trip, a bracket stack matcher, list-of-lists
grading with a T-tail letter chain, and `JsonS`/`JsonP` round-trip
verification. The second block (t11–t20) adds real-dev shapes: CSV revenue
aggregation, todo toggle reports, Roman encode/decode, greedy word wrap,
ledger min/max tracking, an RPN evaluator with `Guard`, BFS flood fill,
`{{key}}` template fill, calendar arithmetic on floor division, and a record
validation report. The third block (t21–t25) covers string/parsing/state-machine
shapes: Vigenère cipher with key cycling, an INI config parser with section
tracking, Morse encode/decode with two maps, a CSV parser with quoted fields
and escaped quotes, and an arithmetic expression tokenizer. Scale is ~30–50
lines of FT per solution.

## Running one vendor (the whole loop)

The step list below is the short form. **[RUNBOOK.md](RUNBOOK.md)** is the
copy-paste operating procedure (setup, naming, freeze, report checklist).

1. **Prompt.** For each `t*/prompt.md`, give the model **only that file's
   contents**. No gold, no expected, no FT docs beyond what the prompt itself
   states, no execution feedback. One shot.
2. **Collect.** Save each reply as `solutions/<task_id>.ft` (extract the FT
   source; strip markdown fences). Record the raw reply for diffing.
3. **Grade.**
   ```
   python ft_bench/multimodel/run_multimodel.py --solutions solutions --out <vendor>_results.json
   ```
   Pass/fail is **exact** normalized stdout match vs `expected.txt`
   (CRLF→LF, one trailing newline stripped). The runner also reports
   per-line hits for diagnostics; those do not affect the verdict.
4. **Tokens.** The grader writes `multimodel_payload.json`. Count o200k:
   ```
   node ft_bench/multimodel/count_multimodel.mjs \
     ft_bench/multimodel/multimodel_payload.json \
     <vendor>_tokens.json \
     <vendor>_results.json
   ```
   (3rd arg is the vendor's results file so repair-cost uses *their*
   pass/fail.) Also record the vendor's reported output tokens if
   the API returns them (prompt+completion), since that is the number a
   reader actually pays for.
5. **Diffs.** For every failure, save `gold.ft` vs the vendor draft and write
   a one-line cause. Classify as:
   - `syntax` — does not parse / does not run
   - `contract` — runs, but wrong output vs `expected.txt`
   - `pitfall` — a specific FT trap (floor div, `T`-tail discard, type-strict
     `==`, index miss, float print form, `Guard` thunk, …)
   - `scope` — misunderstood the contract (wrong order, wrong tie-break, …)
6. **Report.** Fill the table in "Results table" below and state N, the
   exact protocol variant, and what the model was allowed to see.

Suggested directory per vendor:

```
ft_bench/multimodel/vendors/<vendor>/
  solutions/<task_id>.ft
  <vendor>_results.json
  <vendor>_payload.json
  <vendor>_tokens.json
  <vendor>_report.md
```

## Results table (fill per vendor)

| Vendor | N | First-pass (exact) | Rate | o200k / solution | API tokens (in/out) | Notes |
|---|---:|---:|---:|---:|---:|---|
| MiMo self-eval (this kit) | 10 | 10/10 | **100%** | 298 avg (2978 total) | n/a (in-process) | `multimodel_report_self.md` |
| GPT-… | | | | | | |
| Claude-… | | | | | | |

## Honesty protocol (read before quoting any number)

1. **First-pass = draft complete, then run once.** No edits between "the
   solution is written" and "the first `run_multimodel.py` invocation".
   A failure on that run counts against first-pass forever. Later repairs
   land in `gold.ft` / final results and do **not** restore first-pass credit.
   Frozen copies live in `gold_firstpass/`.
2. **`expected.txt` is the oracle, and it can be wrong.** If a first-pass
   failure is traced to a bad `expected.txt` (a "check bug") rather than a
   bad solution, report **both** numbers: rate vs checks and rate of true
   solution correctness. Never wash a 7/10 into an 8/10 silently.
3. **This kit's self-eval is not a blind generation.** The same agent designed
   the prompts and wrote the gold, so the 10/10 in
   `multimodel_report_self.md` is an **upper bound / toolchain-consistency
   check**, not a comparable vendor score. The useful number for a vendor
   comparison is the number from step 3 above, run by someone who did not
   author the tasks.
4. **N=10 is small.** Report the raw counts, not just a percentage.
5. **Tokens** are o200k via `gpt-tokenizer` (`count_multimodel.mjs`). Same
   repair-cost model as `ft_bench/med*_report.md`:
   `total_cost = tokens × 1.25` on first-pass failures only.

## Official generation protocol (generate→grade→repair)

First-pass (above) is the **blind** number. The **official generation
protocol** continues with grade→repair and reports both scores:

`first 9/10 → after repair 10/10`

- Spec: [`docs/GEN_PIPELINE.md`](../../docs/GEN_PIPELINE.md)
- Wrapper for any `.ft` task dir: [`scripts/gen_pipeline.py`](../../scripts/gen_pipeline.py)
- Core: [`pipeline_fix.py`](pipeline_fix.py) (`--max-repairs N`)

```powershell
python scripts/gen_pipeline.py --vendor my_model --model MODEL
```

## Reproduce

```
# grade the gold set (should be 10/10)
python ft_bench/multimodel/run_multimodel.py

# grade a vendor set
python ft_bench/multimodel/run_multimodel.py --solutions <dir> --out <vendor>_results.json

# token counts from a payload json (optional 3rd arg: vendor results file)
node ft_bench/multimodel/count_multimodel.mjs <payload.json> <tokens.json> [results.json]

# full generate→grade→repair (official protocol)
python scripts/gen_pipeline.py --vendor my_model --model MODEL
```

## Design notes for task authors

- Every `expected.txt` value is **hand-computable** from the prompt alone —
  no run required to know the oracle. Float results are chosen to print clean
  (`4.2`, `88.5`, `13.75`) and the prompt names the FT float-print rule.
- Tasks deliberately exercise the high-risk FT surface (`/` floor div,
  `Round` half-away, type-strict `==`, `G`/`H` for map reads, list-as-stack
  via `P`/`Sl`, `Guard(Iv,…)`, `JsonS`/`JsonP`) so a vendor's `pitfall`
  failure class is informative rather than accidental.
- Scope cuts are explicit in each prompt (e.g. t05 builds its long string with
  a loop instead of a counted literal) so a failure is not a transcription
  accident.
