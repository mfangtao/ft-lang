# Adoption — how teams put FT in a pipeline

One page: the five-stage adoption pipeline (**prompt → check → fmt → gen →
buildx**), then three concrete use cases with copy-paste commands. All run on
a bare Python 3 install: `git clone` the repo, then go.

相关：[blog: FT 1.4](blog/2026-12-ft-1.4.md) · [README](../README.md) ·
[wordtool](../examples/wordtool/) · [logtool](../examples/logtool/) ·
[cookbook](../ft_docs/cookbook/)

---

## The team pipeline — prompt → check → fmt → gen → buildx

Every FT adoption runs the same five stages, whether the source came from an
LLM, a human, or `ft translate`:

| # | Stage | Command | What it gates |
|---|---|---|---|
| 1 | **prompt** | hand [`ft_docs/AGENT_CARD.md`](../ft_docs/AGENT_CARD.md) to your model (or `python -m ft translate x.py`) | FT source enters the repo |
| 2 | **check** | `python -m ft check tool.ft` | static gate: undefined names, arity, E201 literal-type errors |
| 3 | **fmt** | `python -m ft fmt -w tool.ft` | one canonical form (`fmt --check` in CI, no style review) |
| 4 | **gen** | `python -m ft gen tool.ft` | full local gate: **check → fmt --check → run** |
| 5 | **buildx** | `python -m ft buildx tool.ft` | ship artifact: native exe (`buildc` → C99, `build` → JS) |

**Stage 1 is a loop, not a one-shot.** The **official generation protocol**
for LLM-authored FT is **generate → grade → repair**
([`docs/GEN_PIPELINE.md`](GEN_PIPELINE.md)):
prompt + AGENT_CARD generate a draft, exact-stdout grade it against
`expected.txt`, then feed failures back for repair. Report both numbers
(`first 9/10 → after repair 10/10`); first-pass is never washed upward.
Entry point: [`scripts/gen_pipeline.py`](../scripts/gen_pipeline.py)
(works on any `.ft` task dir with `prompt.md` + `expected.txt`).

Who runs what: **prompt** is the authoring step (human or LLM — one contract
in, one `.ft` out); **check/fmt/gen** are the pre-commit and CI gates, with
`ft gen` as the single command that re-runs the whole chain; **buildx** is
the release step that produces the binary you deploy. Pin behavior between
stages with `python -m ft test dir/` (collects `*_test.ft`).

First adoption is usually: run one tool below with `ft run` → add `ft test`
asserts → wire `ft gen` into CI → `ft buildx` the tool you want as a single
exe. The whole chain on one file:

```bash
python -m ft check tool.ft && python -m ft fmt -w tool.ft && python -m ft gen tool.ft && python -m ft buildx tool.ft
```

**Ship for speed** — the default VM is a Python stack VM (fine for iteration);
deployed artifacts should run on **native ftvm** (`buildx` → exe, `nativevm` →
build-and-run): `fib(22)` **~7 ms** vs **~45 ms** on the VM (~6×).

| runtime | `fib(22)` | use for |
|---|---:|---|
| Python VM (in-process, compile included) | ~45 ms | ad-hoc iteration |
| **native ftvm** (`buildx` / `nativevm`) | **~7 ms** | **speed / shipped artifacts** |

```bash
python -m ft nativevm ft_examples/fib.ft
```

Benchmarks: [ft_docs/PERF.md](../ft_docs/PERF.md) · [docs/AUDIT.md](AUDIT.md).

---

## Copy-paste starter kit — task dir + CI snippets

Two files you can lift into a repo on day one: a **gen_pipeline task dir**
(contract + oracle + gold) and a **CI job** that re-runs the gates on every PR.

### 1. gen_pipeline task dir

Clone [`examples/gentask/`](../examples/gentask/) and edit the three files.
Layout (same as every multimodel kit task):

```text
examples/gentask/
  prompt.md      # contract handed to the model (only this + AGENT_CARD)
  expected.txt   # exact stdout oracle (CRLF→LF, one trailing newline stripped)
  gold.ft        # reference solution — must print exactly expected.txt
```

Local check that gold still matches the oracle (also pinned in CI by
`ft_tests/test_gentask.py`):

```bash
python -m ft run examples/gentask/gold.ft | diff - examples/gentask/expected.txt
```

Official generate → lint → grade → repair on that dir:

```bash
# needs DEEPSEEK_API_KEY (or --api-key-env) + model id
python scripts/gen_pipeline.py --task-dir examples/gentask --vendor me --model MODEL
```

Artifacts land under `ft_bench/multimodel/vendors/<vendor>/`
(`solutions/` frozen first-pass, `solutions_lint/`, `solutions_fix/`,
`results_*.json`). Full protocol: [docs/GEN_PIPELINE.md](GEN_PIPELINE.md).

### 2. CI snippet (GitHub Actions)

Drop-in job for a repo that keeps `.ft` sources under `tools/`. Gates match
stage 4 (`ft gen` = check → fmt --check → run) plus `ft test` for asserts:

```yaml
# .github/workflows/ft.yml
name: ft
on:
  push:
    branches: [main]
  pull_request:

jobs:
  ft-gates:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      # Option A — FT already installed on the runner (scoop/brew/ft.pyz):
      # check / fmt accept files and directories directly (multi-entry).
      - name: check
        run: ft check tools/
      - name: fmt --check
        run: ft fmt --check tools/
      - name: gen (check → fmt → run each entry)
        run: for f in tools/*.ft; do ft gen "$f" || exit 1; done
      - name: test
        run: ft test tools/

      # Option B — no global install: use the zipapp from the release
      # - run: curl -L -o ft.pyz https://github.com/mfangtao/ft-lang/releases/latest/download/ft.pyz
      # - run: python ft.pyz check tools/
      # - run: python ft.pyz fmt --check tools/
      # - run: for f in tools/*.ft; do python ft.pyz gen "$f" || exit 1; done
      # - run: python ft.pyz test tools/
```

Pre-commit equivalent (fail the commit on any gate):

```bash
# .git/hooks/pre-commit  (chmod +x)
#!/usr/bin/env bash
set -euo pipefail
ft fmt --check tools/
for f in tools/*.ft; do ft gen "$f"; done
ft test tools/
```

`fmt --check` exits 1 and prints a diff when source is not canonical, so the
style gate needs no human review. `ft gen` gates **one entry per invocation**
(it also forwards program arguments as `Argv`), hence the loop above;
`ft check` / `ft fmt` / `ft lint` take any mix of files and directories.

---

## Use case 1 — Log triage on a server box / 日志排查

**When:** a service misbehaves, you have a log file, and you want the shape of
the failure in one command — level counts, error rate, and the *recurring*
messages (not the noisy per-request lines).

```bash
python -m ft run examples/logtool/logtool.ft -f /var/log/app.log
```

```text
lines:   14822  parsed: 14810
   312 WARN
  1204 ERROR
errors:  1204 (8%)
span:    2026-12-18 03:00:01 .. 2026-12-18 09:12:44

top messages (-n 5):
   981 ERROR db connection timed out after #s
   210 WARN  slow query took #ms on orders
   ...
```

Drill into one level:

```bash
python -m ft run examples/logtool/logtool.ft -n 10 -l ERROR -f /var/log/app.log
```

Ad-hoc, straight from the shell (each argument is one log line):

```bash
python -m ft run examples/logtool/logtool.ft \
  "2026-12-18 10:00:01 ERROR db timeout after 30s" \
  "2026-12-18 10:00:02 ERROR db timeout after 45s"
```

Why FT here: the whole tool is ~120 lines with tests
(`python -m ft test examples/logtool`), so when your log format differs it is a
one-file edit and regeneration — not a 500-line framework.

---

## Use case 2 — Text/word stats for docs & content / 文档词频

**When:** editing READMEs, release notes, or SEO copy and you want the top
repeated terms (to spot a bloated vocabulary or verify a keyword is present).

```bash
python -m ft run examples/wordtool/wordtool.ft -n 10 -f README.md
```

```text
words:  612
unique: 240
     42 ft
     18 run
     12 test
     ...
```

Inline text and custom top-N:

```bash
python -m ft run examples/wordtool/wordtool.ft -n 3 "the quick brown fox the fox"
```

```text
words:  6
unique: 4
     2 the
     2 fox
     1 quick
```

Why FT here: ~70 lines, zero dependencies, and the same source runs on the VM
(`ft run`), compiles to standalone JS (`python -m ft build examples/wordtool/wordtool.ft`),
or to native C (`ft buildc`) when you want a single binary.

---

## Use case 3 — CSV column summary in a pipeline / 表格速览

**When:** a CSV export lands on your desk and you need per-column sums/means
*now* — not after opening a spreadsheet.

Paste this as `csvsum.ft`:

```text
F num(s){Guard(Fv(Trim(s)),null)}
F main(){
  rows=Lines(Read("data.csv"))
  hdr=Sp(rows[0],",")
  V j Rg(Z(hdr)){
    xs=[]
    V i Rg(1,Z(rows)){
      c=Sp(rows[i],",")
      T Z(c)>j { v=num(c[j]) T v!=null { P(xs,v) } }
    }
    T Z(xs)>0 {
      s=0 V x xs{s=s+x}
      O(Pad(hdr[j],12)+" n="+Sv(Z(xs))+" sum="+Sv(s)+" mean="+Sv(s/Z(xs)))
    } : {
      O(Pad(hdr[j],12)+" (text)")
    }
  }
}
```

```bash
printf 'name,qty,price\napple,3,2\npear,5,1\n' > data.csv
python -m ft run csvsum.ft
```

```text
name         (text)
qty          n=2 sum=8 mean=4
price        n=2 sum=3 mean=1.5
```

Same idea is in the cookbook as
[07_csv.ft](../ft_docs/cookbook/07_csv.ft) (`parseCsv`, row totals).
Why FT here: the script is short enough to keep in the pipeline repo, `ft check`
catches typos before the job runs, and `ft test` lets you pin the summary math
with a few `Assert`s.

---

## The pattern behind all three

Ad-hoc iteration is just stage 0 — `python -m ft run tool.ft ...` — then
`python -m ft test dir/` pins the behavior and stages 2–5 (check → fmt →
gen → buildx) ship it as a reviewed, standalone artifact. If you are an LLM:
hand it [ft_docs/AGENT_CARD.md](../ft_docs/AGENT_CARD.md) (stage 1) and it
will generate this style of FT directly.
