# E4 — Masking and structural inferability

**Paper tables:** `tab:e4_split`, `tab:e4_recovery`  
**Offline status:** AGGREGATE-ONLY REPRODUCTION (verified) · raw element-level recompute **BLOCKED** without private Direct/RT trees + `analyze_exp3_inferability.py`

## What is in this package

| Component | Path | Status |
|---|---|---|
| Aggregate recompute (matched/gold) | `recompute_from_audit_artifacts.py`, `evaluate_e4_primary.py` | Available |
| LaTeX from computed metrics | `generate_tables.py` | Available |
| Frozen reference targets | `verified_values.py` | Available |
| DDL masking (1Q1–1Q6) | `masking.py`, `run_masking.py`, `verify_masks.py` | Recovered from Text2ER (shared RNG; `--prefer-stored` for 1Q1) |
| Mask semantics | `MASKING_VERIFICATION.md` | Recovered |
| Enterprise Cases offline analyzers | `vendor/` | Recovered (not paper Exp5) |
| Direct GPT-4o-mini trees | private host paths | **Missing on this host** |
| RT reconstruction trees (full) | private host paths | Partial / incomplete |
| `analyze_exp3_inferability.py` | Text2ER sibling | **Missing** |

## Offline commands (no credentials)

```bash
# Unit-check five mask functions
python3 experiments/E4/verify_masks.py

# Dry-run masking on Enterprise gold DDL
python3 experiments/E4/run.py mask --limit 3
# Prefer historical Case1Q1 masks from LLMTranslations when present
python3 experiments/E4/run_masking.py --prefer-stored --write
python3 experiments/E4/run_masking.py --limit 3 --write   # optional materialize

# Inventory private Direct/RT/Exp5 artifacts
python3 experiments/E4/run.py check-raw

# PRIMARY aggregate reproduction → LaTeX
python3 experiments/E4/evaluate.py
python3 experiments/E4/generate_tables.py
pytest -q tests/test_e4_primary.py
```

## Raw recompute (optional; usually BLOCKED)

Set `SCHEMA_BRIDGE_DATA` (historically `/data`) and optionally `SCHEMA_BRIDGE_TEXT2ER`.
See `results/metrics/reproduced/E4_AUDIT/provenance/E4_SOURCE_INVENTORY.md` and
`docs/REPRODUCE_E4.md`.

Paper Direct paths (examples):

- `LLMTranslations/Cases_GPT4omini/*Mask_T/`
- `SchemaBench/Experiment3_GPT4omini/*Mask_T/`
- `Text2ER/RSchema_ExpResults4/Experiment3_Gpt4omini/*Mask_T/`

Do **not** treat open-weight `Cases` / `Experiment3/Case1Q*` trees as the GPT-4o-mini Direct paper path.
