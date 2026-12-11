# Unresolved discrepancies

1. **E0 SchemaBench CoT**: Llama 236/239 and DeepSeek 217/239 — do not fabricate missing rows.
2. **E0 published PDF nGED**: historical typed vs names-only inconsistency; canonical recomputation uses names-only (see E0_NGED_SCORING_AUDIT.md).
3. **E4 Domain**: manuscript-like 0.409/N≈1574 matches SchemaBench-only; verified aggregate uses pooled ALL 0.196/8578 (see E4_AUDIT/DOMAIN_ELIGIBILITY.md).
4. **E4 Entity non-inferable**: manuscript 0.635 vs audit 0.447 — audit matched/gold retained.
5. **E4 raw recompute**: GPT-4o-mini Direct/RT trees and analyze_exp3_inferability.py not found.
6. **E5 raw_runs**: 233/240 stage keys matched in cross-check (PARTIAL); means still match prior CSV.
7. **E1 manuscript Table VII**: nine known cell deltas documented in E1_DISCREPANCIES.md.
