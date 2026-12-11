# E0 discrepancy notes (2026-12-11)

**Evaluator:** `experiments/E0/reproduce_genuine_tables.py`  
**Protocol:** Hall4 (T/A/E/R), `names_only` nGED, genuine Domain gold (RSchema 381 DDL IDs).  
**Direct preds:** extracted from `origin/icde2027-e0-verified` (3,785 JSON; 5×518 + 5×239).

## Coverage

| Artifact | Status |
|---|---|
| Table V Direct (10 cells × models) | COMPLETE — all five constructors on both datasets |
| RSchema PaperMethods baselines (9×518 = 4,662) | COMPLETE — independent per-schema `results.jsonl` |
| SchemaBench PaperMethods | PARTIAL — Llama CoT 236/239; DeepSeek CoT 217/239 |
| Overall experiment status | INCOMPLETE (SchemaBench CoT gaps only) |

## Protocol notes vs published PDF

See also `E0_NGED_SCORING_AUDIT.md`:

- Published Direct nGED historically mixed typed and names-only scoring; canonical recomputation uses **names-only** for Direct and baselines.
- Hallucination is **Hall4**, not five-dimensional.
- SchemaBench open-weight “Direct” rows in older tables sometimes matched few-shot archives; current Direct dirs are the verified Exp4/Exp2 trees and are evaluated independently.
- `reproduce_table_v.py` / `reproduce_hall4_tables.py` now **delegate** to the genuine evaluator (historical wrappers only).

## Incomplete cells (do not fabricate)

- SchemaBench / One-shot+CoT / Llama-3.1-8B: missing 3 schemas
- SchemaBench / One-shot+CoT / DeepSeek-Coder-6.7B: missing 22 schemas

Recorded model failures inside complete trees are retained (empty-schema scoring), not treated as missing artifacts.
