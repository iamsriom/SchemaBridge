# Fresh-clone validation checklist

```bash
git clone https://github.com/iamsriom/SchemaBridge.git
cd SchemaBridge
pip install -r requirements.txt
pip install -r experiments/E1/requirements-e1-ci.txt
pytest -q tests/test_e4_primary.py tests/test_e3_cli_dryrun.py tests/test_e3_structural.py
python scripts/download_artifacts.py --experiment E0
python scripts/validate_artifacts.py
python experiments/E4/evaluate.py
python experiments/E5/evaluate.py
python experiments/E1/run.py --dataset rschema --model llama31 --prompt detailed --limit 1
python experiments/E3/run.py --dataset rschema --constructor llama31 --limit 1
python experiments/E2/prepare_dataset.py
```

Paid APIs are never required for the default offline path.
