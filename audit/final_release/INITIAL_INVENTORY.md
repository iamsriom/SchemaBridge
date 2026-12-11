# INITIAL_INVENTORY — E0 / E4 / E5 only

**Date:** 2026-12-11  
**Branch:** `research/e0-e4-e5-reproducibility` (from `origin/main`)

## Working tree snapshot

- Remote: `git@github.com:iamsriom/SchemaBridge.git`
- Integration base: `origin/main`
- E4 primary scripts sourced from: `origin/icde2027-e4-verified`
- Local backup of unpublished WIP: `/tmp/schemabridge_backup_20261211T161100Z`

## E0

| Asset | Location | Status |
|---|---|---|
| Direct predictions (Table V) | `origin/icde2027-e0-verified` (~3,785 JSON) | Available on verified branch; absent from `main` |
| Evaluator | `experiments/E0/reproduce_genuine_tables.py` | On `main` |
| Hall4 helpers | `experiments/E0/reproduce_hall4_tables.py`, `reproduce_table_v.py`, `reference/` | Restored onto integration branch |
| Table VI per-schema baselines | Local PaperMethods trees (not on remotes) | Inventory pending / likely local-only |

## E4

| Asset | Location | Status |
|---|---|---|
| Frozen reference targets | `experiments/E4/verified_values.py` | On verified branch → integration |
| Audit aggregates | `results/metrics/reproduced/E4_AUDIT/` | On verified branch → integration |
| Evidence recompute | `experiments/E4/recompute_from_audit_artifacts.py` | Added on integration branch |
| Private Direct/RT trees | See `E4_AUDIT/provenance/E4_SOURCE_INVENTORY.md` | **Missing locally** (`Experiment3_Gpt4omini`, etc.) |
| Open-weight RSchema masks | `/mnt/text2er-data/Text2ER/RSchema_ExpResults4/Experiment3/` | Present (not GPT-4o-mini Direct paper path) |

## E5

| Asset | Location | Status |
|---|---|---|
| Canonical run | `experiments/e5_small/` (120/120, `raw_runs.jsonl` 240) | On `main` |
| Recovery report/table | `experiments/e5_efficiency_recovery/` | Restored onto integration branch |
| Offline recompute script | `experiments/e5_efficiency_recovery/recover_efficiency_table.py` | Added |

## Explicitly skipped

E1, E2, E3 (already on `main` / verified).
