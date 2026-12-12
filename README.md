# SchemaBridge

**A Unified Benchmark for Relational Schema Design, Comprehension, and Structural Preservation Using Large Language Models**

| | |
|---|---|
| **Paper** | *How well do LLMs comprehend and design relational database schemata?* |
| **Venue** | Submitted to **ICDE 2027** (under review) |
| **Authors** | Sriom Chakrabarti, Sean Bin Yang, Arijit Khan, and Sebastian Link |
| **Code** | [github.com/iamsriom/SchemaBridge](https://github.com/iamsriom/SchemaBridge) |
| **License** | MIT |

---

## Abstract

Most natural-language database benchmarks assume that a relational schema already exists. **SchemaBridge** asks whether large language models (LLMs) can (i) *design* a schema from textual requirements, (ii) *describe* an existing schema in natural language, and (iii) *preserve* structure when a description is used to reconstruct the schema. The benchmark comprises **902** schemata from three collections and six coordinated experiments (E0–E5) spanning Text2Schema, Schema2Text, round-trip preservation, constructor isolation, masking/inferability, and inference efficiency.

---

## Table of Contents

1. [Tasks](#tasks)
2. [Datasets](#datasets)
3. [Models and Roles](#models-and-roles)
4. [Metrics](#metrics)
5. [Experiments (E0–E5)](#experiments-e0e5)
6. [Repository Layout](#repository-layout)
7. [Installation](#installation)
8. [Quick Health Check](#quick-health-check)
9. [Reproducing All Experiments](#reproducing-all-experiments)
10. [Optional Live Inference](#optional-live-inference)
11. [Artifact Availability](#artifact-availability)
12. [Citation](#citation)

---

## Tasks

| Task | Input → Output | Research question |
|---|---|---|
| **Text2Schema** | Natural-language requirements → Relational schema (DDL + metadata) | Can LLMs design schemas? |
| **Schema2Text** | Relational schema → Natural-language description | Can LLMs verbalize schemas faithfully? |
| **Schema → Text → Schema** | Schema → Description → Reconstructed schema | Is structure preserved under round-trip? |

---

## Datasets

| Collection | Schemata | Role in the paper |
|---:|---:|---|
| **Enterprise-145** | 145 | Enterprise DDL schemata |
| **RSchema** | 518 logical (381 matched DDL) | Logical references; Domain / PRIMARY use the 381 DDL-matched subset |
| **SchemaBench** | 239 | Schemata paired with project specifications |
| **Total** | **902** | Per-experiment populations differ (see below) |

Packaged gold under `datasets/`; external dumps (when present) are typically rooted at `/data` via `SCHEMA_BRIDGE_DATA`.

---

## Models and Roles

| Role | Models |
|---|---|
| **Describers** (Schema2Text) | CodeLlama-13B, Llama-3.1-8B, DeepSeek-Coder-6.7B, Claude Sonnet 4.6, GPT-5.4-mini |
| **Constructors** (Text2Schema) | Same five models (E0/E3); GPT-4o-mini fixed constructor in E2 |

Prompts live in [`prompts/`](prompts/) (`constructor.txt`, `describer_basic.txt`, `describer_detailed.txt`). Digests are verified by `src/prompt_assets.py`.

---

## Metrics

### Structural fidelity (Text2Schema / round-trip)

| Dimension | Symbol | What is matched |
|---|---|---|
| Tables | T | Table identifiers |
| Attributes | A | Table-qualified column identifiers |
| Domain integrity | D | Type family **and** nullability (joint) |
| Entity integrity | E | PRIMARY KEY / UNIQUE |
| Referential integrity | R | Foreign keys |

Reported as micro-averaged precision / recall / F1, plus:

- **nGED** — normalized graph edit distance (lower is better). E0 uses *names-only* nGED; E2/E3 use type-aware column nodes.
- **Hallucination (Hall4)** — mean of micro FP rates over **T/A/E/R** (Domain excluded; lower is better).

### Schema2Text quality (E1)

| Metric | Better | Notes |
|---|---|---|
| BLEU-4 | ↑ | Corpus BLEU vs reference NL |
| ROUGE-L | ↑ | LCS F1 vs reference NL |
| BERTScore-F1 | ↑ | Contextual embedding similarity |
| **SCR** | ↑ | Fraction of source table/column identifiers mentioned in the description |

Enterprise-145 reports **SCR only** (no gold NL). RSchema / SchemaBench report all four metrics. Prompts: **Basic (B)** vs **Detailed (D)**.

Further methodology: [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md), [`docs/MODELS.md`](docs/MODELS.md).

---

## Experiments (E0–E5)

| ID | Objective | Paper table(s) | Offline status |
|---|---|---|---|
| **E0** | Text2Schema from gold NL (Direct + prompting baselines) | Tables V–VI | Direct reproducible with archived preds; baselines PARTIAL without PaperMethods trees |
| **E1** | Schema2Text (B/D); BLEU / ROUGE / BERTScore / SCR | Table VII | VERIFIED (`experiments/E1/outputs/verified/`) |
| **E2** | Round-trip; vary describer, fix GPT-4o-mini constructor | Table VIII | VERIFIED PRIMARY 765 (`E2_AUDIT/`) |
| **E3** | Constructor isolation; freeze GPT-5.4-mini Detailed NL | Table IX | VERIFIED PRIMARY 765 (`E3_AUDIT/`); raw Exp4 dumps private |
| **E4** | Masking & inferability (1Q1–1Q5); Direct / RT recovery | Tables X–XI | Aggregate VERIFIED (`E4_AUDIT/`); raw Direct/RT trees private |
| **E5** | Latency / tokens / API cost | Efficiency table | Offline means from N=30 `e5_small` |

Per-experiment notes: [`docs/experiments/`](docs/experiments/), [`experiments/E*/README.md`](experiments/).

---

## Repository Layout

```text
SchemaBridge/
├── configs/                 # Experiment and model configs; paper reference cells
├── datasets/                # Packaged gold schemata
├── docs/                    # Methodology, datasets, reproduce guides
├── experiments/
│   ├── E0/ … E5/            # Entry points, evaluators, READMEs
│   └── e5_efficiency_recovery/
├── prompts/                 # Constructor / describer system prompts
├── results/metrics/         # Published reproduced CSVs + *_AUDIT/ releases
├── scripts/                 # Offline reproduce / validate / download helpers
├── src/                     # Shared parser, metrics, evaluator, inference clients
└── tests/                   # Protocol and offline regression tests
```

---

## Installation

```bash
git clone https://github.com/iamsriom/SchemaBridge.git
cd SchemaBridge

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Optional stacks:

```bash
# E1 text metrics (BLEU / ROUGE / BERTScore)
pip install -r experiments/E1/requirements-e1-ci.txt

# Live paid APIs (only if you intend to call providers)
pip install openai anthropic
```

Python **3.10+** recommended.

---

## Quick Health Check

Run these on a fresh clone (no API keys, no GPU required):

```bash
# Unit / protocol tests
python3 -m pytest -q

# Artifact inventory (E0 / E4 / E5 expectations)
python3 scripts/validate_artifacts.py --experiment all

# Offline table verification harness
python3 scripts/reproduce_tables.py --all --offline

# E0 protocol only (no prediction trees required)
python3 experiments/E0/reproduce_genuine_tables.py --validate-only --skip-pytest

# E3 / E4 published LaTeX / aggregate smoke
python3 experiments/E3/generate_table.py
python3 experiments/E4/evaluate_e4_primary.py --smoke
python3 experiments/E4/verify_masks.py
```

Expected: pytest green; smoke scripts exit 0. Some `reproduce_tables.py` labels may report `PARTIAL` / `BLOCKED` when private prediction trees are absent — that is intentional, not a silent failure.

---

## Reproducing All Experiments

Generation CLIs default to **dry-run** (payload validation only). Paid providers require **both** `--execute` and `--confirm-paid` plus an environment API key. Prefer `PYTHONHASHSEED=0` for PRIMARY structural recomputes.

### One-shot offline pass

```bash
python3 scripts/reproduce_tables.py --all --offline
python3 -m pytest -q
```

### E0 — Text2Schema (Tables V–VI)

```bash
# Materialize Direct predictions + PaperMethods baseline archives (gitignored)
python3 scripts/download_artifacts.py --experiment E0 --baselines

python3 experiments/E0/reproduce_genuine_tables.py \
  --pred-root results/predictions/e0 \
  --write-gpm --skip-pytest --strict

# Canonical entry (same evaluator)
python3 experiments/E0/evaluate.py --skip-pytest
```

Wrappers `reproduce_table_v.py` and `reproduce_hall4_tables.py` delegate to `reproduce_genuine_tables.py` (Hall4, names-only nGED). Details: [`experiments/E0/README.md`](experiments/E0/README.md).

### E1 — Schema2Text (Table VII)

```bash
# Recompute from host archives (paths in experiments/E1/config.yaml)
python3 experiments/E1/evaluate.py
# python3 experiments/E1/evaluate.py --bert   # optional BERTScore

# Dry-run generation (no network / no weights)
python3 experiments/E1/run.py \
  --dataset rschema --model llama31 --prompt detailed --limit 1

python3 experiments/E1/prepare_dataset.py
```

Locked manuscript cells: `experiments/E1/outputs/verified/`. Guide: [`docs/REPRODUCE_E1_E2.md`](docs/REPRODUCE_E1_E2.md).

### E2 — Round-trip (Table VIII, PRIMARY 765)

Requires original GPT-4o-mini reconstruction trees at paths listed in `E2_AUDIT/provenance/` (not shipped in git).

```bash
python3 experiments/E2/prepare_dataset.py

PYTHONHASHSEED=0 python3 experiments/E2/evaluate_table_viii_full.py
PYTHONHASHSEED=0 python3 experiments/E2/generate_table_viii.py

pytest -q tests/test_e2_primary.py

# Constructor dry-run (no API call)
python3 experiments/E2/run.py \
  --dataset rschema --describer-model llama31 --prompt detailed \
  --e1-pred-dir experiments/E1/outputs/rschema_detailed_llama31
```

### E3 — Constructor isolation (Table IX, PRIMARY 765)

PRIMARY metrics and checksums are published under `results/metrics/reproduced/E3_AUDIT/`. The 765 frozen GPT-5.4-mini Detailed descriptions and 3,825 Exp4 reconstructions remain private; place them per `E3_AUDIT/provenance/E3_SOURCE_INVENTORY.md`.

```bash
# Offline PRIMARY recompute (needs private dumps)
PYTHONHASHSEED=0 python3 experiments/E3/evaluate.py
python3 experiments/E3/generate_table.py          # verified + paper-historical LaTeX

# Generation tooling (dry-run default; paid APIs disabled for execute)
python3 experiments/E3/locate_artifacts.py
python3 experiments/E3/prepare_inputs.py --dataset rschema
python3 experiments/E3/validate_inputs.py --dataset rschema
python3 experiments/E3/run.py --dataset rschema --constructor llama31 --limit 1

pytest -q tests/test_e3_primary.py
```

Guide: [`docs/REPRODUCE_E3.md`](docs/REPRODUCE_E3.md).

### E4 — Masking and inferability (Tables X–XI)

```bash
# Aggregate-only PRIMARY (public clone)
python3 experiments/E4/recompute_from_audit_artifacts.py
python3 experiments/E4/evaluate_e4_primary.py --smoke
python3 experiments/E4/generate_tables.py
pytest -q tests/test_e4_primary.py

# Masking stage recovered from Text2ER (no LLM)
python3 experiments/E4/verify_masks.py
python3 experiments/E4/run.py mask --limit 3
python3 experiments/E4/run_masking.py --prefer-stored --write   # optional
python3 experiments/E4/check_raw_artifacts.py
```

Raw Direct / round-trip GPT-4o-mini trees and the Exp5 inferability evaluator are not in this clone. Guide: [`docs/REPRODUCE_E4.md`](docs/REPRODUCE_E4.md).

### E5 — Inference efficiency

```bash
python3 experiments/E5/evaluate.py
# or
python3 experiments/e5_efficiency_recovery/recover_efficiency_table.py --write
python3 experiments/e5_efficiency_recovery/recover_efficiency_table.py --limit 2
```

Do **not** use the legacy `experiments/e5/` zero-fill path.

---

## Optional Live Inference

Live calls may incur provider charges. Keys come from the **environment only** (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`); never commit credential files.

```bash
export OPENAI_API_KEY=...
export ANTHROPIC_API_KEY=...

# E0 Direct dry-run / limited paid run
python3 experiments/E0/run_direct_api.py --dry-run
python3 experiments/E0/run_direct_api.py --limit 1 --confirm-paid

# E1 / E2 / E3: add --execute (and --confirm-paid for paid models)
python3 experiments/E1/run.py --dataset rschema --model sonnet46 --prompt detailed \
  --limit 1 --execute --confirm-paid
```

E3 paid constructors (`sonnet46`, `gpt54mini`) cannot be executed from this package; open-weight constructors may use `--execute`. E4 has no paid Direct/RT generator in-repo.

---

## Artifact Availability

| Artifact | In public git? | How to obtain |
|---|---|---|
| Gold schemata (`datasets/`) | Yes | Clone |
| PRIMARY audit CSVs / LaTeX (`*_AUDIT/`) | Yes | Clone |
| E0 Direct predictions (5 models × 2 datasets) | No (gitignored) | `scripts/download_artifacts.py --experiment E0` from `icde2027-e0-verified` |
| E0 PaperMethods per-schema trees | No | Evaluation host / archive baselines under `results/baselines/` |
| E1–E3 raw NL / reconstruction dumps | No | Private experimental hosts (checksums published) |
| E2 GPT-4o-mini round-trip trees | No | Paths in `E2_AUDIT/provenance/` |
| E4 Direct / RT masked reconstructions | No | Inventory via `experiments/E4/check_raw_artifacts.py` |

See [`docs/REPRODUCIBILITY.md`](docs/REPRODUCIBILITY.md) and [`audit/final_release/`](audit/final_release/) for the release inventory.

---

## Citation

If you use SchemaBridge, please cite the ICDE 2027 submission (see [`CITATION.cff`](CITATION.cff)):

```bibtex
@misc{chakrabarti2026schemabridge,
  title        = {How well do LLMs comprehend and design relational database schemata?},
  author       = {Chakrabarti, Sriom and Yang, Sean Bin and Khan, Arijit and Link, Sebastian},
  year         = {2026},
  note         = {Submitted to ICDE 2027},
  howpublished = {\url{https://github.com/iamsriom/SchemaBridge}}
}
```

**Publication status:** Submitted to ICDE 2027; not an accepted proceedings paper at the time of this release. Academic authorship is defined by the paper author list and is independent of GitHub repository ownership.

---

## Contact

Issues and reproducibility questions: open a GitHub issue on [iamsriom/SchemaBridge](https://github.com/iamsriom/SchemaBridge).
