# E1 discrepancy notes

Canonical historical offline evaluator: `audit/e1_independent_reproduce.py` (paths via `SCHEMABRIDGE_DATA_ROOT` / packaged `datasets/`).
Canonical open-weight Detailed GPU path: `experiments/E1/run_e1_corrected_gpu.py`.
Portable generation CLI (dry-run default): `experiments/E1/run.py` (from research/e1-e2-reproduction-code).

Known manuscript vs prior verified Table VII deltas (investigate; do not auto-edit manuscript):

| Cell | Manuscript | Prior verified |
|---|---:|---:|
| SchemaBench CodeLlama Detailed BLEU | 2.34 | 2.30 |
| SchemaBench Llama Detailed BLEU | 4.09 | 3.67 |
| SchemaBench DeepSeek Detailed BLEU | 1.71 | 1.66 |
| SchemaBench CodeLlama Detailed ROUGE-L | 0.145 | 0.147 |
| SchemaBench Llama Detailed ROUGE-L | 0.175 | 0.173 |
| SchemaBench DeepSeek Detailed ROUGE-L | 0.141 | 0.144 |
| SchemaBench CodeLlama Detailed BERTScore | 0.802 | 0.803 |
| SchemaBench DeepSeek Detailed BERTScore | 0.792 | 0.793 |
| SchemaBench Llama Basic SCR | 0.404 | 0.405 |

Pinned metrics: sacrebleu==2.6.0, rouge-score==0.1.2, bert-score==0.3.12 (`requirements-e1.txt`).
