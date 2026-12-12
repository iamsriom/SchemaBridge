# E4 vendor scripts (from `/data/Text2ER`)

Offline analysis helpers recovered from the research server. These are **not**
the paper Exp5 evaluator (`analyze_exp3_inferability.py` is still missing).

| File | Role |
|---|---|
| `analyze_cases_text2schema.py` | Enterprise Cases → Translations inferability reports |
| `analyze_cases_translations.py` | Element P/R/F1 on CasesTranslations vs gold |
| `evaluate_cases3_text2schema.py` | Cases3 alternate study evaluator |

Canonical paper E4 offline path remains:

```bash
python3 experiments/E4/evaluate.py
python3 experiments/E4/verify_masks.py
python3 experiments/E4/run_masking.py --limit 3
python3 experiments/E4/check_raw_artifacts.py
```
