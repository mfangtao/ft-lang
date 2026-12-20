# gentask — copyable gen_pipeline task dir

Minimal **task directory** for
[`scripts/gen_pipeline.py`](../../scripts/gen_pipeline.py).
Copy this folder, edit the three files, and you have a new generation task.

| file | role |
|---|---|
| `prompt.md` | contract handed to the model (only this + AGENT_CARD) |
| `expected.txt` | exact stdout oracle (CRLF→LF, one trailing newline stripped) |
| `gold.ft` | reference solution — must print exactly `expected.txt` |

## Local check (no API key)

```bash
python -m ft run examples/gentask/gold.ft | diff - examples/gentask/expected.txt
python -m pytest ft_tests/test_gentask.py -q
```

## Official pipeline (needs API key)

```bash
python scripts/gen_pipeline.py --task-dir examples/gentask --vendor me --model MODEL
```

Stage order: **generate → lint --fix → grade → repair**.
Artifacts: `ft_bench/multimodel/vendors/<vendor>/` (`solutions/` frozen
first-pass, `solutions_lint/`, `solutions_fix/`, `results_*.json`).

Full protocol: [docs/GEN_PIPELINE.md](../../docs/GEN_PIPELINE.md) ·
team adoption + CI snippets: [docs/ADOPTION.md](../../docs/ADOPTION.md).
