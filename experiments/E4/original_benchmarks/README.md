# Original E4 masking / reconstruction runners (Text2ER)

Reference copies from `/data/Text2ER/`:

| File | Role |
|---|---|
| `structural_imputation_pipeline.py` | Mask + open-weight NL (Cases) |
| `structural_imputation_pipeline2.py` | Detailed-prompt Cases2 variant |
| `cases_text2schema_gpt4omini.py` | Paid GPT-4o-mini RT on Cases NL |

Portable offline API in this package:

- `experiments/E4/masking.py` + `run_masking.py` + `verify_masks.py`
- Aggregate tables: `experiments/E4/evaluate.py`

Paper Direct GPT-4o-mini trees and `analyze_exp3_inferability.py` were **not** found
on this host — raw element-level recompute stays BLOCKED (`check_raw_artifacts.py`).
