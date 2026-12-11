# Final Reproducibility Report (repair branch)

**Branch:** `research/final-reproducibility-repair`  
**Base:** `origin/main` @ `a361d0a`

| Exp | Code | Historical preds | Independent recomputation | Expected | Evaluated | Fresh-clone | Generation | Final status |
|---|---|---|---|---|---|---|---|---|
| E0 | Complete canonical Hall4/names-only | Direct on verified branch (3,785); PaperMethods local | Tables V+VI recomputed; SchemaBench CoT incomplete | 3785 Direct; 4662 RSchema baselines | Direct complete; baselines mostly complete | Needs `download_artifacts.py` | Direct API opt-in | PARTIAL (SchemaBench CoT gaps) |
| E1 | Portable `run.py` + corrected GPU | Private / not on main | Verified Table VII already on main | 7650 descriptions | Not re-scored in this repair | Dry-run OK | Dry-run default; paid opt-in | CODE_READY; preds restricted |
| E2 | Portable paths + strict new-run | Private PRIMARY trees | Formulas preserved; gold prepare OK | 7650 reconstructions | Gold 145/381/239 validated | Path-portable | Existing run.py | CODE_READY; preds restricted |
| E3 | Generation ported (Hall4); primary eval untouched | Private | New-run dry-run OK | 765 desc + 3825 recon | Isolation CLI ready | Dry-run OK | Open `--execute`; paid disabled | CODE_READY; preds restricted |
| E4 | Aggregate recompute from counts; LaTeX from computed | Audit CSVs on main; raw dumps missing | Aggregate PASS vs reference; raw BLOCKED | Element-level trees | Aggregate ALL Domain 0.196 | Aggregate OK | N/A offline | AGGREGATE-ONLY; raw BLOCKED |
| E5 | Strict recovery + evaluate route | e5_small on main | 36 cells match prior means | 120 pipelines | 120/120 | OK | No rerun | REPRODUCED WITH INCOMPLETE PROVENANCE |

## Commands executed
- `python3 experiments/E0/reproduce_genuine_tables.py --skip-pytest --write-gpm`
- `python3 experiments/E4/recompute_from_audit_artifacts.py --write`
- `python3 experiments/E5/evaluate.py`
- `pytest -q tests/test_e4_primary.py tests/test_e3_*.py`
