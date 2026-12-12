# Original E3 (historical Exp4) constructor runners

Reference copies recovered from `/data/RSchema_ExpResults4/Code/` and SchemaBridge E0
direct batch scripts. These are **host-path historical runners**, not the portable
dry-run CLI.

Use the portable package instead:

```bash
python3 experiments/E3/prepare_inputs.py --dataset rschema
python3 experiments/E3/run.py --dataset rschema --constructor llama31 --limit 1
PYTHONHASHSEED=0 python3 experiments/E3/evaluate.py
```

Frozen NL (765) + Exp4 reconstructions (3,825) remain private; see `locate_artifacts.py`.
