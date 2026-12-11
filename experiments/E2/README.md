# E2 — Round-Trip Preservation (Table VIII, `tab:e2_roundtrip`)

Schema → Text (E1 Basic/Detailed) → Schema with **fixed GPT-4o-mini** constructor.

| | |
|---|---|
| **PRIMARY population** | Enterprise-145 **145** + RSchema genuine DDL **381** + SchemaBench **239** = **765** |
| Describers | CodeLlama-13B, Llama-3.1-8B, DeepSeek-Coder, Claude Sonnet 4.6, GPT-5.4-mini |
| Prompts | `prompts/describer_basic.txt`, `prompts/describer_detailed.txt` |
| Constructor | `prompts/constructor.txt` (`gpt-4o-mini`, T=0.2) |
| Metrics | mean nGED; micro F1 for Tables / Attributes / Domain / Entity / Referential |
| Verified artifacts | `results/metrics/reproduced/E2_AUDIT/` |

Constructor prompt SHA-256: `392a396f7073bc015d206460055f7e3b8a3c94a21ed09c059bc47c13d3884ad4`.
Basic/Detailed digests on `main` include a trailing newline; E1 provenance also accepts the research-branch digests of the same prompt bodies without that newline (`src/prompt_assets.py`).

## Modes

| Mode | Entry point | Behaviour |
|---|---|---|
| **PRIMARY offline** (authoritative) | `evaluate_table_viii_full.py` / `evaluate.py` / `generate_table_viii.py` | Recompute Table VIII from archived GPT-4o-mini trees → `E2_AUDIT/` |
| **Constructor dry-run** (default) | `run.py` | Validate GPT-4o-mini payloads; **no API call**, no key needed |
| **Constructor paid** (opt-in) | `run.py --execute --confirm-paid` | Calls OpenAI `gpt-4o-mini`; needs **both** flags and `OPENAI_API_KEY` |
| **New-run offline eval** | `evaluate_new_run.py` / `generate_new_run_table.py` | Score / table from local `experiments/E2/outputs/` (not PRIMARY) |

Generated predictions under `experiments/E2/outputs/` are gitignored. Never commit API keys or prediction dumps.

## Authoritative offline reproduction (PRIMARY)

Original GPT-4o-mini reconstruction trees are **not** shipped in git (~0.14 GiB JSON).
Place them at the paths in `results/metrics/reproduced/E2_AUDIT/provenance/prediction_manifest.csv`
(checksums in `source_hashes.json`).

```bash
# Validate gold + RSchema-381 manifest
python3 experiments/E2/prepare_dataset.py

# Recompute all 30 groups → E2_AUDIT/metrics/
PYTHONHASHSEED=0 python3 experiments/E2/evaluate_table_viii_full.py
# or: python3 experiments/E2/evaluate.py

# Build Overleaf table (verified pipeline)
PYTHONHASHSEED=0 python3 experiments/E2/generate_table_viii.py

pytest -q tests/test_e2_primary.py tests/test_metrics.py
```

Prefer `PYTHONHASHSEED=0`. Deterministic name-collision handling lives under `experiments/E2/vendor/`.

## New constructor runs (dry-run default; paid opt-in)

E1 descriptions must carry matching provenance (`llm`, `model_id`, `prompt_style`, `generation.prompt_sha256`).
Wrong provenance is always rejected; missing fields need `--allow-legacy-e1`.

```bash
# 1. Dry-run (default): validate payloads only — no API call
python3 experiments/E2/run.py \
  --dataset rschema --describer-model llama31 --prompt detailed \
  --e1-pred-dir experiments/E1/outputs/rschema_detailed_llama31

# 2. Paid execute: BOTH flags required; billed OpenAI calls
export OPENAI_API_KEY=...   # from the environment only; never commit
python3 experiments/E2/run.py \
  --dataset rschema --describer-model llama31 --prompt detailed \
  --e1-pred-dir experiments/E1/outputs/rschema_detailed_llama31 \
  --execute --confirm-paid
# tip: start with --limit 1; --skip-existing (default) avoids re-billing finished schemas
# old E1 files without provenance fields: add --allow-legacy-e1

# 3. Offline eval of a local new run (not PRIMARY / E2_AUDIT)
python3 experiments/E2/evaluate_new_run.py \
  --dataset rschema --describer-model llama31 --prompt detailed \
  --pred-dir experiments/E2/outputs/rschema_detailed_llama31
python3 experiments/E2/evaluate_new_run.py \
  --dataset all --describer-model all --prompt all \
  --pred-dir experiments/E2/outputs

# 4. LaTeX skeleton from local new-run metrics
python3 experiments/E2/generate_new_run_table.py \
  --metrics-dir experiments/E2/outputs/metrics
```

Outputs land under `experiments/E2/outputs/` (gitignored). Legacy archive comparison:
`python3 scripts/reproduce_tables.py --experiment E2 --offline` (or `evaluate.py --legacy-archive`).

## Unit / smoke tests

```bash
pytest -q \
  tests/test_e2_primary.py \
  tests/test_e2_cli_dryrun.py \
  tests/test_e2_empty_schema.py \
  tests/test_e2_provenance.py \
  tests/test_e2_structural_repro.py \
  tests/test_e1_prompts.py \
  tests/test_inference_clients_mocked.py \
  tests/test_metrics.py
```

Dry-run entry points (no key, no network):

```bash
python3 experiments/E2/run.py --dataset schemabench --describer-model llama31 --prompt basic --limit 1
python3 experiments/E2/evaluate_new_run.py --help
python3 experiments/E2/generate_new_run_table.py --help
```

## Metric definitions (PRIMARY)

- **nGED** = edit_cost / max(gold_size + pred_size, 1); arithmetic mean over the population; failures → 1.0.
- **Micro F1** aggregates gold/predicted/matched counts over the population, then P/R/F1 (not a macro mean of per-schema F1).
- **Domain** requires type-family compatibility **and** nullability agreement.
- **Failures** (empty/unparseable): matched=0, recreated=0, gold retained, schema stays in N.

Empty reconstructions `{"ddl": "", "metadata": {...}}` are valid answers. `evaluate_new_run.py` statuses: `ok`, `valid_empty`, `incorrect_empty`, `scored_failure`, `skipped`.

## What is *not* PRIMARY

| Artifact | Role |
|---|---|
| `experiments/E2/outputs/` | Local new-run predictions / metrics (gitignored) |
| `evaluate_new_run.py` / `generate_new_run_table.py` | Research-branch alternative; does not replace `E2_AUDIT` |
| `results/metrics/archived/e2_rschema_roundtrip_evaluation.json` | Historical RSchema **N=518** Detailed open-model archive |
| `/data/A_Final_Result/Exp2/a.txt` | July 2026 Detailed-only table (RSchema N=518) |
| `results/predictions/e2/schemabench_rt_*` | Incomplete package copies — do not use |
| `tab:e2_combined_prf1` | Historical macro-average; **not** recomputed for PRIMARY |

## Trajectory figure

`results/metrics/reproduced/E2_AUDIT/figures/cmp_chart4_trajectory.{png,pdf}` — mean of five micro-F1 dimensions by size×content over the **765** PRIMARY schemata (caption must not claim 902).
