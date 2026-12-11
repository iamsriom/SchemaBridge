# E5 Inference Efficiency Recovery Report

**Date:** 2026-11-09  
**Mode:** Offline recovery only. **No new API calls. No overwrite of experimental outputs.**  
**Authoritative run:** `experiments/e5_small/` (completed 2026-11-07; 120/120 pipelines)

---

## A. Results table

See `tables/e5_efficiency_table.tex` (also reproduced in the chat deliverable).

Means per schema; both stages included. Costs match published Table XI to 4 decimals.

| Dataset | Describer | Lat B/D (s) | Tokens B/D | Cost B/D (USD) | N |
|---|---|---:|---:|---:|---:|
| RSchema | GPT-5.4-mini | 68.4 / 65.8 | 5750 / 7444 | 0.0080 / 0.0116 | 10 |
| RSchema | Claude Sonnet 4.6 | 72.5 / 86.3 | 6293 / 8410 | 0.0186 / 0.0343 | 10 |
| SchemaBench | GPT-5.4-mini | 108.8 / 130.1 | 9496 / 12451 | 0.0181 / 0.0249 | 10 |
| SchemaBench | Claude Sonnet 4.6 | 134.8 / 145.0 | 10243 / 13022 | 0.0341 / 0.0554 | 10 |
| Enterprise-145 | GPT-5.4-mini | 132.5 / 139.4 | 11231 / 13700 | 0.0194 / 0.0250 | 10 |
| Enterprise-145 | Claude Sonnet 4.6 | 165.9 / 164.9 | 12056 / 14248 | 0.0357 / 0.0524 | 10 |

**Tokens** = mean(input+output) across both stages.  
Input/output means are in `outputs/e5_efficiency_means.csv`.

---

## B. Results interpretation (ICDE-style)

Closed-model round-trip cost is dominated by output generation under the fixed GPT-4o-mini constructor: constructor tokens and latency grow with schema size, while the describer mainly shifts cost through longer detailed verbalizations. Claude Sonnet 4.6 is consistently more expensive than GPT-5.4-mini at matched cells because its higher per-token rates compound with longer descriptions, not because reconstruction uses a different constructor. Detailed prompting raises total tokens and USD in every cell; end-to-end latency does not always increase proportionally because reconstruction wall-clock already dominates, especially on SchemaBench and Enterprise-145 large schemata.

---

## C. Provenance

### Source experiment

| Item | Value |
|---|---|
| Experiment ID / package | `e5_small` |
| Script | `experiments/e5_small/scripts/run_e5_small.py` |
| Per-schema results | `experiments/e5_small/outputs/e5_small_per_schema.csv` (120 rows) |
| Provider cache | `experiments/e5_small/cache/raw_runs.jsonl` (240 stage records) |
| Sample manifest | `experiments/e5_small/sample_manifest.csv` (seed 42; 10/dataset) |
| Summary dump | `experiments/e5_small/ALL_RESULTS.txt` |
| Prior paper cost table | `experiments/e5_small/tables/e5_cost_table.tex` |
| Cost audit vs paper | `experiments/E_all_tables_audit/e5_recompute.json` (12/12 cost cells match) |
| Pricing config | `experiments/e5/pricing.json` (used for estimates; **reported $ from provider_usage**) |
| Prompts | E1 basic/detailed via `experiments/e5` describer path; constructor `gpt-4o-mini` |

### Models

| Role | Model ID (recorded) |
|---|---|
| Describer | `gpt-5.4-mini` or `claude-sonnet-4-6` |
| Constructor | `gpt-4o-mini` (fixed; same E2 protocol) |

### Aggregation formulas (per cell = dataset × describer × prompt)

Let \(i\) index the \(N{=}10\) schemata in the fixed sample.

- \(\mathrm{Latency} = \mathrm{mean}_i(\texttt{desc\_latency\_s}_i + \texttt{ctor\_latency\_s}_i)\)  
  Equivalently `mean(total_latency_s)`. Verified: sum of stages equals total for all 120 rows.
- \(\mathrm{InputTok} = \mathrm{mean}_i(\texttt{desc\_input\_tokens}_i + \texttt{ctor\_input\_tokens}_i)\)
- \(\mathrm{OutputTok} = \mathrm{mean}_i(\texttt{desc\_output\_tokens}_i + \texttt{ctor\_output\_tokens}_i)\)
- \(\mathrm{TotalTok} = \mathrm{InputTok} + \mathrm{OutputTok}\)
- \(\mathrm{Cost} = \mathrm{mean}_i(\texttt{total\_cost\_usd}_i)\), with `desc_cost_basis=ctor_cost_basis=provider_usage` for all 120 rows; rounded to 4 decimals for the table (**identical to published costs**).

### Metric status

| Metric | Status | Notes |
|---|---|---|
| API cost | **Recorded** | Provider usage USD; matches Table XI |
| Input / output / total tokens | **Recorded** | From API response metadata in CSV + `raw_runs.jsonl` |
| End-to-end latency | **Recorded** | Per-call wall-clock `latency_s` summed over stages (sequential) |
| Sample size N | **Recorded** | 10 completed schemata per cell; 120/120 pipelines |
| Character-estimated tokens | **Not used** | Forbidden; not applied |

### Cache reuse note

15 of 240 stage calls were reused from cache (`desc_reused`/`ctor_reused`). Latency/tokens/cost for those stages are the **original recorded** provider values stored in the cache, not re-estimated.

### Input / output token means (recovered; not shown in compact table)

| Dataset | Describer | In B/D | Out B/D |
|---|---|---:|---:|
| RSchema | GPT-5.4-mini | 1782 / 2740 | 3969 / 4703 |
| RSchema | Claude Sonnet 4.6 | 2081 / 3215 | 4212 / 5195 |
| SchemaBench | GPT-5.4-mini | 2276 / 3874 | 7220 / 8576 |
| SchemaBench | Claude Sonnet 4.6 | 2714 / 4143 | 7529 / 8879 |
| Enterprise-145 | GPT-5.4-mini | 3128 / 4482 | 8103 / 9218 |
| Enterprise-145 | Claude Sonnet 4.6 | 3659 / 4822 | 8397 / 9426 |

---

## D. Consistency report (E2 vs E5)

### Same by design

| Aspect | E2 | E5 (`e5_small`) | Match? |
|---|---|---|---|
| Constructor | GPT-4o-mini (fixed) | GPT-4o-mini (fixed) | **Yes** |
| Prompt family | E1 basic/detailed | E1 basic/detailed | **Yes** (same prompt files / E5 wrappers) |
| Describer models (closed) | GPT-5.4-mini, Claude Sonnet 4.6 | Same IDs | **Yes** |
| Metrics protocol | Micro F1 over structural elements | Same evaluator path for stored Ref/Dom | **Yes** (for fidelity columns previously reported) |

### Intentional differences (explain Ref F1 gaps; do **not** silently rewrite E2)

| Aspect | E2 (paper Table X) | E5 sample | Effect |
|---|---|---|---|
| Population | Full datasets (RSchema 518, SchemaBench 239, Enterprise 145) | Fixed stratified **N=10** per dataset (seed 42) | Dominant cause of Ref deltas |
| Purpose | Describer fidelity comparison | Inference efficiency (latency/tokens/$) | E5 must not re-litigate E2 rankings |
| Closed-model E2 archives | Paper numbers in `configs/paper_reference_values.json`; local closed E2 preds largely **absent** | Fresh `e5_small` run with full provider logs | E5 costs/latency are independently evidenced; E2 closed Ref cannot be re-scored offline from the same dump |
| Parser | Historical E2 archives lean legacy SCR/extractor | E5 SchemaBench Ref needs robust path (`E_all_tables_audit`) | Parser can move SchemaBench Ref; **not** the cost/latency story |

### Observed Ref F1 discrepancy (illustrative)

Full-set E2 (paper) vs E5 N=10 micro Ref for closed describers:

| Cell | E2 Ref | E5 Ref | Δ |
|---|---:|---:|---:|
| RSchema GPT basic | 0.418 | 0.909 | +0.491 |
| RSchema GPT detailed | 0.958 | 0.857 | −0.101 |
| RSchema Claude basic | 0.403 | 0.971 | +0.568 |
| RSchema Claude detailed | 0.955 | 0.857 | −0.098 |
| SchemaBench GPT basic | 0.228 | 0.968 | +0.740 |
| SchemaBench GPT detailed | 0.909 | 0.833 | −0.076 |
| SchemaBench Claude basic | 0.323 | 0.995 | +0.672 |
| SchemaBench Claude detailed | 0.869 | 0.901 | +0.032 |

**Paper wording recommendation:** State that E5 reports efficiency on a **fixed stratified subsample** with the E2 constructor protocol, and that referential/domain F1 belong in E2 (full population). Do **not** claim E5 Ref supersedes E2. The large basic-prompt gap is expected under small-N stratification (FK-dense easy schemata inflate micro Ref) plus possible independent closed-model run variance; it is **not** evidence to edit E2 cells without a full closed-model archive re-evaluation.

### Do not cite

- `experiments/e5/outputs/e5_scalability*.csv` / early aggregate tables that **zero-fill** unexecuted N=40 slots (artificially tiny F1).
- Tiny N=1 pilots in `e5_existing_results_audit/table_E_e5_roundtrip_efficiency.csv` pooled with full runs.

---

## E. Missing-data report

| Desired metric | Recovered? | Action |
|---|---|---|
| Latency (s/schema), both stages | **Yes** | From recorded `latency_s` |
| Input / output / total tokens | **Yes** | From provider usage fields |
| API cost USD/schema | **Yes** | Preserved; matches published table |
| N per cell | **Yes** | 10 |
| Full-population closed-model latency/tokens for E2 | **No** | Not required for revised E5 efficiency table |
| Billing CSV exports from OpenAI/Anthropic consoles | **Absent** | Not needed; per-call `provider_usage` present |
| Character-based token estimates | **N/A** | Correctly unused |

**Pilot status:** Not required. No paid API calls executed for this recovery.

---

## Files written by this recovery (new only)

| Path | Content |
|---|---|
| `experiments/e5_efficiency_recovery/tables/e5_efficiency_table.tex` | Publication LaTeX |
| `experiments/e5_efficiency_recovery/outputs/e5_efficiency_means.csv` | Numeric means incl. in/out tokens + medians |
| `experiments/e5_efficiency_recovery/REPORT.md` | This report |

Original `e5_small` outputs were **not** modified.
