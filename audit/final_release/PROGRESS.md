# PROGRESS — E0/E4/E5 reproducibility

## 2026-12-11

### Done
- Branched `research/e0-e4-e5-reproducibility` from `origin/main`.
- Integrated E4 primary scripts + `E4_AUDIT` from `icde2027-e4-verified`.
- Added `experiments/E4/recompute_from_audit_artifacts.py` (evidence CSV → Tables X/XI).
- Default `evaluate_e4_primary.py` now runs audit recompute; frozen export is explicit.
- Added E5 `recover_efficiency_table.py`; means match prior `e5_efficiency_means.csv`.
- Smoke: E5 `--limit 2` (PubMed_Diabetes, SB-137) stage sums OK.
- Smoke: E4 `--smoke` Domain + MT Tables PASS vs reference.
- Full E4 audit recompute PASS; `pytest tests/test_e4_primary.py` PASS (6).

### Status labels
- E4: VERIFIED FROM ORIGINAL ELEMENT-LEVEL RECORDS (released audit aggregates). Raw Direct/RT dumps still private/BLOCKED locally.
- E5: REPRODUCED WITH INCOMPLETE PROVENANCE (offline means verified; cache reuse / no billing exports).

### Skipped (per plan)
- E1–E3 work.
- Paid API calls.
- Full raw-dump E4 recompute (artifacts absent).
