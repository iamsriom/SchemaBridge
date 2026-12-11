# E0 nGED Scoring Consistency Audit

**Verdict: FAIL** (methodological inconsistency between paper definition, Table V/VI numbers, and the current E0 evaluator; published Direct vs baseline nGED comparison is not apples-to-apples)

**Date:** 2026-11-11  
**Scope:** Audit only — no code, prediction, CSV, or LaTeX modifications.  
**Manuscript source:** PDF attachment `Text2Schema_ICDE_2027__3_.pdf` (no editable `.tex` of the full paper on disk).  
**Independent recompute artifacts:** `audit/e0_nged_scoring_audit/`

---

## Executive answers (Section 6)

| # | Question | Answer |
|---|---|---|
| 1 | Is E0 nGED computed consistently across all baseline and Direct methods? | **In current genuine code (`names_only=True`): YES.** **In the published PDF tables: NO.** |
| 2 | Does the implementation match the paper’s general nGED definition? | **Default typed path matches §III mathematically. Authoritative E0 path (`names_only=True`) does not.** |
| 3 | Does the E0 type-independent exception actually exist in the code? | **YES** — `names_only=True` in `reproduce_genuine_tables.py` for baselines and Direct. **NOT stated in the PDF §III / §V-B.** |
| 4 | Are the reported E0 nGED numbers correct and reproducible? | **Partially.** RSchema Table VI baselines ≈ Variant A. RSchema Table V/VI Direct ≈ Variant B (typed, legacy-ish). SchemaBench PDF open rows match **few-shot**, not Direct. Closed models unverifiable. |
| 5 | Do `tab:e0_overall` / `tab:e0_baselines` need correction? | **YES.** |
| 6 | Clarification-only vs recompute? | **Must recompute (or replace) Direct nGED for a fair E0 comparison; clarification alone is insufficient unless numbers also change to match one consistent definition.** |

---

## 1. Metric definitions in the paper

### §III-E Schema-level distance (nGED)

From the PDF (Evaluation Metrics):

- \(\mathcal{T}=\mathcal{C}_T\)
- \(\mathcal{A}=\{(t,c,\mathit{family}(\tau),\nu)\}\) — **includes type family and nullability**
- \(\mathcal{F}=\mathcal{C}_R\)
- Denominator: \(\max(|\mathcal{T}|+|\mathcal{A}|+|\mathcal{F}|+|\hat{\mathcal{T}}|+|\hat{\mathcal{A}}|+|\hat{\mathcal{F}}|, 1)\)
- Aggregation: **mean nGED over schemata** (macro over schemas)
- Explicit claim: *“nGED is sensitive to domain errors”* (type mismatch costs two units)

### §V-B E0

- Describes Direct construction vs one-shot / one-shot+CoT / few-shot baselines
- Tables: **Table V** (`tab:e0_overall`), **Table VI** (`tab:e0_baselines`)
- **No type-independent E0 exception** appears in the PDF text

### Implication

The manuscript’s general definition is **Variant B (type-sensitive)**. Any E0 “type-independent structural nGED” exception lives only in repo docs/code (`experiments/E0/README.md`, `reproduce_genuine_tables.py`), not in the audited PDF.

---

## 2. Implemented nGED calculation (evidence)

### Core functions

| Piece | File | Lines | Behavior |
|---|---|---:|---|
| Attribute labels | `src/metrics.py` | 215–245 | Default: `(col, type_family, nullability)`; `names_only=True` → `col` only |
| FK edges | `src/metrics.py` | 248–261 | Directed `(src_table, src_cols, dst_table, dst_cols)`, name-normalized |
| Edit cost + denom | `src/metrics.py` | 269–291 | Symmetric diffs; denom = `max(gold_size + pred_size, 1)` |
| nGED API | `src/metrics.py` | 294–318 | `normalized_graph_edit_distance(..., names_only=...)` |
| Per-schema call | `src/evaluator.py` | 292–335 | Passes `names_only` through |
| Empty failure | `src/evaluator.py` | 348–384 | Empty pred → nGED = 1.0 |
| Macro mean | `src/evaluator.py` | 387–424 | Mean over schemas (+ optional pad with 1.0) |
| E0 Direct | `experiments/E0/reproduce_genuine_tables.py` | 738–778, 839–878 | **`names_only=True`** |
| E0 baselines | `experiments/E0/reproduce_genuine_tables.py` | 919–975 | **`names_only=True`** after synthetic DDL conversion |
| Synthetic types helper | `src/evaluator.py` | 87–143 | Logical attrs → `varchar(255) NOT NULL` |

### What contributes to nGED

| Element | In nGED? | Notes |
|---|---|---|
| Tables | Yes | Set of normalized table names |
| Attributes | Yes | Names only **or** `(name, type_family, nullability)` |
| Foreign keys | Yes | Directed multi-column edges |
| PK / UNIQUE | **No direct term** | Entity F1 only; may affect FK column presence indirectly |
| Identifier normalization | Yes | `normalize_rschema_name` (Exp4-style) |

### Formula verification

Independent flat-set recomputation of the published equation matches `graph_edit_cost` on a sample schema (`audit/e0_nged_scoring_audit/formula_equivalence_check.json`):

- Variant A equal: **True**
- Variant B equal: **True**

Denominator uses **sum of sizes**, matching the paper equation (and the working Exp4 code). Vendored docstrings that say `max(gold, pred)` are wrong; code/paper use the sum.

### Historical typed evaluator (no `names_only`)

`third_party/evaluate_exp4_text2schema.py` lines 260–326 and `RSchema_ExpResults4/Code/evaluate_exp4_text2schema.py` always use typed column labels — this produced the archived Direct RSchema means.

---

## 3. Baselines vs Direct consistency

### Current genuine E0 protocol

**Consistent:** both baselines and Direct call `evaluate_schema_pair(..., names_only=True)`.

### Published PDF tables

**Inconsistent:**

| Method family | Predictions | Gold for nGED | Effective attribute labels | Matches |
|---|---|---|---|---|
| RSchema baselines | Untyped logical JSON | Logical → synthetic `varchar/NOT NULL` | Types cancel when names match → **≈ Variant A** | Table VI baseline nGED |
| RSchema Direct | Typed DDL | Logical → synthetic `varchar/NOT NULL` | Real pred types vs synthetic gold → **Variant B** | Table V / VI Direct ≈ 0.73x |
| SchemaBench baselines | Untyped logical | Real typed DDL gold | Synthetic pred types vs real gold → **inflated typed distance** | PDF SB “Direct” open rows = **few-shot** (~0.90) |
| SchemaBench Direct | Typed DDL | Real typed DDL | True Variant B | Older dump ~0.83 (legacy typed), not PDF 0.90 |

### Baseline typing details

- Baseline outputs are **untyped** logical schemas (no SQL types).
- Evaluation converts them with `gold_answer_to_metadata_and_ddl` → **synthetic** `varchar(255) NOT NULL` (`reproduce_genuine_tables.py` 962–975; historical `evaluate_paper_methods_exp4_metrics.py` 345–387).
- They are **not** scored as bare `(table, column)` in the historical typed path; synthetic types are invented.
- Under `names_only=True`, those synthetics are ignored → equivalent to `(t,c)`.
- On RSchema, Variant A and synthetic typed nGED are **bit-identical** (types cancel). Proven in recompute CSV.
- On SchemaBench, synthetic typed baseline nGED is **much worse** than names-only (real gold types ≠ synthetic pred types). Example: Few-shot CodeLlama A=0.829112 vs B_synth=0.917844; archived few-shot = **0.900515** (PDF Table V open CodeLlama).

### Crucial concern (confirmed)

Published Table VI places **type-penalized Direct** next to **type-cancelled (RSchema) baselines**. Direct looks worse on nGED partly because of domain labels, not only structure. That violates fair method comparison.

---

## 4–5. Independent recomputation vs manuscript

### Provenance of published numbers

| Cell group | Provenance | Artifact |
|---|---|---|
| RSchema Direct open (0.734/0.764/0.733) | Exp4 typed nGED vs logical→synthetic gold | `results/metrics/archived/e0_rschema_exp4_evaluation.json` (CodeLlama 0.733066, DeepSeek 0.732677, Llama 0.775104); report 2026-06-15 |
| RSchema baselines (Table VI) | PaperMethods + Exp4 typed helper (synthetic both sides) | `LLM4DBdesign_PaperMethods/Results/paper_methods_evaluation.json` |
| SchemaBench PDF open (0.901/0.898/0.893) | **PaperMethods few-shot**, not Exp2 Direct | `SchemaBench/PaperMethods/Results/schemabench_paper_methods_evaluation.json` |
| SchemaBench older Direct dump (0.831/0.843/0.795) | Typed Direct, closer to `legacy=True` | `configs/paper_reference_values.json`; HALL4 freeze |
| Claude / GPT Direct | **No complete prediction sets** | RSchema: 37/518 Claude, 1/518 GPT; SchemaBench: **0** files |

### Variant definitions used here

- **Variant A:** `attributes = {(table, column)}` via `names_only=True`
- **Variant B:** `attributes = {(table, column, type_family, nullability)}` via `names_only=False`
- Baseline Variant B without inventing types: **N/C** (not computable)
- `B_synth_hist`: diagnostic only (historical synthetic typing)

### Comparison table (6+ dp where recomputed)

Paper nGED = values from PDF Tables V–VI.  
`Match?` = rounds to paper at 3 dp under that variant.

#### Table V / Direct (`tab:e0_overall`)

| Dataset | Model | Method | Paper nGED | Recomputed A | Recomputed B | Match? |
|---|---|---|---:|---:|---:|---|
| RSchema | CodeLlama-13B | Direct | 0.734 | 0.583048 | 0.733662 | **B** (3dp→0.734) |
| RSchema | Llama-3.1-8B | Direct | 0.764 | 0.636531 | 0.778758 | **Neither** (legacy B=0.769551; archive=0.775104) |
| RSchema | DeepSeek-Coder-6.7B | Direct | 0.733 | 0.561173 | 0.739657 | **≈B legacy** (legacy B=0.732915→0.733) |
| RSchema | Claude Sonnet 4.6 | Direct | 0.780 | 0.967686* | 0.984150* | **INCONCLUSIVE** (37/518 preds) |
| RSchema | GPT-5.4-mini | Direct | 0.777 | 0.998333* | 0.999210* | **INCONCLUSIVE** (1/518 preds) |
| SchemaBench | CodeLlama-13B | Direct | 0.901† | 0.795215 | 0.856933 | **Neither as Direct**; †=few-shot archive 0.900515 |
| SchemaBench | Llama-3.1-8B | Direct | 0.898† | 0.820570 | 0.871906 | **Neither as Direct**; †=few-shot 0.897993 |
| SchemaBench | DeepSeek-Coder-6.7B | Direct | 0.893† | 0.747911 | 0.824633 | **Neither as Direct**; †=few-shot 0.893447 |
| SchemaBench | Claude Sonnet 4.6 | Direct | 0.685 | N/A | N/A | **Missing preds** |
| SchemaBench | GPT-5.4-mini | Direct | 0.760 | N/A | N/A | **Missing preds** |

\*Empty-padded incomplete runs (missing → nGED=1).  
†PDF Table V SchemaBench open rows equal PaperMethods **few-shot**, not Exp2 Direct. Older Direct-looking dump: 0.831/0.843/0.795 ≈ legacy typed Direct (0.832312/0.843745/0.801035).

#### Table VI baselines + Direct (`tab:e0_baselines`) — RSchema (PDF)

| Dataset | Model | Method | Paper nGED | Recomputed A | Recomputed B | Match? |
|---|---|---|---:|---:|---|---|
| RSchema | CodeLlama-13B | One-shot | 0.613 | 0.612563 | N/C (B_synth=0.612563) | **A** |
| RSchema | CodeLlama-13B | One-shot+CoT | 0.668 | 0.667833 | N/C (B_synth=0.667833) | **A** |
| RSchema | CodeLlama-13B | Few-shot | 0.541 | 0.540318 | N/C (B_synth=0.540318) | **A** (3dp paper 0.541 vs 0.540) |
| RSchema | Llama-3.1-8B | One-shot | 0.603 | 0.601814 | N/C (B_synth=0.601814) | **A**≈ (archive 0.602746) |
| RSchema | Llama-3.1-8B | One-shot+CoT | 0.670 | 0.669653 | N/C (B_synth=0.669653) | **A** |
| RSchema | Llama-3.1-8B | Few-shot | 0.548 | 0.546518 | N/C (B_synth=0.546518) | **A**≈ |
| RSchema | DeepSeek-Coder-6.7B | One-shot | 0.720 | 0.718249 | N/C (B_synth=0.718249) | **A**≈ |
| RSchema | DeepSeek-Coder-6.7B | One-shot+CoT | 0.849 | 0.848162 | N/C (B_synth=0.848162) | **A** |
| RSchema | DeepSeek-Coder-6.7B | Few-shot | 0.530 | 0.528038 | N/C (B_synth=0.528038) | **A**≈ |
| RSchema | CodeLlama-13B | Direct | 0.734 | 0.583048 | 0.733662 | **B** |
| RSchema | Llama-3.1-8B | Direct | 0.764 | 0.636531 | 0.778758 | **Neither cleanly** |
| RSchema | DeepSeek-Coder-6.7B | Direct | 0.733 | 0.561173 | 0.739657 / legacy 0.732915 | **B legacy** |

PDF Table VI is RSchema-only. SchemaBench baseline recomputes (for completeness):

| Dataset | Model | Method | Paper nGED | Recomputed A | B | B_synth_hist | Notes |
|---|---|---|---:|---:|---|---:|---|
| SchemaBench | CodeLlama-13B | Few-shot | 0.901 (as PDF V) | 0.829112 | N/C | 0.917844 | PDF V matches archive few-shot typed path 0.900515, not A |
| SchemaBench | Llama-3.1-8B | Few-shot | 0.898 (as PDF V) | 0.833843 | N/C | 0.910615 | Archive 0.897993 |
| SchemaBench | DeepSeek-Coder-6.7B | Few-shot | 0.893 (as PDF V) | 0.826579 | N/C | 0.909608 | Archive 0.893447 |

Full machine-readable rows: `audit/e0_nged_scoring_audit/e0_nged_variant_recompute.csv`.

### Which implementation reproduces the manuscript?

| Block | Reproducing procedure |
|---|---|
| RSchema Direct open nGED | **Variant B** (typed); DeepSeek needs `legacy=True` for exact 3dp; Llama still drifts vs paper 0.764 |
| RSchema baseline nGED | **Variant A** ≡ synthetic typed (types cancel) |
| SchemaBench PDF open “Direct” | **Few-shot PaperMethods typed-vs-real-gold**, not Direct Exp2 |
| Current genuine Tables V/VI FINAL | **Variant A** for all methods — **does not match PDF Direct** |

### Discrepancy taxonomy

1. **Scoring definition mismatch (Direct vs baselines):** paper mixes Variant B Direct with Variant-A-equivalent baselines.
2. **Wrong SchemaBench population in PDF Table V open rows:** few-shot substituted for Direct.
3. **Incomplete closed-model predictions:** Claude/GPT paper nGED not reproducible.
4. **Llama Direct residual:** paper 0.764 ≠ current preds under A or B (archive 0.775; legacy B 0.770) — possible alternate prediction set or post-processing not on disk.
5. **Parser legacy:** small nGED shifts (`legacy=True` recovers DeepSeek 0.733 and SchemaBench Direct ~0.83).
6. **Rounding:** several baseline A values are 0.001 below paper 3dp (0.540 vs 0.541) — archive often matches paper 3dp exactly.

---

## 6. Correct fix (evidence-based)

### Findings mapped to actions

1. **Consistency across methods (published):** FAIL — Direct typed, baselines effectively type-independent on RSchema; SchemaBench open Table V not even Direct.
2. **Match to §III definition:** Typed implementation matches; E0 genuine `names_only` does not; PDF never documents the exception.
3. **Type-independent exception in code:** YES (`names_only=True`).
4. **Reported numbers:** Only partially reproducible; comparison unfair.
5. **Tables need correction:** YES.
6. **Clarification-only insufficient** if Direct rows keep 0.73x while baselines stay ~0.54–0.67.

### Recommended scientific fix (retain fair comparison)

Use **one** nGED definition for all E0 methods:

**Preferred for E0 comparability:** Variant A (type-independent structural) for baselines **and** Direct, because baselines lack valid domain labels.

Then:

1. Replace Table V/VI Direct nGED with Variant A values (e.g. RSchema CodeLlama **0.583**, not 0.734).
2. Keep RSchema baseline nGED essentially as published (already ≈ A).
3. Replace SchemaBench open Table V rows with **Direct** Variant A (or B if choosing typed globally) — **not** few-shot.
4. Add an explicit E0 paragraph (see LaTeX below).
5. State that E1–E5 / §III default nGED remain type-sensitive unless separately audited (`names_only` is E0-specific in this repo).

### Exact LaTeX clarification (accurate for Variant A protocol)

```latex
For E0, we compute type-independent structural
nGED by representing attributes as $(t,c)$,
excluding data types and nullability to ensure
comparability between typed Direct outputs
and untyped baseline predictions.
```

**Recommend this clarification only together with recomputed Direct (and SchemaBench) numbers under Variant A.**  
Do **not** add it while retaining PDF Direct nGED 0.73x / SchemaBench 0.90x — that would misdescribe the published figures.

### If retaining §III type-sensitive nGED everywhere

- Recompute baselines **without** claiming Domain/type fairness: either mark baseline nGED as structural-only, or omit baseline nGED.
- Do **not** invent synthetic types and call the metric comparable to Direct.
- Still must fix SchemaBench Table V open rows (few-shot ≠ Direct).

### Other experiments

E0’s `names_only=True` is localized to the E0 genuine evaluator. Default `normalized_graph_edit_distance` remains typed (`names_only=False`). E2/E3/E5 paths in this repo do not flip `names_only`. The paper should state explicitly if E0 uses a different attribute representation than E2–E5.

---

## PASS / FAIL / INCONCLUSIVE scorecard

| Check | Status |
|---|---|
| Implementation of set-diff + sum normalizer matches §III math | **PASS** |
| Flat-set equivalence of implementation | **PASS** |
| E0 code uses same nGED flag for baselines and Direct | **PASS** (`names_only=True`) |
| PDF §III definition matches E0 genuine code | **FAIL** |
| PDF documents E0 type-independent exception | **FAIL** (absent) |
| Published baseline vs Direct nGED comparable | **FAIL** |
| RSchema baseline nGED reproducible (Variant A) | **PASS**≈ |
| RSchema Direct nGED reproducible as published (Variant B) | **PASS**≈ (CodeLlama/DeepSeek); Llama **FAIL** |
| SchemaBench Table V open = Direct | **FAIL** (equals few-shot) |
| Claude/GPT Direct nGED | **INCONCLUSIVE** (missing/incomplete preds) |
| Can retain existing numerical results unchanged | **FAIL** |

---

## Whether existing numerical results can be retained

| Result block | Retain? |
|---|---|
| RSchema Table VI One-shot / CoT / Few-shot nGED | **Yes** (≈ Variant A / archive) |
| RSchema Table V/VI Direct nGED 0.73x | **No**, if E0 claims fair structural comparison or type-independent metric |
| SchemaBench Table V open 0.90x | **No** (wrong method: few-shot) |
| SchemaBench Claude/GPT | **No** until predictions exist |
| Current `E0_TABLE_*_FINAL` Variant A numbers | Valid for a **corrected** manuscript under the proposed clarification — not equal to the current PDF Direct cells |

---

## Missing artifacts

- Editable ICDE LaTeX manuscript (PDF only).
- Complete Claude Sonnet 4.6 / GPT-5.4-mini E0 Direct predictions (both datasets).
- Prediction set that reproduces Llama Direct paper nGED **0.764** exactly.
- SchemaBench Exp2 archived evaluation JSON that produced the older 0.831 Direct dump (recovered approximately via `legacy=True` typed).

---

## Recompute commands (read-only; for reviewers)

```bash
cd /data/SchemaBridge
# Genuine E0 (Variant A, both methods) — does not overwrite originals if redirected
python3 experiments/E0/reproduce_genuine_tables.py --validate-only

# This audit's Variant A/B dump
ls audit/e0_nged_scoring_audit/e0_nged_variant_recompute.csv
```

**Final objective status:** E0 nGED is mathematically well-defined as a set distance, reproducible under stated flags, and consistently applied in the current genuine code — but the **manuscript’s numbers and §III description are not aligned with a single, fair E0 methodology**. Correct before ICDE 2027 submission.
