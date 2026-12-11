# E0 Hall4 Verification (T/A/E/R micro mean)

- Commit: `2b0e0f17f324867c0c7ea14d81fba39a2a0eb9a4`
- Finished: `2026-11-10T10:24:55Z`
- Formula: \(H=\frac14\sum_{d\in\{T,A,E,R\}} \max(0,P_d-M_d)/P_d\) with micro-summed counts; Domain excluded.
- Failure policy: empty prediction (Hall not forced to 1).
- No LLM / API calls.

## Validation

- PASS empty prediction Hall=0
- PASS exact reconstruction Hall=0
- PASS Domain excluded from Hall4
- PASS historical 5dim still sees Domain FP
- PASS unmatched predicted table raises Hall4
- PASS micro≠macro (micro=0.0200, macro=0.5051)
- PASS 10-case seed42 independent Hall4 recount (0.680969)
- PASS ddl exact Hall=0
- PASS ddl empty Hall=0 nGED=1
- OVERALL PASS

## Table V (Hall4)

| Dataset | Model | nGED | Hall4 | Hall5(hist) | Tables | Attr | Domain | Entity | Ref | failed |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| RSchema | CodeLlama-13B | 0.733 | 0.669 | 0.694 | 0.554 | 0.414 | 0.217 | 0.301 | 0.140 | 0 |
| RSchema | Llama-3.1-8B | 0.768 | 0.695 | 0.720 | 0.572 | 0.360 | 0.175 | 0.191 | 0.090 | 0 |
| RSchema | DeepSeek-Coder-6.7B | 0.733 | 0.595 | 0.632 | 0.566 | 0.440 | 0.214 | 0.389 | 0.183 | 0 |
| SchemaBench | CodeLlama-13B | 0.831 | 0.774 | 0.792 | 0.350 | 0.126 | 0.088 | 0.183 | 0.082 | 0 |
| SchemaBench | Llama-3.1-8B | 0.842 | 0.767 | 0.782 | 0.363 | 0.106 | 0.077 | 0.137 | 0.059 | 0 |
| SchemaBench | DeepSeek-Coder-6.7B | 0.796 | 0.648 | 0.675 | 0.400 | 0.153 | 0.104 | 0.214 | 0.127 | 1 |

## Table VI (Hall4)

| Dataset | Method | Model | nGED | Hall4 | OldMacroHall | Tables | Attr | Domain | Entity | Ref | failed |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| RSchema | One-shot | CodeLlama-13B | 0.613 | 0.727 | 0.621 | 0.602 | 0.384 | 0.384 | 0.142 | 0.038 | 3 |
| RSchema | One-shot+CoT | CodeLlama-13B | 0.668 | 0.737 | 0.724 | 0.582 | 0.333 | 0.333 | 0.050 | 0.007 | 24 |
| RSchema | Few-shot | CodeLlama-13B | 0.541 | 0.589 | 0.490 | 0.614 | 0.466 | 0.466 | 0.367 | 0.112 | 4 |
| RSchema | One-shot | Llama-3.1-8B | 0.603 | 0.714 | 0.669 | 0.583 | 0.405 | 0.405 | 0.241 | 0.106 | 1 |
| RSchema | One-shot+CoT | Llama-3.1-8B | 0.670 | 0.765 | 0.742 | 0.562 | 0.331 | 0.331 | 0.070 | 0.025 | 10 |
| RSchema | Few-shot | Llama-3.1-8B | 0.548 | 0.638 | 0.594 | 0.608 | 0.467 | 0.467 | 0.391 | 0.167 | 1 |
| RSchema | One-shot | DeepSeek-Coder-6.7B | 0.720 | 0.723 | 0.734 | 0.386 | 0.283 | 0.283 | 0.240 | 0.120 | 3 |
| RSchema | One-shot+CoT | DeepSeek-Coder-6.7B | 0.849 | 0.839 | 0.857 | 0.237 | 0.149 | 0.149 | 0.088 | 0.044 | 38 |
| RSchema | Few-shot | DeepSeek-Coder-6.7B | 0.530 | 0.583 | 0.547 | 0.613 | 0.480 | 0.480 | 0.432 | 0.211 | 0 |
| RSchema | Direct | CodeLlama-13B | 0.733 | 0.669 |  | 0.554 | 0.414 | 0.217 | 0.301 | 0.140 | 0 |
| RSchema | Direct | Llama-3.1-8B | 0.768 | 0.695 |  | 0.572 | 0.360 | 0.175 | 0.191 | 0.090 | 0 |
| RSchema | Direct | DeepSeek-Coder-6.7B | 0.733 | 0.595 |  | 0.566 | 0.440 | 0.214 | 0.389 | 0.183 | 0 |
| SchemaBench | One-shot | CodeLlama-13B | 0.909 | 0.805 | 0.776 | 0.350 | 0.123 | 0.046 | 0.129 | 0.022 | 5 |
| SchemaBench | One-shot+CoT | CodeLlama-13B | 0.919 | 0.760 | 0.823 | 0.325 | 0.114 | 0.043 | 0.146 | 0.004 | 33 |
| SchemaBench | Few-shot | CodeLlama-13B | 0.901 | 0.755 | 0.718 | 0.373 | 0.147 | 0.053 | 0.191 | 0.020 | 31 |
| SchemaBench | One-shot | Llama-3.1-8B | 0.901 | 0.817 | 0.839 | 0.360 | 0.137 | 0.053 | 0.165 | 0.029 | 2 |
| SchemaBench | One-shot+CoT | Llama-3.1-8B | 0.902 | 0.792 | 0.828 | 0.383 | 0.127 | 0.050 | 0.140 | 0.014 | 9 |
| SchemaBench | Few-shot | Llama-3.1-8B | 0.898 | 0.791 | 0.827 | 0.378 | 0.140 | 0.052 | 0.189 | 0.034 | 4 |
| SchemaBench | One-shot | DeepSeek-Coder-6.7B | 0.925 | 0.809 | 0.868 | 0.259 | 0.100 | 0.040 | 0.113 | 0.046 | 0 |
| SchemaBench | One-shot+CoT | DeepSeek-Coder-6.7B | 0.913 | 0.756 | 0.818 | 0.341 | 0.111 | 0.044 | 0.161 | 0.020 | 28 |
| SchemaBench | Few-shot | DeepSeek-Coder-6.7B | 0.893 | 0.759 | 0.796 | 0.393 | 0.145 | 0.054 | 0.186 | 0.052 | 1 |
| SchemaBench | Direct | CodeLlama-13B | 0.831 | 0.774 |  | 0.350 | 0.126 | 0.088 | 0.183 | 0.082 | 0 |
| SchemaBench | Direct | Llama-3.1-8B | 0.842 | 0.767 |  | 0.363 | 0.106 | 0.077 | 0.137 | 0.059 | 0 |
| SchemaBench | Direct | DeepSeek-Coder-6.7B | 0.796 | 0.648 |  | 0.400 | 0.153 | 0.104 | 0.214 | 0.127 | 1 |

## Direct-row consistency (exact before rounding)

- RSchema / CodeLlama-13B: V=0.6685805260, VI=0.6685805260, equal=True
- RSchema / Llama-3.1-8B: V=0.6949738335, VI=0.6949738335, equal=True
- RSchema / DeepSeek-Coder-6.7B: V=0.5954712625, VI=0.5954712625, equal=True
- SchemaBench / CodeLlama-13B: V=0.7736291684, VI=0.7736291684, equal=True
- SchemaBench / Llama-3.1-8B: V=0.7669040381, VI=0.7669040381, equal=True
- SchemaBench / DeepSeek-Coder-6.7B: V=0.6483368382, VI=0.6483368382, equal=True

## Old vs new Hall.

### Table V vs historical Hall5

- RSchema / CodeLlama-13B: old5=0.693883, new4=0.668581, Δ=-0.02530247395004037
- RSchema / Llama-3.1-8B: old5=0.7196, new4=0.694974, Δ=-0.02462616650287519
- RSchema / DeepSeek-Coder-6.7B: old5=0.632424, new4=0.595471, Δ=-0.03695273745786687
- SchemaBench / CodeLlama-13B: old5=0.792276, new4=0.773629, Δ=-0.018646831635417027
- SchemaBench / Llama-3.1-8B: old5=0.781571, new4=0.766904, Δ=-0.014666961924048816
- SchemaBench / DeepSeek-Coder-6.7B: old5=0.674573, new4=0.648337, Δ=-0.026236161785835432

### Table VI baselines vs old macro Hall.

- RSchema / One-shot / CodeLlama-13B: old_macro=0.6205436477325789, new4=0.727238, Δ=0.1066944170985008
- RSchema / One-shot+CoT / CodeLlama-13B: old_macro=0.7241435114442792, new4=0.737177, Δ=0.013033807290303456
- RSchema / Few-shot / CodeLlama-13B: old_macro=0.4900726164376486, new4=0.588584, Δ=0.09851144656721272
- RSchema / One-shot / Llama-3.1-8B: old_macro=0.6685296015687381, new4=0.713938, Δ=0.04540803566869922
- RSchema / One-shot+CoT / Llama-3.1-8B: old_macro=0.7420573431074468, new4=0.764615, Δ=0.022557265932575565
- RSchema / Few-shot / Llama-3.1-8B: old_macro=0.5942284804794217, new4=0.637963, Δ=0.04373405462506286
- RSchema / One-shot / DeepSeek-Coder-6.7B: old_macro=0.7343327203576823, new4=0.723114, Δ=-0.011218345546390007
- RSchema / One-shot+CoT / DeepSeek-Coder-6.7B: old_macro=0.8568595471829027, new4=0.838592, Δ=-0.01826796313718526
- RSchema / Few-shot / DeepSeek-Coder-6.7B: old_macro=0.5471019400091806, new4=0.583450, Δ=0.03634847820743348
- SchemaBench / One-shot / CodeLlama-13B: old_macro=0.7756004462925786, new4=0.805091, Δ=0.029490370156197265
- SchemaBench / One-shot+CoT / CodeLlama-13B: old_macro=0.823417834843087, new4=0.760226, Δ=-0.06319226516015308
- SchemaBench / Few-shot / CodeLlama-13B: old_macro=0.7181594787300805, new4=0.755446, Δ=0.0372866071660356
- SchemaBench / One-shot / Llama-3.1-8B: old_macro=0.8391394368728192, new4=0.816708, Δ=-0.022431071763425736
- SchemaBench / One-shot+CoT / Llama-3.1-8B: old_macro=0.8283862207597325, new4=0.791727, Δ=-0.036659456003916846
- SchemaBench / Few-shot / Llama-3.1-8B: old_macro=0.8272605003096745, new4=0.791314, Δ=-0.035946993606497446
- SchemaBench / One-shot / DeepSeek-Coder-6.7B: old_macro=0.8678541135755005, new4=0.808887, Δ=-0.058966876168221605
- SchemaBench / One-shot+CoT / DeepSeek-Coder-6.7B: old_macro=0.8183523133372973, new4=0.756372, Δ=-0.06198017300117198
- SchemaBench / Few-shot / DeepSeek-Coder-6.7B: old_macro=0.7956288981365395, new4=0.759142, Δ=-0.03648695843589189

## Remaining inconsistencies (flagged, not changed here)

- Baseline Table VI **F1/nGED** remain archived **macro** means with failures zero-scored; Direct uses **micro** F1.
- RSchema Domain F1 still uses synthetic gold `varchar(255) NOT NULL` (Domain excluded from Hall. only).
- Claude / GPT-5.4-mini Direct predictions unavailable.

## Outputs

- `results/metrics/reproduced/E0_TABLE_V_HALL4.{csv,json,tex}`
- `results/metrics/reproduced/E0_TABLE_VI_HALL4.{csv,json,tex}`
- Historical Hall5 freeze: `experiments/E0/reference/E0_OVERALL_UNIFIED.*` (pre-Hall4)
