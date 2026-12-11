# E5 — Inference efficiency

**Status:** REPRODUCED WITH INCOMPLETE PROVENANCE (N=30; `experiments/e5_small/`).

Canonical offline evaluator:

```bash
python3 experiments/E5/evaluate.py
# or
python3 experiments/e5_efficiency_recovery/recover_efficiency_table.py --write
python3 experiments/e5_efficiency_recovery/recover_efficiency_table.py --limit 2  # smoke
```

Do not use the earlier failed `experiments/e5/` zero-fill run.
