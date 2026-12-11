# E0 Unified Table V Verification Report

- Started: `2026-11-10T09:59:14Z`
- Finished: `2026-11-10T10:00:34Z`
- Commit: `2b0e0f17f324867c0c7ea14d81fba39a2a0eb9a4`
- Python: `/usr/bin/python3`
- Evaluator: `src.evaluator.evaluate_predictions_dir(legacy=False, include_failures=True)`
- Hallucination: aggregate_hallucination_micro — mean of 5 dimension-wise micro FP rates
- Failure policy: empty prediction against gold; nGED=1; Hall not forced to 1; gold counts in micro F1
- 10-case validation: **PASSED**

## Corrected Table V (readable)

| Dataset | Model | nGED↓ | Hall.↓ | Tables | Attr. | Domain | Entity | Ref. | n | failed |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| RSchema | CodeLlama-13B | 0.733 | 0.694 | 0.554 | 0.414 | 0.217 | 0.301 | 0.140 | 518 | 0 |
| RSchema | Llama-3.1-8B | 0.768 | 0.720 | 0.572 | 0.360 | 0.175 | 0.191 | 0.090 | 518 | 0 |
| RSchema | DeepSeek-Coder-6.7B | 0.733 | 0.632 | 0.566 | 0.440 | 0.214 | 0.389 | 0.183 | 518 | 0 |
| SchemaBench | CodeLlama-13B | 0.831 | 0.792 | 0.350 | 0.126 | 0.088 | 0.183 | 0.082 | 239 | 0 |
| SchemaBench | Llama-3.1-8B | 0.842 | 0.782 | 0.363 | 0.106 | 0.077 | 0.137 | 0.059 | 239 | 0 |
| SchemaBench | DeepSeek-Coder-6.7B | 0.796 | 0.675 | 0.400 | 0.153 | 0.104 | 0.214 | 0.127 | 239 | 1 |

## Coverage / failures

- **RSchema / CodeLlama-13B**: json_files=518, scored=518, failed=0, skipped=0, coverage_ok=True, failures=[]
- **RSchema / Llama-3.1-8B**: json_files=518, scored=518, failed=0, skipped=0, coverage_ok=True, failures=[]
- **RSchema / DeepSeek-Coder-6.7B**: json_files=518, scored=518, failed=0, skipped=0, coverage_ok=True, failures=[]
- **SchemaBench / CodeLlama-13B**: json_files=239, scored=239, failed=0, skipped=0, coverage_ok=True, failures=[]
- **SchemaBench / Llama-3.1-8B**: json_files=239, scored=239, failed=0, skipped=0, coverage_ok=True, failures=[]
- **SchemaBench / DeepSeek-Coder-6.7B**: json_files=239, scored=239, failed=1, skipped=0, coverage_ok=True, failures=[('0001', 'SB-001', 'Expecting property name enclosed in double quotes: line 1 column 2 (char 1)')]

## Old vs new (vs previous manuscript Table V)

| Dataset | Model | Metric | Previous | New | Δ | Reason |
|---|---|---|---:|---:|---:|---|
| RSchema | CodeLlama-13B | nged | 0.734 | 0.733 | -0.001 | corrected parser / Direct recompute |
| RSchema | CodeLlama-13B | halluc | 0.694 | 0.694 | -0.000 | unchanged at 3dp |
| RSchema | CodeLlama-13B | tables | 0.554 | 0.554 | -0.000 | unchanged at 3dp |
| RSchema | CodeLlama-13B | attributes | 0.415 | 0.414 | -0.001 | corrected parser / Direct recompute |
| RSchema | CodeLlama-13B | domain | 0.217 | 0.217 | -0.000 | unchanged at 3dp |
| RSchema | CodeLlama-13B | entity | 0.301 | 0.301 | -0.000 | unchanged at 3dp |
| RSchema | CodeLlama-13B | referential | 0.139 | 0.140 | +0.001 | corrected parser / Direct recompute |
| RSchema | Llama-3.1-8B | nged | 0.764 | 0.768 | +0.004 | corrected parser + unified Hall.; manuscript Llama row previously unsupported |
| RSchema | Llama-3.1-8B | halluc | 0.731 | 0.720 | -0.011 | unified mean-of-5 micro Hall.; corrected parser + unified Hall.; manuscript Llama row previously unsupported |
| RSchema | Llama-3.1-8B | tables | 0.572 | 0.572 | +0.000 | unchanged at 3dp |
| RSchema | Llama-3.1-8B | attributes | 0.375 | 0.360 | -0.015 | corrected parser + unified Hall.; manuscript Llama row previously unsupported |
| RSchema | Llama-3.1-8B | domain | 0.181 | 0.175 | -0.006 | corrected parser + unified Hall.; manuscript Llama row previously unsupported |
| RSchema | Llama-3.1-8B | entity | 0.169 | 0.191 | +0.022 | corrected parser + unified Hall.; manuscript Llama row previously unsupported |
| RSchema | Llama-3.1-8B | referential | 0.102 | 0.090 | -0.012 | corrected parser + unified Hall.; manuscript Llama row previously unsupported |
| RSchema | DeepSeek-Coder-6.7B | nged | 0.733 | 0.733 | -0.000 | unchanged at 3dp |
| RSchema | DeepSeek-Coder-6.7B | halluc | 0.633 | 0.632 | -0.001 | unified mean-of-5 micro Hall. |
| RSchema | DeepSeek-Coder-6.7B | tables | 0.566 | 0.566 | -0.000 | unchanged at 3dp |
| RSchema | DeepSeek-Coder-6.7B | attributes | 0.441 | 0.440 | -0.001 | corrected parser / Direct recompute |
| RSchema | DeepSeek-Coder-6.7B | domain | 0.214 | 0.214 | +0.000 | unchanged at 3dp |
| RSchema | DeepSeek-Coder-6.7B | entity | 0.388 | 0.389 | +0.001 | corrected parser / Direct recompute |
| RSchema | DeepSeek-Coder-6.7B | referential | 0.182 | 0.183 | +0.001 | corrected parser / Direct recompute |
| SchemaBench | CodeLlama-13B | nged | 0.901 | 0.831 | -0.070 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL |
| SchemaBench | CodeLlama-13B | halluc | 0.718 | 0.792 | +0.074 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL; unified mean-of-5 micro Hall. |
| SchemaBench | CodeLlama-13B | tables | 0.373 | 0.350 | -0.023 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL |
| SchemaBench | CodeLlama-13B | attributes | 0.147 | 0.126 | -0.021 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL |
| SchemaBench | CodeLlama-13B | domain | 0.053 | 0.088 | +0.035 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL |
| SchemaBench | CodeLlama-13B | entity | 0.191 | 0.183 | -0.008 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL |
| SchemaBench | CodeLlama-13B | referential | 0.020 | 0.082 | +0.062 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL |
| SchemaBench | Llama-3.1-8B | nged | 0.898 | 0.842 | -0.056 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL |
| SchemaBench | Llama-3.1-8B | halluc | 0.827 | 0.782 | -0.045 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL; unified mean-of-5 micro Hall. |
| SchemaBench | Llama-3.1-8B | tables | 0.378 | 0.363 | -0.015 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL |
| SchemaBench | Llama-3.1-8B | attributes | 0.140 | 0.106 | -0.034 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL |
| SchemaBench | Llama-3.1-8B | domain | 0.052 | 0.077 | +0.025 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL |
| SchemaBench | Llama-3.1-8B | entity | 0.189 | 0.137 | -0.052 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL |
| SchemaBench | Llama-3.1-8B | referential | 0.034 | 0.059 | +0.025 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL |
| SchemaBench | DeepSeek-Coder-6.7B | nged | 0.893 | 0.796 | -0.097 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL; includes 1 empty-scored failure(s) |
| SchemaBench | DeepSeek-Coder-6.7B | halluc | 0.796 | 0.675 | -0.121 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL; unified mean-of-5 micro Hall.; includes 1 empty-scored failure(s) |
| SchemaBench | DeepSeek-Coder-6.7B | tables | 0.393 | 0.400 | +0.007 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL; includes 1 empty-scored failure(s) |
| SchemaBench | DeepSeek-Coder-6.7B | attributes | 0.145 | 0.153 | +0.008 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL; includes 1 empty-scored failure(s) |
| SchemaBench | DeepSeek-Coder-6.7B | domain | 0.054 | 0.104 | +0.050 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL; includes 1 empty-scored failure(s) |
| SchemaBench | DeepSeek-Coder-6.7B | entity | 0.186 | 0.214 | +0.028 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL; includes 1 empty-scored failure(s) |
| SchemaBench | DeepSeek-Coder-6.7B | referential | 0.052 | 0.127 | +0.075 | manuscript SchemaBench open rows were few_shot/macro, not Direct gold-NL; includes 1 empty-scored failure(s) |

## Other tables needing recomputation

- **Table VI (E0 prompting baselines)**: currently uses macro Hall. with failures→1.0. Must be recomputed under the unified micro Hall. / empty-failure policy if claimed comparable to Table V.
- **Table IX (E3 constructor isolation)**: intended Hall. column; artifacts missing; when available, use the same unified micro Hall. definition.
- **E1 / E2 / E4 / E5**: no published Hall. column dependent on this change (E2 computes per-dim rates in reports only). No silent remapping of macro→micro.

## Methodological limitations

- RSchema gold Domain uses synthetic `varchar(255) NOT NULL` (annotation has no SQL types); Domain F1 remains under that protocol.
- Claude Sonnet 4.6 and GPT-5.4-mini Direct E0 predictions are unavailable.
- No new LLM inference was performed.

## 10-case checks

- PASS micro≠macro on unequal sizes (micro=0.0200, macro=0.5051)
- PASS empty prediction Hall=0, nGED=1, gold counts retained
- PASS 10-case validation
