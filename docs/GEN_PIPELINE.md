# GEN_PIPELINE — official FT generate → grade → repair protocol

**Status: official generation protocol.** When a model (or a human + LLM)
authors FT from a prompt/spec, this is the path that produces a *graded*
artifact and a *repair* trail. Pair it with [`ft_docs/AGENT_CARD.md`](../ft_docs/AGENT_CARD.md)
as the system contract.

Related: [RUNBOOK](../ft_bench/multimodel/RUNBOOK.md) (blind first-pass
numbers) · [ADOPTION](ADOPTION.md) (team pipeline) ·
[AGENT_CARD](../ft_docs/AGENT_CARD.md) ·
[pipeline_fix.py](../ft_bench/multimodel/pipeline_fix.py) ·
[gen_pipeline.py](../scripts/gen_pipeline.py)

---

## 0. Five steps (README-level quick start)

1. **Task dir** — `prompt.md` (contract) + `expected.txt` (stdout oracle);
   or reuse the 20-task kit under `ft_bench/multimodel/`.
2. **Prompt surface** — model sees `prompt.md` + [AGENT_CARD](../ft_docs/AGENT_CARD.md) **only**.
   Never show `expected.txt` / `gold.ft` during generate.
3. **One command** — needs an API key; stages are fixed
   **generate → `lint --fix` → grade → repair**:

   ```powershell
   $env:DEEPSEEK_API_KEY = "..."
   python scripts/gen_pipeline.py --vendor me --model MODEL
   ```

4. **Read three numbers** — `first X/N → lint Y/N → after repair Z/N`.
   `first` is the honest model signal; `after repair` is what you ship.
5. **Local handoff** — `python -m ft gen …/solutions_fix/x.ft`
   (check → fmt → run), then `buildx` / `nativevm` to ship.

Full rules, freeze discipline, and score tables follow.

---

## 1. What the protocol is

Four stages, always in this order:

| Stage | What happens | Frozen? |
|---|---|---|
| **1. generate** | Model sees `prompt.md` **+ AGENT_CARD only**. Writes one complete `.ft`. | `solutions/<id>.ft` (raw) is frozen forever after the first grade. |
| **2. lint** | `ft lint --fix` (L001–L018) canonicalizes the draft — never sees `expected.txt`. | `solutions_lint/<id>.ft`; the raw file is never rewritten. |
| **3. grade** | Exact normalized stdout vs `expected.txt` (CRLF→LF, one trailing newline stripped). Graded twice: raw (model signal) and linted (pipeline gate). | First-pass score is never recomputed upward. |
| **4. repair** | Lint-gate failures only get one feedback turn (source + error + expected). Re-grade. Up to `--max-repairs` (default 2). Repair output is linted before re-grade. | Repairs land in `solutions_fix/`; they do **not** restore first-pass credit. |

Report **both** end numbers, with the lint gate in between:

```text
first-pass  9/10   ← the blind raw generation number (compare vendors with this)
lint gate  10/10   ← after `lint --fix` (mechanical canonicalization)
after repair 10/10 ← the pipeline number (what you ship)
```

Never wash a 9/10 into a 10/10. First-pass is the model quality signal;
the lint gate and repair are *pipeline* quality signals. `--no-lint`
restores the old generate→grade→repair order (first == lint).

---

## 2. Task layout (works for any `.ft` task dir)

Each task is a folder:

```text
my_task/
  prompt.md      # contract handed to the model (only this + AGENT_CARD)
  expected.txt   # exact stdout oracle
  gold.ft        # optional human/reference solution
```

The ten kit tasks live in [`ft_bench/multimodel/t01_…/`](../ft_bench/multimodel/)
and follow this layout exactly. Your own tools can too.

**Copy-paste starter kit:** [`examples/gentask/`](../examples/gentask/) is a
complete single-task dir (prompt + expected + gold) you can clone and edit;
`ft_tests/test_gentask.py` pins that it stays valid.

---

## 3. One command (official wrapper)

[`scripts/gen_pipeline.py`](../scripts/gen_pipeline.py) wraps
[`pipeline_fix.py`](../ft_bench/multimodel/pipeline_fix.py) and is the
**supported entry point**:

```powershell
# env (OpenAI-compatible chat/completions)
$env:DEEPSEEK_API_KEY = "..."          # or ARK_API_KEY via --api-key-env
$env:DEEPSEEK_BASE    = "https://api.deepseek.com"
# Ark: https://ark.cn-beijing.volces.com/api/v3

# A) multimodel kit (20 tasks)
python scripts/gen_pipeline.py --vendor my_model --model deepseek-v4-pro-ga-260813

# B) a single custom task dir (copy examples/gentask/ and edit)
python scripts/gen_pipeline.py --task-dir examples/gentask --vendor me --model MODEL

# C) a root of many task dirs
python scripts/gen_pipeline.py --tasks-root path/to/tasks --vendor me --model MODEL

# D) first-pass already frozen → grade + repair only
python scripts/gen_pipeline.py --vendor me --model MODEL --skip-generate
```

Equivalent core call (what the wrapper runs):

```powershell
python ft_bench/multimodel/pipeline_fix.py `
  --vendor my_model --model MODEL `
  --tasks-root ft_bench/multimodel `
  --max-repairs 2
```

### Outputs

```text
ft_bench/multimodel/vendors/<vendor>/
  solutions/            first-pass .ft (frozen raw model output)
  solutions_lint/       after `ft lint --fix` (oracle-free canonicalization)
  solutions_fix/        after repairs (seeded from solutions_lint/)
  lint_report.json      per-task lint rules applied (L001–L018)
  results_first.json    grade of frozen raw first-pass (model signal)
  results_lint.json     grade after lint (pipeline gate; feeds repair)
  results_repair1.json  grade after repair pass 1
  results_repair2.json  grade after repair pass 2 (if needed)
  results_repair.json   alias of pass 1 (older readers)
  pipeline_summary.json first/lint/repair counts + lint_fixes + per-pass history
```

The wrapper prints a `REPORT_LINE` ready to paste into a results table —
three counts, raw → lint → after repair:

```text
REPORT_LINE | <model> | 9/10 | 10/10 | 10/10 | <vendor> |
```

---

## 4. Rules (non-negotiable)

1. **Prompt surface is `prompt.md` + AGENT_CARD.** No gold, no `expected.txt`,
   no execution feedback during generate. Anything else is a named variant
   (`prompt+SPEC`, `prompt+PITFALLS`) — label it.
2. **One-shot freeze.** First grade after generate is the first-pass record.
   Do not edit drafts before that grade. The lint stage does not count as an
   edit: `solutions/` (raw) stays frozen and is graded on its own.
3. **Lint never sees gold.** `ft lint --fix` is deterministic canonicalization
   (L001–L018: fences, `V x in`, `while`, `Print`/`Len`, `RETURN`,
   `F?=?:{` block-else, pseudo-keywords `W`/`If`, 2-arg `W`→`Write`,
   bare map keys, expression-position `T`, stray closers, 3-arg `C`, …).
   L010–L012 use a syntax parse-guard (original span fails / rewrite parses),
   not the grading oracle; L015/L016 gate on the parse-error class itself.
   It never
   sees `expected.txt`, so it may run between generate and grade — but the
   raw number is still what you report as first-pass.
4. **Repair uses only failures of the lint gate.** Feedback = current (linted)
   source + grade error + expected stdout. No gold source in the repair prompt.
   Repair output is linted before re-grade.
5. **All numbers in every report.** `first X/N → lint Y/N → after repair Z/N`.
6. **Oracle bugs are disclosed, not washed.** If `expected.txt` is wrong,
   report both the check number and the true-correct number (see RUNBOOK §6.3).

Temperature: report what you used. Kit default is `0.2` with
`thinking={"type":"disabled"}` for Ark reasoning models.

---

## 5. How this relates to `ft gen`

`python -m ft gen tool.ft` is the **local** gate (check → fmt --check → run)
for a file you already have. GEN_PIPELINE is the **authoring** loop that
produces that file from a prompt and grades it against an oracle. Typical
handoff:

```text
prompt.md ──generate──▶ solutions/x.ft ──lint --fix──▶ solutions_lint/x.ft
        (frozen raw)                                  │
                                                      ├─grade─▶ fail? ──repair──▶ solutions_fix/x.ft
                                                      │                                  │
                                                      ▼                                  ▼
                                   python -m ft gen solutions_lint/x.ft    python -m ft gen solutions_fix/x.ft
                                                                             python -m ft buildx solutions_fix/x.ft
```

We deliberately do **not** hide repair inside `ft gen`: first-pass honesty
requires a frozen, separately scored generate step (see §4.2).

---

## 6. Official scores (generate→grade→repair)

Numbers below predate the lint stage (scored raw → repair; `first` is
directly comparable with post-lint runs' `first`). Live reruns now also
record a `lint` count in `pipeline_summary.json`.

| model | first-pass | after repair | vendor dir | notes |
|---|---:|---:|---|---|
| deepseek-v4-pro-ga-260813 | 8/10 | **10/10** | `ark_pro_pipeline` | 1 repair pass; fails t05/t09 → fixed |
| doubao-seed-2-0-pro-260215 | 9/10 | **10/10** | `ark_db2pro_pipe` | 2 repair passes; t05 syntax `T x=a` → fixed |
| doubao-seed-evolving | 9/10 | **10/10** | `ark_evolving_pipe` | 1 repair pass; t07 `W` pseudo-keyword → fixed |

Report lines (paste-ready):

```text
deepseek-v4-pro-ga-260813     first 8/10  → after repair 10/10  (ark_pro_pipeline)
doubao-seed-2-0-pro-260215   first 9/10  → after repair 10/10  (ark_db2pro_pipe)
doubao-seed-evolving         first 9/10  → after repair 10/10  (ark_evolving_pipe)
```

Live summaries: `ft_bench/multimodel/vendors/*/pipeline_summary.json`.

---

## 7. Failure classes (for the report)

| class | meaning |
|---|---|
| `syntax` | does not parse / does not run |
| `contract` | runs, wrong stdout vs `expected.txt` |
| `pitfall` | known FT trap (floor `/`, `T`-tail, type-strict `==`, map miss, `Guard`, bare `{` map, …) |
| `scope` | misunderstood the contract (order, tie-break, …) |
| `fence` | markdown fence / prose leaked into the `.ft` |

Repair is most effective on `syntax` and `fence`; `scope` often needs a
prompt fix, not a repair turn.

---

## 8. See also

| File | Role |
|---|---|
| [`scripts/gen_pipeline.py`](../scripts/gen_pipeline.py) | official wrapper (any task dir) |
| [`ft_bench/multimodel/pipeline_fix.py`](../ft_bench/multimodel/pipeline_fix.py) | core generate→grade→repair |
| [`ft_bench/multimodel/RUNBOOK.md`](../ft_bench/multimodel/RUNBOOK.md) | blind first-pass vendor protocol |
| [`ft_docs/AGENT_CARD.md`](../ft_docs/AGENT_CARD.md) | system contract injected every generate |
| [`docs/ADOPTION.md`](ADOPTION.md) | team pipeline stages |
