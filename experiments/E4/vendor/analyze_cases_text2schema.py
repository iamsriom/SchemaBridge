#!/usr/bin/env python3
"""
Comprehensive Text2Schema analysis for LLMTranslations/CasesTranslations.

Pipeline under study:
  gold DDL → masked DDL (Cases) → NL via source LLM (Mistral / CodeLlama)
           → reconstructed schema via GPT-4o-mini (CasesTranslations)

Outputs (default: Text2ER/CasesText2SchemaAnalysis/):
  - analysis_summary.json          full structured results
  - report_by_llm.md               results distinguished by source LLM
  - report_inferability.md         inferable vs non-inferable masking analysis
  - report_qualitative_patterns.md precision/recall shortcomings (qualitative)
  - report_full.txt                combined human-readable report

Usage:
  cd Text2ER && .venv/bin/python analyze_cases_text2schema.py
  .venv/bin/python analyze_cases_text2schema.py --out-dir /path/to/output
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent

# Resolve data paths (/data is the canonical mount; fall back to workspace sibling)
def _first_existing(*paths: str | Path) -> Path:
    for p in paths:
        path = Path(p)
        if path.exists():
            return path
    return Path(paths[0])


SCHEMA_DIR = _first_existing("/data/Text2ER/schema", SCRIPT_DIR / "schema")
CASES_DIR = _first_existing("/data/LLMTranslations/Cases", "/mnt/text2er-data/LLMTranslations/Cases")
CASES_TRANSLATIONS = _first_existing(
    "/data/LLMTranslations/CasesTranslations",
    "/mnt/text2er-data/LLMTranslations/CasesTranslations",
)
DEFAULT_OUT = SCRIPT_DIR / "CasesText2SchemaAnalysis"

TEXT2SCHEMA_LLM = "gpt-4o-mini"
SOURCE_LLMS = ("mistral", "codellama")

PREC_RECALL_GAP = 0.25  # |recall - precision| threshold for hallucination / under-prediction

CASE_META: dict[str, dict[str, Any]] = {
    "1Q1": {
        "label": "Table masked (one table removed)",
        "mask_target": "One entire table hidden from masked DDL",
        "inferability": "non_inferable",
        "inferable_elements": ["visible_tables", "visible_columns", "visible_fks"],
        "non_inferable_elements": ["hidden_table", "hidden_table_columns", "hidden_table_fks"],
        "llm_can_succeed_when": (
            "Source NL describes only visible tables; Text2Schema recovers visible structure. "
            "Hidden table recovery requires guessing from dangling FK references (rare)."
        ),
    },
    "1Q2": {
        "label": "Attributes masked (PK/FK structure only)",
        "mask_target": "Non-key column definitions removed; PK/FK column names remain",
        "inferability": "mixed",
        "inferable_elements": ["tables", "pk_fk_columns", "fk_relationships"],
        "non_inferable_elements": ["non_key_columns", "column_types_for_non_key"],
        "llm_can_succeed_when": (
            "LLM recovers key columns from NL (often copied from constraint lines). "
            "Non-key attributes must be hallucinated or omitted."
        ),
    },
    "1Q3": {
        "label": "Domain integrity masked (types, NULL/NOT NULL)",
        "mask_target": "Data types, nullability, defaults stripped",
        "inferability": "mostly_inferable",
        "inferable_elements": ["tables", "columns", "pk", "unique", "fks"],
        "non_inferable_elements": ["exact_types", "nullability", "defaults"],
        "llm_can_succeed_when": (
            "Structure is fully visible in masked DDL; LLM can recover tables/columns/FKs well. "
            "Types/nullability are partially inferable from NL semantics (dates, amounts, names)."
        ),
    },
    "1Q4": {
        "label": "Entity integrity masked (PRIMARY KEY, UNIQUE)",
        "mask_target": "PK and UNIQUE constraints removed",
        "inferability": "partially_inferable",
        "inferable_elements": ["tables", "columns", "fks"],
        "non_inferable_elements": ["primary_keys", "unique_constraints"],
        "llm_can_succeed_when": (
            "Columns and FKs visible; PK often inferable from `_id` naming and FK targets. "
            "Composite PKs and UNIQUE constraints are harder."
        ),
    },
    "1Q5": {
        "label": "Referential integrity masked (FOREIGN KEY, REFERENCES)",
        "mask_target": "All FK/REFERENCES lines removed",
        "inferability": "partially_inferable",
        "inferable_elements": ["tables", "columns", "primary_keys", "unique"],
        "non_inferable_elements": ["foreign_keys"],
        "llm_can_succeed_when": (
            "Full table/column/PK structure visible; FKs inferable from `_id` / `table_id` naming "
            "and NL relationship descriptions."
        ),
    },
    "1Q6": {
        "label": "All table names anonymized (table_1, table_2, …)",
        "mask_target": "Semantic table names replaced with placeholders",
        "inferability": "partially_inferable",
        "inferable_elements": ["column_names", "relationships", "pk", "fks"],
        "non_inferable_elements": ["original_table_names"],
        "llm_can_succeed_when": (
            "Source NL often maps table_N to semantic names (cities, countries). "
            "Text2Schema can recover meaningful names if NL disambiguates placeholders."
        ),
    },
}

INFERABILITY_GROUPS = {
    "non_inferable": ["1Q1"],
    "mixed": ["1Q2"],
    "partially_inferable": ["1Q4", "1Q5", "1Q6"],
    "mostly_inferable": ["1Q3"],
}


# ---------------------------------------------------------------------------
# Shared evaluation helpers (aligned with analyze_cases_translations.py)
# ---------------------------------------------------------------------------

def load_json(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def normalize_name(s: str) -> str:
    return (s or "").strip().lower()


def parse_ddl_tables(ddl: str) -> set[str]:
    return {normalize_name(m.group(1)) for m in re.finditer(
        r"CREATE\s+TABLE\s+[`'\"]?(\w+)[`'\"]?", ddl, re.IGNORECASE
    )}


def parse_ddl_columns(ddl: str) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    pat = re.compile(
        r"CREATE\s+TABLE\s+[`'\"]?(\w+)[`'\"]?\s*\((.*?)\)\s*(?:ENGINE|;)",
        re.DOTALL | re.IGNORECASE,
    )
    for m in pat.finditer(ddl):
        table = normalize_name(m.group(1))
        body = m.group(2)
        cols: set[str] = set()
        for line in body.split("\n"):
            line = line.strip().rstrip(",")
            if not line or line.upper().startswith(("PRIMARY", "FOREIGN", "UNIQUE", "KEY", "CONSTRAINT", ")")):
                continue
            col_match = re.match(r"[`'\"]?(\w+)[`'\"]?", line)
            if col_match:
                cols.add(normalize_name(col_match.group(1)))
        for pk in re.finditer(r"PRIMARY\s+KEY\s*\(([^)]+)\)", body, re.IGNORECASE):
            for c in pk.group(1).split(","):
                cols.add(normalize_name(c))
        for fk in re.finditer(r"FOREIGN\s+KEY\s*\(([^)]+)\)", body, re.IGNORECASE):
            for c in fk.group(1).split(","):
                cols.add(normalize_name(c))
        out[table] = cols
    return out


def parse_ddl_fks(ddl: str) -> list[tuple[str, list[str], str, list[str]]]:
    fks: list[tuple[str, list[str], str, list[str]]] = []
    pattern = re.compile(
        r"FOREIGN\s+KEY\s+\(([^)]+)\)\s+REFERENCES\s+[`'\"]?(\w+)[`'\"]?\s*\(([^)]+)\)",
        re.IGNORECASE,
    )
    for m in pattern.finditer(ddl):
        from_cols = [normalize_name(c) for c in m.group(1).split(",")]
        to_table = normalize_name(m.group(2))
        to_cols = [normalize_name(c) for c in m.group(3).split(",")]
        chunk = ddl[: m.start()]
        last_create = list(re.finditer(r"CREATE\s+TABLE\s+[`'\"]?(\w+)[`'\"]?", chunk, re.IGNORECASE))
        if last_create:
            from_table = normalize_name(last_create[-1].group(1))
            fks.append((from_table, from_cols, to_table, to_cols))
    return fks


def parse_ddl_primary_unique(ddl: str) -> tuple[list[tuple[str, list[str]]], list[tuple[str, list[str]]]]:
    primaries: list[tuple[str, list[str]]] = []
    uniques: list[tuple[str, list[str]]] = []
    table_pattern = re.compile(
        r"CREATE\s+TABLE\s+[`'\"]?(\w+)[`'\"]?\s*\((.*?)\)\s*(?:ENGINE|;)",
        re.DOTALL | re.IGNORECASE,
    )
    for m in table_pattern.finditer(ddl):
        table = normalize_name(m.group(1))
        body = m.group(2)
        for pk in re.finditer(r"PRIMARY\s+KEY\s+\(([^)]+)\)", body, re.IGNORECASE):
            cols = [normalize_name(c) for c in pk.group(1).split(",")]
            primaries.append((table, cols))
        for uq in re.finditer(r"UNIQUE\s+(?:KEY|INDEX)\s+[^(\s]*\s*\(([^)]+)\)", body, re.IGNORECASE):
            cols = [normalize_name(c) for c in uq.group(1).split(",")]
            uniques.append((table, cols))
    return primaries, uniques


def extract_schema_from_metadata(meta: dict) -> tuple[set[str], dict[str, set[str]], dict[str, dict[str, dict]]]:
    tables = set(meta.get("tables", []))
    cols_by_table: dict[str, set[str]] = {}
    info_by_table: dict[str, dict[str, dict]] = {}
    for t, cols in (meta.get("columns_by_table") or {}).items():
        cols_set: set[str] = set()
        info: dict[str, dict] = {}
        for c in cols:
            name = c.get("COLUMN_NAME") or ""
            cols_set.add(name)
            info[name] = {
                "DATA_TYPE": (c.get("DATA_TYPE") or "").lower(),
                "IS_NULLABLE": (c.get("IS_NULLABLE") or "").upper(),
                "COLUMN_KEY": (c.get("COLUMN_KEY") or "").upper(),
                "COLUMN_TYPE": (c.get("COLUMN_TYPE") or "").lower(),
            }
        cols_by_table[t] = cols_set
        info_by_table[t] = info
    return tables, cols_by_table, info_by_table


def schema_difficulty(table_count: int, column_count: int) -> str:
    if table_count <= 3 and column_count <= 30:
        return "easy"
    if table_count <= 15 and column_count <= 150:
        return "medium"
    return "hard"


@dataclass
class SchemaMetrics:
    table_recall: float
    table_precision: float
    attr_recall: float
    attr_precision: float
    domain_type_recall: float
    domain_type_precision: float
    domain_null_recall: float
    domain_null_precision: float
    entity_pri_recall: float
    entity_pri_precision: float
    entity_uni_recall: float
    entity_uni_precision: float
    ref_fk_recall: float
    ref_fk_precision: float
    ref_composite_recall: float
    ref_composite_precision: float
    original_tables: int
    original_attrs: int
    predicted_tables: int
    predicted_attrs: int
    original_fks: int
    predicted_fks: int
    difficulty: str
    matched_tables: int
    attr_matched: int
    domain_matched: int
    entity_original_constraints: int
    entity_predicted_constraints: int
    entity_matched_constraints: int
    fk_matched: int
    # inferability splits
    inferable_attr_recall: float = 0.0
    inferable_attr_precision: float = 0.0
    non_inferable_attr_recall: float = 0.0
    non_inferable_attr_precision: float = 0.0
    inferable_attr_gold: int = 0
    inferable_attr_pred: int = 0
    inferable_attr_matched: int = 0
    non_inferable_attr_gold: int = 0
    non_inferable_attr_pred: int = 0
    non_inferable_attr_matched: int = 0
    hidden_table_recall: float = 0.0
    hidden_tables_gold: int = 0
    hidden_tables_recovered: int = 0


def evaluate_one(
    original_meta: dict,
    original_ddl: str,
    predicted_meta: dict,
    predicted_ddl: str,
    table_count: int,
    column_count: int,
    inferable_cols_by_table: dict[str, set[str]] | None = None,
    hidden_tables: set[str] | None = None,
) -> SchemaMetrics | None:
    try:
        orig_tables, orig_cols, orig_info = extract_schema_from_metadata(original_meta)
        pred_tables, pred_cols, pred_info = extract_schema_from_metadata(predicted_meta)
    except Exception:
        return None

    orig_tables_norm = {normalize_name(t): t for t in orig_tables}
    pred_tables_norm = {normalize_name(t): t for t in pred_tables}
    matched_tables = set(orig_tables_norm) & set(pred_tables_norm)

    table_recall = len(matched_tables) / len(orig_tables) if orig_tables else 1.0
    table_precision = len(matched_tables) / len(pred_tables) if pred_tables else 1.0

    attr_match = 0
    attr_original = 0
    attr_predicted = 0
    domain_type_match = 0
    domain_type_total_orig = 0
    domain_type_total_pred = 0
    domain_null_match = 0
    domain_null_total_orig = 0
    domain_null_total_pred = 0

    inf_gold = inf_pred = inf_match = 0
    ninf_gold = ninf_pred = ninf_match = 0

    for tn in matched_tables:
        ot, pt = orig_tables_norm[tn], pred_tables_norm[tn]
        oc = orig_cols.get(ot, set())
        pc = pred_cols.get(pt, set())
        oc_norm = {normalize_name(c): c for c in oc}
        pc_norm = {normalize_name(c): c for c in pc}
        matched_cols = set(oc_norm) & set(pc_norm)
        attr_match += len(matched_cols)
        attr_original += len(oc)
        attr_predicted += len(pc)

        inferable_set = {normalize_name(c) for c in (inferable_cols_by_table or {}).get(ot, oc)}
        for cn in matched_cols:
            ocol, pcol = oc_norm[cn], pc_norm[cn]
            oi = orig_info.get(ot, {}).get(ocol, {})
            pi = pred_info.get(pt, {}).get(pcol, {})
            otype = (oi.get("DATA_TYPE") or "").lower()
            ptype = (pi.get("DATA_TYPE") or "").lower()
            domain_type_total_orig += 1
            domain_type_total_pred += 1
            type_ok = otype == ptype or (
                otype in ("int", "tinyint", "smallint", "mediumint", "bigint")
                and ptype in ("int", "tinyint", "smallint", "mediumint", "bigint")
            ) or (otype in ("varchar", "char", "text") and ptype in ("varchar", "char", "text"))
            if type_ok:
                domain_type_match += 1
            onull = (oi.get("IS_NULLABLE") or "").upper() == "YES"
            pnull = (pi.get("IS_NULLABLE") or "").upper() == "YES"
            domain_null_total_orig += 1
            domain_null_total_pred += 1
            if onull == pnull:
                domain_null_match += 1

            if cn in inferable_set:
                inf_gold += 1
                inf_pred += 1
                inf_match += 1
            else:
                ninf_gold += 1
                ninf_pred += 1
                ninf_match += 1

        for cn in oc_norm:
            if cn not in matched_cols:
                if cn in inferable_set:
                    inf_gold += 1
                else:
                    ninf_gold += 1
        for cn in pc_norm:
            if cn not in matched_cols:
                if cn in inferable_set:
                    inf_pred += 1
                else:
                    ninf_pred += 1

    attr_recall = attr_match / attr_original if attr_original else 1.0
    attr_precision = attr_match / attr_predicted if attr_predicted else 1.0
    domain_type_recall = domain_type_match / domain_type_total_orig if domain_type_total_orig else 1.0
    domain_type_precision = domain_type_match / domain_type_total_pred if domain_type_total_pred else 1.0
    domain_null_recall = domain_null_match / domain_null_total_orig if domain_null_total_orig else 1.0
    domain_null_precision = domain_null_match / domain_null_total_pred if domain_null_total_pred else 1.0

    inferable_attr_recall = inf_match / inf_gold if inf_gold else 1.0
    inferable_attr_precision = inf_match / inf_pred if inf_pred else 1.0
    non_inferable_attr_recall = ninf_match / ninf_gold if ninf_gold else 1.0
    non_inferable_attr_precision = ninf_match / ninf_pred if ninf_pred else 1.0

    orig_pk, orig_uq = parse_ddl_primary_unique(original_ddl)
    pred_pk, pred_uq = parse_ddl_primary_unique(predicted_ddl)

    def pk_uq_match(orig_list, pred_list):
        om = {(normalize_name(t), tuple(sorted(normalize_name(c) for c in cols))) for t, cols in orig_list}
        pm = {(normalize_name(t), tuple(sorted(normalize_name(c) for c in cols))) for t, cols in pred_list}
        return len(om & pm), len(om), len(pm)

    pk_m, pk_orig, pred_pk_n = pk_uq_match(orig_pk, pred_pk)
    entity_pri_recall = pk_m / pk_orig if pk_orig else 1.0
    entity_pri_precision = pk_m / pred_pk_n if pred_pk_n else 1.0
    uq_m, uq_orig, pred_uq_n = pk_uq_match(orig_uq, pred_uq)
    entity_uni_recall = uq_m / uq_orig if uq_orig else 1.0
    entity_uni_precision = uq_m / pred_uq_n if pred_uq_n else 1.0

    orig_fks = parse_ddl_fks(original_ddl)
    pred_fks = parse_ddl_fks(predicted_ddl)
    orig_fk_set = {
        (normalize_name(t), tuple(normalize_name(c) for c in cols), normalize_name(tt), tuple(normalize_name(c) for c in refs))
        for t, cols, tt, refs in orig_fks
    }
    pred_fk_set = {
        (normalize_name(t), tuple(normalize_name(c) for c in cols), normalize_name(tt), tuple(normalize_name(c) for c in refs))
        for t, cols, tt, refs in pred_fks
    }
    fk_match = len(orig_fk_set & pred_fk_set)
    ref_fk_recall = fk_match / len(orig_fk_set) if orig_fk_set else 1.0
    ref_fk_precision = fk_match / len(pred_fk_set) if pred_fk_set else 1.0

    orig_comp_set = {(normalize_name(t), tuple(normalize_name(c) for c in cols)) for t, cols, _, _ in orig_fks if len(cols) > 1}
    pred_comp_set = {(normalize_name(t), tuple(normalize_name(c) for c in cols)) for t, cols, _, _ in pred_fks if len(cols) > 1}
    comp_match = len(orig_comp_set & pred_comp_set)
    ref_composite_recall = comp_match / len(orig_comp_set) if orig_comp_set else 1.0
    ref_composite_precision = comp_match / len(pred_comp_set) if pred_comp_set else 1.0

    hidden_tables_gold = len(hidden_tables or set())
    hidden_tables_recovered = 0
    hidden_table_recall = 0.0
    if hidden_tables:
        ht_norm = {normalize_name(t) for t in hidden_tables}
        pred_norm = set(pred_tables_norm)
        hidden_tables_recovered = len(ht_norm & pred_norm)
        hidden_table_recall = hidden_tables_recovered / hidden_tables_gold if hidden_tables_gold else 0.0

    return SchemaMetrics(
        table_recall=table_recall,
        table_precision=table_precision,
        attr_recall=attr_recall,
        attr_precision=attr_precision,
        domain_type_recall=domain_type_recall,
        domain_type_precision=domain_type_precision,
        domain_null_recall=domain_null_recall,
        domain_null_precision=domain_null_precision,
        entity_pri_recall=entity_pri_recall,
        entity_pri_precision=entity_pri_precision,
        entity_uni_recall=entity_uni_recall,
        entity_uni_precision=entity_uni_precision,
        ref_fk_recall=ref_fk_recall,
        ref_fk_precision=ref_fk_precision,
        ref_composite_recall=ref_composite_recall,
        ref_composite_precision=ref_composite_precision,
        original_tables=len(orig_tables),
        original_attrs=attr_original,
        predicted_tables=len(pred_tables),
        predicted_attrs=attr_predicted,
        original_fks=len(orig_fks),
        predicted_fks=len(pred_fks),
        difficulty=schema_difficulty(table_count, column_count),
        matched_tables=len(matched_tables),
        attr_matched=attr_match,
        domain_matched=domain_type_match,
        entity_original_constraints=len(orig_pk) + len(orig_uq),
        entity_predicted_constraints=len(pred_pk) + len(pred_uq),
        entity_matched_constraints=pk_m + uq_m,
        fk_matched=fk_match,
        inferable_attr_recall=inferable_attr_recall,
        inferable_attr_precision=inferable_attr_precision,
        non_inferable_attr_recall=non_inferable_attr_recall,
        non_inferable_attr_precision=non_inferable_attr_precision,
        inferable_attr_gold=inf_gold,
        inferable_attr_pred=inf_pred,
        inferable_attr_matched=inf_match,
        non_inferable_attr_gold=ninf_gold,
        non_inferable_attr_pred=ninf_pred,
        non_inferable_attr_matched=ninf_match,
        hidden_table_recall=hidden_table_recall,
        hidden_tables_gold=hidden_tables_gold,
        hidden_tables_recovered=hidden_tables_recovered,
    )


def agg_metrics(metrics_list: list[SchemaMetrics]) -> dict:
    if not metrics_list:
        empty = {"gold": 0, "recreated": 0, "matched": 0, "precision": 0.0, "recall": 0.0, "f1": 0.0}
        return {"n": 0, "tables": empty, "attributes": empty, "domain": empty, "entity": empty, "referential": empty}

    g_t = sum(m.original_tables for m in metrics_list)
    r_t = sum(m.predicted_tables for m in metrics_list)
    m_t = sum(m.matched_tables for m in metrics_list)
    g_a = sum(m.original_attrs for m in metrics_list)
    r_a = sum(m.predicted_attrs for m in metrics_list)
    m_a = sum(m.attr_matched for m in metrics_list)
    m_d = sum(m.domain_matched for m in metrics_list)
    g_e = sum(m.entity_original_constraints for m in metrics_list)
    r_e = sum(m.entity_predicted_constraints for m in metrics_list)
    m_e = sum(m.entity_matched_constraints for m in metrics_list)
    g_fk = sum(m.original_fks for m in metrics_list)
    r_fk = sum(m.predicted_fks for m in metrics_list)
    m_fk = sum(m.fk_matched for m in metrics_list)

    def row(g, r, m):
        prec = m / r if r else 0.0
        rec = m / g if g else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
        return {"gold": g, "recreated": r, "matched": m, "precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4)}

    return {
        "n": len(metrics_list),
        "tables": row(g_t, r_t, m_t),
        "attributes": row(g_a, r_a, m_a),
        "domain": row(g_a, r_a, m_d),
        "entity": row(g_e, r_e, m_e),
        "referential": row(g_fk, r_fk, m_fk),
        "inferable_attributes": row(
            sum(m.inferable_attr_gold for m in metrics_list),
            sum(m.inferable_attr_pred for m in metrics_list),
            sum(m.inferable_attr_matched for m in metrics_list),
        ),
        "non_inferable_attributes": row(
            sum(m.non_inferable_attr_gold for m in metrics_list),
            sum(m.non_inferable_attr_pred for m in metrics_list),
            sum(m.non_inferable_attr_matched for m in metrics_list),
        ),
        "hidden_tables": row(
            sum(m.hidden_tables_gold for m in metrics_list),
            sum(m.predicted_tables for m in metrics_list),
            sum(m.hidden_tables_recovered for m in metrics_list),
        ),
    }


# ---------------------------------------------------------------------------
# Inferability extraction from Cases masked DDL
# ---------------------------------------------------------------------------

def inferable_columns_q2(gold_ddl: str, masked_ddl: str) -> dict[str, set[str]]:
    """Columns visible in masked DDL (PK/FK lines) mapped to gold table names."""
    gold_cols = parse_ddl_columns(gold_ddl)
    masked_cols = parse_ddl_columns(masked_ddl)
    gold_tables = list(gold_cols.keys())
    masked_tables = list(masked_cols.keys())
    if len(gold_tables) != len(masked_tables):
        return {t: masked_cols.get(t, set()) for t in gold_cols}
    mapping = dict(zip(sorted(gold_tables), sorted(masked_tables)))
    out: dict[str, set[str]] = {}
    for gt, mt in mapping.items():
        out[gt] = masked_cols.get(mt, set())
    return out


def hidden_tables_q1(gold_ddl: str, masked_ddl: str) -> set[str]:
    gold_t = parse_ddl_tables(gold_ddl)
    masked_t = parse_ddl_tables(masked_ddl)
    hidden = gold_t - masked_t
    orig_names = {normalize_name(m.group(1)) for m in re.finditer(
        r"CREATE\s+TABLE\s+[`'\"]?(\w+)[`'\"]?", gold_ddl, re.IGNORECASE
    )}
    return {t for t in orig_names if normalize_name(t) in hidden or t in hidden}


def build_inferability_context(case_id: str, gold_ddl: str, cases_json: dict | None) -> tuple[dict[str, set[str]] | None, set[str] | None]:
    masked = (cases_json or {}).get("masked_ddl") or ""
    if case_id == "1Q1" and masked:
        return None, hidden_tables_q1(gold_ddl, masked)
    if case_id == "1Q2" and masked:
        return inferable_columns_q2(gold_ddl, masked), None
    if case_id in ("1Q3", "1Q4", "1Q5", "1Q6"):
        return parse_ddl_columns(gold_ddl), None
    return None, None


# ---------------------------------------------------------------------------
# Qualitative pattern detection
# ---------------------------------------------------------------------------

def hallucination_flags(m: SchemaMetrics) -> list[str]:
    flags = []
    pairs = [
        ("attr", m.attr_recall, m.attr_precision),
        ("table", m.table_recall, m.table_precision),
        ("fk", m.ref_fk_recall, m.ref_fk_precision),
        ("pk", m.entity_pri_recall, m.entity_pri_precision),
        ("domain_type", m.domain_type_recall, m.domain_type_precision),
    ]
    for name, rec, prec in pairs:
        if prec > 0 and (rec - prec) > PREC_RECALL_GAP:
            flags.append(f"{name}_hallucination")
        if prec > 0 and (prec - rec) > PREC_RECALL_GAP:
            flags.append(f"{name}_underpredict")
    return flags


def failure_modes(m: SchemaMetrics) -> list[str]:
    modes = []
    if m.table_recall < 0.5:
        modes.append("table_miss")
    if m.attr_recall < 0.5:
        modes.append("attr_miss")
    if m.domain_type_recall < 0.8:
        modes.append("type_error")
    if m.entity_pri_recall < 0.5:
        modes.append("pk_miss")
    if m.ref_fk_recall < 0.5:
        modes.append("fk_miss")
    if m.inferable_attr_recall >= 0.7 and m.non_inferable_attr_recall < 0.3:
        modes.append("good_on_inferable_bad_on_hidden")
    if m.non_inferable_attr_precision > 0.5 and m.non_inferable_attr_recall < 0.2:
        modes.append("hallucinates_hidden_attrs")
    return modes


def nl_mentions_hidden(case_id: str, nl_text: str, gold_ddl: str, cases_json: dict | None) -> dict[str, Any]:
    """Check whether source NL leaks non-inferable information."""
    nl_lower = (nl_text or "").lower()
    result: dict[str, Any] = {"leaks_detected": [], "nl_usable": bool(nl_text and not nl_text.strip().startswith("["))}
    masked = (cases_json or {}).get("masked_ddl") or ""

    if case_id == "1Q1":
        hidden = hidden_tables_q1(gold_ddl, masked) if masked else set()
        for ht in hidden:
            if ht.lower() in nl_lower:
                result["leaks_detected"].append(f"mentions_hidden_table:{ht}")
    elif case_id == "1Q2":
        inferable = inferable_columns_q2(gold_ddl, masked) if masked else {}
        gold_cols = parse_ddl_columns(gold_ddl)
        for table, all_cols in gold_cols.items():
            inf = inferable.get(table, set())
            for col in all_cols - inf:
                if len(col) > 2 and col.lower() in nl_lower:
                    result["leaks_detected"].append(f"mentions_hidden_column:{table}.{col}")
    elif case_id == "1Q6":
        if re.search(r"\btable_\d+\b", nl_lower):
            result["leaks_detected"].append("uses_anonymized_table_names")
        semantic_hits = sum(1 for t in parse_ddl_tables(gold_ddl) if t.lower() in nl_lower)
        result["semantic_table_names_in_nl"] = semantic_hits
    return result


@dataclass
class Record:
    case_id: str
    source_llm: str
    schema_stem: str
    metrics: SchemaMetrics
    hallucination_flags: list[str] = field(default_factory=list)
    failure_modes: list[str] = field(default_factory=list)
    nl_analysis: dict[str, Any] = field(default_factory=dict)


def run_analysis() -> tuple[list[Record], dict]:
    index = load_json(SCHEMA_DIR / "index.json")
    schema_info = {ds["safe_name"]: ds for ds in index.get("datasets", [])}

    records: list[Record] = []
    case_folders = sorted(d.name for d in CASES_TRANSLATIONS.iterdir() if d.is_dir() and d.name.startswith("Case1Q"))

    for folder in case_folders:
        parts = folder.replace("Case", "").split("_T_")
        if len(parts) != 2:
            continue
        case_id = parts[0]
        source_llm = parts[1].lower()
        case_dir = CASES_TRANSLATIONS / folder
        cases_source_dir = CASES_DIR / folder

        for json_path in sorted(case_dir.glob("*.json")):
            stem = json_path.stem
            if stem not in schema_info:
                continue
            meta_path = SCHEMA_DIR / f"{stem}.metadata.json"
            ddl_path = SCHEMA_DIR / f"{stem}.sql"
            if not meta_path.is_file() or not ddl_path.is_file():
                continue
            try:
                original_meta = load_json(meta_path)
                original_ddl = ddl_path.read_text(encoding="utf-8")
                pred_data = load_json(json_path)
                predicted_meta = pred_data.get("metadata") or {}
                predicted_ddl = pred_data.get("ddl") or ""
            except Exception:
                continue
            if not predicted_ddl.strip():
                continue

            cases_json = None
            cases_path = cases_source_dir / f"{stem}.json"
            if cases_path.is_file():
                try:
                    cases_json = load_json(cases_path)
                except Exception:
                    pass

            inferable_cols, hidden_tables = build_inferability_context(case_id, original_ddl, cases_json)
            ds = schema_info[stem]
            m = evaluate_one(
                original_meta,
                original_ddl,
                predicted_meta,
                predicted_ddl,
                ds.get("table_count") or 0,
                ds.get("column_count") or 0,
                inferable_cols_by_table=inferable_cols,
                hidden_tables=hidden_tables,
            )
            if m is None:
                continue

            nl_text = pred_data.get("nl_text") or (cases_json or {}).get("nl_text") or ""
            nl_info = nl_mentions_hidden(case_id, nl_text, original_ddl, cases_json)
            flags = hallucination_flags(m)
            modes = failure_modes(m)
            records.append(Record(case_id, source_llm, stem, m, flags, modes, nl_info))

    # Aggregates
    by_case: dict[str, list[SchemaMetrics]] = defaultdict(list)
    by_llm: dict[str, list[SchemaMetrics]] = defaultdict(list)
    by_case_llm: dict[tuple[str, str], list[SchemaMetrics]] = defaultdict(list)
    by_inferability_group: dict[str, list[SchemaMetrics]] = defaultdict(list)
    by_difficulty: dict[str, list[SchemaMetrics]] = defaultdict(list)

    for r in records:
        by_case[r.case_id].append(r.metrics)
        by_llm[r.source_llm].append(r.metrics)
        by_case_llm[(r.case_id, r.source_llm)].append(r.metrics)
        by_difficulty[r.metrics.difficulty].append(r.metrics)
        group = CASE_META.get(r.case_id, {}).get("inferability", "unknown")
        by_inferability_group[group].append(r.metrics)

    agg = {
        "overall": agg_metrics([r.metrics for r in records]),
        "by_case": {c: agg_metrics(by_case[c]) for c in sorted(by_case)},
        "by_source_llm": {llm: agg_metrics(by_llm[llm]) for llm in sorted(by_llm)},
        "by_case_llm": {f"{c}_{llm}": agg_metrics(by_case_llm[(c, llm)]) for (c, llm) in sorted(by_case_llm)},
        "by_inferability_group": {g: agg_metrics(by_inferability_group[g]) for g in sorted(by_inferability_group)},
        "by_difficulty": {d: agg_metrics(by_difficulty[d]) for d in ("easy", "medium", "hard")},
    }

    # Pattern counts
    hall_counts: dict[str, Counter] = {llm: Counter() for llm in SOURCE_LLMS}
    fail_counts: dict[str, Counter] = {llm: Counter() for llm in SOURCE_LLMS}
    nl_leak_counts: Counter = Counter()
    for r in records:
        for f in r.hallucination_flags:
            hall_counts.setdefault(r.source_llm, Counter())[f] += 1
        for f in r.failure_modes:
            fail_counts.setdefault(r.source_llm, Counter())[f] += 1
        for leak in r.nl_analysis.get("leaks_detected", []):
            nl_leak_counts[leak.split(":")[0]] += 1

    qualitative = build_qualitative_patterns(records, agg, hall_counts, fail_counts, nl_leak_counts)

    summary = {
        "generated_at": datetime.now().isoformat(),
        "text2schema_llm": TEXT2SCHEMA_LLM,
        "source_llms": list(by_llm.keys()),
        "total_records": len(records),
        "case_meta": CASE_META,
        "aggregates": agg,
        "hallucination_counts_by_llm": {k: dict(v) for k, v in hall_counts.items()},
        "failure_mode_counts_by_llm": {k: dict(v) for k, v in fail_counts.items()},
        "nl_leak_counts": dict(nl_leak_counts),
        "qualitative_patterns": qualitative,
        "per_schema": [
            {
                "case": r.case_id,
                "source_llm": r.source_llm,
                "schema": r.schema_stem,
                "difficulty": r.metrics.difficulty,
                **{k: round(v, 4) if isinstance(v, float) else v for k, v in asdict(r.metrics).items() if isinstance(v, (int, float, str))},
                "hallucination_flags": r.hallucination_flags,
                "failure_modes": r.failure_modes,
                "nl_leaks": r.nl_analysis.get("leaks_detected", []),
            }
            for r in records
        ],
    }
    return records, summary


def build_qualitative_patterns(
    records: list[Record],
    agg: dict,
    hall_counts: dict[str, Counter],
    fail_counts: dict[str, Counter],
    nl_leak_counts: Counter,
) -> dict[str, Any]:
    """Synthesize qualitative findings on precision (hallucination) vs recall."""
    patterns: dict[str, Any] = {"precision_issues": [], "recall_issues": [], "by_llm": {}, "by_case": {}, "inferability_insights": []}

    # LLM comparison
    for llm in sorted(agg["by_source_llm"]):
        a = agg["by_source_llm"][llm]
        hc = hall_counts.get(llm, Counter())
        fc = fail_counts.get(llm, Counter())
        patterns["by_llm"][llm] = {
            "summary": (
                f"Attr F1={a['attributes']['f1']:.3f}, FK F1={a['referential']['f1']:.3f}, "
                f"Table F1={a['tables']['f1']:.3f}. "
                f"Precision generally {'exceeds' if a['attributes']['precision'] > a['attributes']['recall'] else 'trails'} "
                f"recall on attributes ({a['attributes']['precision']:.3f} vs {a['attributes']['recall']:.3f})."
            ),
            "top_hallucination_flags": hc.most_common(5),
            "top_failure_modes": fc.most_common(5),
            "precision_dominant": a["attributes"]["precision"] > a["attributes"]["recall"] + 0.05,
            "recall_dominant": a["attributes"]["recall"] > a["attributes"]["precision"] + 0.05,
        }

    mistral = agg["by_source_llm"].get("mistral", {})
    codellama = agg["by_source_llm"].get("codellama", {})
    if mistral and codellama:
        patterns["llm_comparison"] = (
            f"Mistral-sourced NL yields higher attribute recall "
            f"({mistral['attributes']['recall']:.3f} vs {codellama['attributes']['recall']:.3f}) and FK recall "
            f"({mistral['referential']['recall']:.3f} vs {codellama['referential']['recall']:.3f}). "
            f"CodeLlama NL tends to produce sparser schemas (fewer recreated tables: "
            f"{codellama['tables']['recreated']} vs {mistral['tables']['recreated']})."
        )

    # Case-level insights
    case_rank = sorted(
        agg["by_case"].items(),
        key=lambda x: (x[1]["attributes"]["f1"] + x[1]["referential"]["f1"] + x[1]["tables"]["f1"]) / 3,
    )
    for case_id, a in case_rank:
        meta = CASE_META.get(case_id, {})
        patterns["by_case"][case_id] = {
            "label": meta.get("label", case_id),
            "inferability": meta.get("inferability"),
            "avg_f1": round((a["attributes"]["f1"] + a["referential"]["f1"] + a["tables"]["f1"]) / 3, 3),
            "precision_vs_recall": (
                "precision > recall (over-predict / hallucinate extra elements)"
                if a["attributes"]["precision"] > a["attributes"]["recall"] + 0.05
                else "recall > precision (under-predict / omit elements)"
                if a["attributes"]["recall"] > a["attributes"]["precision"] + 0.05
                else "balanced"
            ),
            "where_llm_makes_sense": meta.get("llm_can_succeed_when", ""),
        }

    # Global precision issues (hallucination)
    overall = agg["overall"]
    if overall["attributes"]["precision"] > overall["attributes"]["recall"]:
        patterns["precision_issues"].append(
            "Attribute precision exceeds recall: Text2Schema tends to invent columns/tables not in gold "
            "(especially when source NL is verbose or hallucinates during schema→text)."
        )
    if overall["referential"]["precision"] > overall["referential"]["recall"]:
        patterns["precision_issues"].append(
            "FK precision > FK recall: model adds plausible but incorrect foreign keys "
            "(_id naming heuristics, over-connected schemas)."
        )
    if overall["entity"]["precision"] > overall["entity"]["recall"]:
        patterns["precision_issues"].append(
            "PK/UNIQUE precision > recall: extra primary keys declared on obvious id columns "
            "even when gold uses composite or alternate keys."
        )
    pk_hall = sum(hall_counts.get(llm, Counter()).get("pk_hallucination", 0) for llm in hall_counts)
    if pk_hall > 50:
        patterns["precision_issues"].append(
            f"pk_hallucination flagged in {pk_hall} records: declaring PKs on columns that are not gold PKs."
        )
    table_hall = sum(hall_counts.get(llm, Counter()).get("table_hallucination", 0) for llm in hall_counts)
    if table_hall > 30:
        patterns["precision_issues"].append(
            f"table_hallucination in {table_hall} records: extra tables invented (junction tables, lookup tables)."
        )

    # Global recall issues
    patterns["recall_issues"].append(
        f"Low overall table recall ({overall['tables']['recall']:.1%}): many gold tables omitted, "
        "especially Case 1Q1 (hidden table) and large schemas."
    )
    patterns["recall_issues"].append(
        f"Low attribute recall ({overall['attributes']['recall']:.1%}): majority of gold columns missing "
        "in reconstructed schema; worst for Case 1Q2 (non-key columns not in masked input)."
    )
    patterns["recall_issues"].append(
        f"FK recall {overall['referential']['recall']:.1%}: referential structure largely lost unless "
        "explicitly stated in NL (Case 1Q5) or inferable from naming."
    )
    fk_miss = sum(fail_counts.get(llm, Counter()).get("fk_miss", 0) for llm in fail_counts)
    patterns["recall_issues"].append(
        f"fk_miss failure mode in {fk_miss} records: fewer than half of gold FKs recovered."
    )

    # Inferability insights
    for group, case_ids in INFERABILITY_GROUPS.items():
        g_agg = agg["by_inferability_group"].get(group)
        if not g_agg:
            continue
        inf_a = g_agg.get("inferable_attributes", {})
        ninf_a = g_agg.get("non_inferable_attributes", {})
        patterns["inferability_insights"].append({
            "group": group,
            "cases": case_ids,
            "inferable_attr_recall": inf_a.get("recall", 0),
            "non_inferable_attr_recall": ninf_a.get("recall", 0),
            "interpretation": _inferability_interpretation(group, inf_a, ninf_a),
        })

    if nl_leak_counts:
        patterns["nl_leakage"] = (
            f"Source NL leaks non-inferable info in some cases: {dict(nl_leak_counts)}. "
            "When NL mentions hidden tables/columns, Text2Schema may appear to 'recover' non-inferable "
            "elements — partly propagation of schema→text hallucination."
        )

    return patterns


def _inferability_interpretation(group: str, inf_a: dict, ninf_a: dict) -> str:
    ir = inf_a.get("recall", 0)
    nir = ninf_a.get("recall", 0)
    if group == "non_inferable":
        return f"Hidden tables rarely recovered (hidden table recall via aggregates). Non-inferable attr recall {nir:.1%}."
    if group == "mixed":
        return (
            f"Inferable (PK/FK) attr recall {ir:.1%} vs non-inferable {nir:.1%}. "
            "LLM succeeds on key columns visible in masked DDL; fails on hidden attributes."
        )
    if nir > 0 and ir > nir + 0.15:
        return f"Inferable elements recovered much better ({ir:.1%}) than non-inferable ({nir:.1%})."
    if ir > 0.5:
        return f"Most structure inferable from masked input; attr recall on inferable columns {ir:.1%}."
    return f"Inferable recall {ir:.1%}, non-inferable {nir:.1%}."


# ---------------------------------------------------------------------------
# Report writers
# ---------------------------------------------------------------------------

CASE_ORDER = tuple(CASE_META)


def _fmt_count(n: int | float) -> str:
    return f"{int(n):,}"


def _fmt_pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _metric_row(row: dict) -> str:
    return (
        f"| {_fmt_count(row.get('gold', 0))} "
        f"| {_fmt_count(row.get('recreated', 0))} "
        f"| {_fmt_count(row.get('matched', 0))} "
        f"| {_fmt_pct(row.get('precision', 0))} "
        f"| {_fmt_pct(row.get('recall', 0))} "
        f"| {row.get('f1', 0):.3f} |"
    )


_METRIC_HEADER = (
    "| Element | Gold | Recreated | Matched | Precision | Recall | F1 |",
    "|---|---:|---:|---:|---:|---:|---:|",
)
_SCHEMA_ELEMENTS = [
    ("tables", "Tables"),
    ("attributes", "Attributes"),
    ("domain", "Domain (types, nullability)"),
    ("entity", "Entity (PK / UNIQUE)"),
    ("referential", "Referential (FKs)"),
]
_INFERABILITY_ELEMENTS = [
    ("inferable_attributes", "Inferable attributes"),
    ("non_inferable_attributes", "Non-inferable attributes"),
]


def _table_block(ag: dict, title: str) -> list[str]:
    lines = [f"### {title}", ""]
    lines.extend(_METRIC_HEADER)
    for key, label in _SCHEMA_ELEMENTS:
        lines.append(f"| {label} |" + _metric_row(ag.get(key) or {})[1:])
    lines.append("| | | | | | | |")
    for key, label in _INFERABILITY_ELEMENTS:
        lines.append(f"| {label} |" + _metric_row(ag.get(key) or {})[1:])
    lines.append("")
    return lines


def _inferability_overview_table(summary: dict) -> list[str]:
    lines = [
        "## Quick reference: inferable vs non-inferable recall",
        "",
        "| Case | Masking | Class | Inferable recall | Non-inferable recall | Attribute F1 |",
        "|---|---|---|---:|---:|---:|",
    ]
    for case_id in CASE_ORDER:
        a = summary["aggregates"]["by_case"].get(case_id, {})
        meta = CASE_META[case_id]
        inf = a.get("inferable_attributes", {})
        ninf = a.get("non_inferable_attributes", {})
        attr_f1 = a.get("attributes", {}).get("f1", 0)
        lines.append(
            f"| **{case_id}** | {meta['label']} | `{meta['inferability']}` "
            f"| {_fmt_pct(inf.get('recall', 0))} | {_fmt_pct(ninf.get('recall', 0))} | {attr_f1:.3f} |"
        )
    lines.append("")
    return lines


def _case_llm_table(summary: dict) -> list[str]:
    llms = sorted(summary["aggregates"]["by_source_llm"])
    lines = [
        "## Attribute F1 by masking case and source LLM",
        "",
        "| Case | Masking | " + " | ".join(llms) + " |",
        "|---|---|" + "|".join(["---:"] * len(llms)) + "|",
    ]
    for case_id in CASE_ORDER:
        meta = CASE_META[case_id]
        vals = []
        for llm in llms:
            key = f"{case_id}_{llm}"
            v = summary["aggregates"]["by_case_llm"].get(key, {}).get("attributes", {}).get("f1", 0)
            vals.append(_fmt_pct(v))
        lines.append(f"| **{case_id}** | {meta['label']} | " + " | ".join(vals) + " |")
    lines.append("")
    return lines


def _counts_table(summary: dict, title: str, counts_key: str, limit: int = 10) -> list[str]:
    counts_by_llm = summary.get(counts_key, {})
    llms = sorted(counts_by_llm)
    all_flags: set[str] = set()
    for counts in counts_by_llm.values():
        all_flags.update(counts)
    if not llms or not all_flags:
        return []
    flag_totals = [(flag, sum(counts_by_llm[llm].get(flag, 0) for llm in llms)) for flag in all_flags]
    lines = [f"### {title}", ""]
    lines.append("| Flag | " + " | ".join(llms) + " |")
    lines.append("|---|" + "|".join(["---:"] * len(llms)) + "|")
    for flag, _ in sorted(flag_totals, key=lambda x: -x[1])[:limit]:
        lines.append(
            "| " + flag + " | "
            + " | ".join(str(counts_by_llm[llm].get(flag, 0)) for llm in llms)
            + " |"
        )
    lines.append("")
    return lines


def write_report_by_llm(summary: dict, path: Path) -> None:
    overall = summary["aggregates"]["overall"]
    lines = [
        "# Text2Schema Results by Source LLM",
        "",
        "| Setting | Value |",
        "|---|---|",
        f"| Text2Schema model | **{summary['text2schema_llm']}** |",
        f"| Source LLMs (schema→NL) | {', '.join(summary['source_llms'])} |",
        f"| Total evaluations | {_fmt_count(summary['total_records'])} |",
        f"| Masking cases | {', '.join(CASE_ORDER)} |",
        "",
        "## Overall (all masking cases)",
        "",
    ]
    lines.extend(_table_block(overall, "All cases combined"))
    lines.append(
        f"**Headline:** Attribute F1 **{overall.get('attributes', {}).get('f1', 0):.3f}** "
        f"(inferable recall {_fmt_pct(overall.get('inferable_attributes', {}).get('recall', 0))}, "
        f"non-inferable recall {_fmt_pct(overall.get('non_inferable_attributes', {}).get('recall', 0))})."
    )
    lines.append("")

    lines.append("## By source LLM")
    lines.append("")
    for llm in sorted(summary["aggregates"]["by_source_llm"]):
        a = summary["aggregates"]["by_source_llm"][llm]
        lines.extend(_table_block(a, f"Source LLM: {llm}"))
        q = summary["qualitative_patterns"]["by_llm"].get(llm, {})
        if q:
            lines.append(f"**Summary:** {q.get('summary', '')}")
            lines.append("")

    lines.extend(_counts_table(summary, "Hallucination flags by source LLM", "hallucination_counts_by_llm"))
    lines.extend(_counts_table(summary, "Failure modes by source LLM", "failure_mode_counts_by_llm"))
    lines.extend(_case_llm_table(summary))

    if "llm_comparison" in summary["qualitative_patterns"]:
        lines.append("## LLM comparison")
        lines.append("")
        lines.append(summary["qualitative_patterns"]["llm_comparison"])
        lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")


def write_report_inferability(summary: dict, path: Path) -> None:
    lines = [
        "# Masking Inferability Analysis",
        "",
        "Each masking case hides different schema elements. This report compares what is",
        "**theoretically recoverable** from the masked input vs what Text2Schema actually recovers.",
        "",
    ]
    lines.extend(_inferability_overview_table(summary))

    for case_id in CASE_ORDER:
        meta = CASE_META[case_id]
        lines.append(f"## {case_id}: {meta['label']}")
        lines.append("")
        lines.append("| | |")
        lines.append("|---|---|")
        lines.append(f"| **Mask target** | {meta['mask_target']} |")
        lines.append(f"| **Inferability class** | `{meta['inferability']}` |")
        lines.append(f"| **Inferable from masked input** | {', '.join(meta['inferable_elements'])} |")
        lines.append(f"| **Non-inferable (must guess)** | {', '.join(meta['non_inferable_elements'])} |")
        lines.append(f"| **When LLM can succeed** | {meta['llm_can_succeed_when']} |")
        lines.append("")
        a = summary["aggregates"]["by_case"].get(case_id)
        if a:
            lines.extend(_table_block(a, f"Full metrics — {case_id}"))
            inf = a.get("inferable_attributes", {})
            ninf = a.get("non_inferable_attributes", {})
            lines.append(
                f"**Key split:** inferable attribute recall **{_fmt_pct(inf.get('recall', 0))}** "
                f"vs non-inferable **{_fmt_pct(ninf.get('recall', 0))}**."
            )
            lines.append("")

    lines.append("## Inferability groups (aggregated)")
    lines.append("")
    lines.append("| Group | Cases | Inferable recall | Non-inferable recall | Notes |")
    lines.append("|---|---|---:|---:|---|")
    for insight in summary["qualitative_patterns"].get("inferability_insights", []):
        lines.append(
            f"| `{insight['group']}` | {', '.join(insight['cases'])} "
            f"| **{insight['inferable_attr_recall']:.1%}** "
            f"| **{insight['non_inferable_attr_recall']:.1%}** "
            f"| {insight['interpretation']} |"
        )
    lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")


def write_report_qualitative(summary: dict, path: Path) -> None:
    qp = summary["qualitative_patterns"]
    lines = [
        "# Qualitative Patterns: Precision vs Recall",
        "",
        "## Precision issues (hallucination / over-prediction)",
        "",
    ]
    for p in qp.get("precision_issues", []):
        lines.append(f"- {p}")
    lines.append("")
    lines.append("## Recall issues (omission / under-prediction)")
    lines.append("")
    for p in qp.get("recall_issues", []):
        lines.append(f"- {p}")
    lines.append("")
    lines.append("## By masking case")
    lines.append("")
    lines.append("| Case | Masking | Inferability | Avg F1 | Pattern |")
    lines.append("|---|---|---|---:|---|")
    by_case = qp.get("by_case", {})
    for case_id in CASE_ORDER:
        info = by_case.get(case_id, {})
        lines.append(
            f"| **{case_id}** | {info.get('label', CASE_META[case_id]['label'])} "
            f"| `{info.get('inferability', '')}` | {info.get('avg_f1', 0):.3f} "
            f"| {info.get('precision_vs_recall', '')} |"
        )
    lines.append("")
    for case_id in CASE_ORDER:
        info = by_case.get(case_id, {})
        lines.append(f"### {case_id}: {info.get('label', CASE_META[case_id]['label'])}")
        lines.append(f"- **Where LLM can succeed:** {info.get('where_llm_makes_sense', '')}")
        lines.append("")

    lines.append("## Hallucination flag counts by source LLM")
    lines.append("")
    llms = sorted(summary.get("hallucination_counts_by_llm", {}))
    all_flags: set[str] = set()
    for counts in summary.get("hallucination_counts_by_llm", {}).values():
        all_flags.update(counts)
    if llms and all_flags:
        lines.append("| Flag | " + " | ".join(llms) + " |")
        lines.append("|---|" + "|".join(["---:"] * len(llms)) + "|")
        flag_totals = []
        for flag in all_flags:
            total = sum(summary["hallucination_counts_by_llm"][llm].get(flag, 0) for llm in llms)
            flag_totals.append((flag, total))
        for flag, _ in sorted(flag_totals, key=lambda x: -x[1])[:12]:
            lines.append(
                "| " + flag + " | "
                + " | ".join(str(summary["hallucination_counts_by_llm"][llm].get(flag, 0)) for llm in llms)
                + " |"
            )
        lines.append("")

    leak_counts = summary.get("nl_leak_counts", {})
    if leak_counts or qp.get("nl_leakage"):
        lines.append("## NL leakage (schema→text stage)")
        lines.append("")
        if leak_counts:
            lines.append("| Leak type | Records |")
            lines.append("|---|---:|")
            for leak_type, count in sorted(leak_counts.items(), key=lambda x: -x[1]):
                label = leak_type.replace("_", " ")
                lines.append(f"| {label} | {_fmt_count(count)} |")
            lines.append("")
        if qp.get("nl_leakage"):
            lines.append(
                "When NL mentions hidden tables/columns, Text2Schema may appear to 'recover' "
                "non-inferable elements — partly propagation of schema→text hallucination."
            )
            lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


_DIVIDER = "=" * 88
_SECTION = "-" * 88


def _ascii_table(
    headers: list[str],
    rows: list[list[str]],
    aligns: list[str] | None = None,
) -> list[str]:
    if not headers:
        return []
    n = len(headers)
    aligns = aligns or (["l"] + ["r"] * (n - 1))
    all_rows = [headers] + rows
    widths = [max(len(str(row[i])) for row in all_rows) for i in range(n)]

    def _fmt_row(cells: list[str]) -> str:
        parts = []
        for i, cell in enumerate(cells):
            text = str(cell)
            parts.append(text.rjust(widths[i]) if aligns[i] == "r" else text.ljust(widths[i]))
        return "  ".join(parts)

    sep = "  ".join("-" * w for w in widths)
    out = [_fmt_row(headers), sep]
    out.extend(_fmt_row(row) for row in rows)
    return out


def _metrics_table_rows(ag: dict, *, inferability_only: bool = False) -> list[list[str]]:
    rows: list[list[str]] = []
    elements = _INFERABILITY_ELEMENTS if inferability_only else _SCHEMA_ELEMENTS
    for key, label in elements:
        row = ag.get(key) or {}
        rows.append([
            label,
            _fmt_count(row.get("gold", 0)),
            _fmt_count(row.get("recreated", 0)),
            _fmt_count(row.get("matched", 0)),
            _fmt_pct(row.get("precision", 0)),
            _fmt_pct(row.get("recall", 0)),
            f"{row.get('f1', 0):.3f}",
        ])
    return rows


_METRIC_HEADERS = ["Element", "Gold", "Recreated", "Matched", "Precision", "Recall", "F1"]
_METRIC_ALIGNS = ["l", "r", "r", "r", "r", "r", "r"]


def _ascii_metrics_block(ag: dict, title: str) -> list[str]:
    lines = [title, ""]
    lines.extend(_ascii_table(_METRIC_HEADERS, _metrics_table_rows(ag), _METRIC_ALIGNS))
    lines.append("  Inferability split:")
    lines.append("")
    lines.extend(_ascii_table(_METRIC_HEADERS, _metrics_table_rows(ag, inferability_only=True), _METRIC_ALIGNS))
    lines.append("")
    return lines


def _ascii_counts_block(summary: dict, title: str, counts_key: str, limit: int = 10) -> list[str]:
    counts_by_llm = summary.get(counts_key, {})
    llms = sorted(counts_by_llm)
    all_flags: set[str] = set()
    for counts in counts_by_llm.values():
        all_flags.update(counts)
    if not llms or not all_flags:
        return []
    flag_totals = [(flag, sum(counts_by_llm[llm].get(flag, 0) for llm in llms)) for flag in all_flags]
    rows = [
        [flag] + [str(counts_by_llm[llm].get(flag, 0)) for llm in llms]
        for flag, _ in sorted(flag_totals, key=lambda x: -x[1])[:limit]
    ]
    lines = [title, ""]
    lines.extend(_ascii_table(["Flag"] + llms, rows, ["l"] + ["r"] * len(llms)))
    lines.append("")
    return lines


def _plain_section_header(title: str) -> list[str]:
    return ["", _DIVIDER, title.upper(), _DIVIDER, ""]


def _pick_schema_examples(per_schema: list[dict]) -> dict[str, dict]:
    """Pick one representative real schema per pattern for the examples appendix."""
    if not per_schema:
        return {}

    def _score_recall_miss(r: dict) -> float:
        ig = r.get("inferable_attr_gold", 0)
        if ig < 5:
            return -1.0
        return ig * (1.0 - r.get("inferable_attr_recall", 0))

    def _score_hallucination(r: dict) -> float:
        npred = r.get("non_inferable_attr_pred", 0)
        if npred < 3:
            return -1.0
        return npred * (1.0 - r.get("non_inferable_attr_precision", 0))

    def _score_mixed_q2(r: dict) -> float:
        if r.get("case") != "1Q2":
            return -1.0
        ig = r.get("inferable_attr_gold", 0)
        ng = r.get("non_inferable_attr_gold", 0)
        if ig < 2 or ng < 2:
            return -1.0
        return ig + ng + r.get("inferable_attr_matched", 0) + r.get("non_inferable_attr_matched", 0)

    def _score_hidden_table(r: dict) -> float:
        if r.get("case") != "1Q1" or r.get("hidden_tables_gold", 0) < 1:
            return -1.0
        return r.get("non_inferable_attr_pred", 0) + r.get("inferable_attr_gold", 0) * (
            1.0 - r.get("inferable_attr_recall", 0)
        )

    picks: dict[str, dict] = {}
    for key, scorer in [
        ("recall_miss", _score_recall_miss),
        ("hallucination", _score_hallucination),
        ("mixed_1q2", _score_mixed_q2),
        ("hidden_table_1q1", _score_hidden_table),
    ]:
        best = max(per_schema, key=scorer)
        if scorer(best) >= 0:
            picks[key] = best
    return picks


def _real_example_block(rec: dict, label: str, explanation: str) -> list[str]:
    lines = [label, ""]
    lines.append(
        f"  Schema: {rec.get('schema', '?')}  |  Case: {rec.get('case')}  |  "
        f"Source NL LLM: {rec.get('source_llm')}  |  Difficulty: {rec.get('difficulty')}"
    )
    lines.append(f"  {explanation}")
    lines.append("")
    rows = [
        ["Inferable attrs", _fmt_count(rec.get("inferable_attr_gold", 0)),
         _fmt_count(rec.get("inferable_attr_pred", 0)), _fmt_count(rec.get("inferable_attr_matched", 0)),
         _fmt_pct(rec.get("inferable_attr_precision", 0)), _fmt_pct(rec.get("inferable_attr_recall", 0))],
        ["Non-inferable attrs", _fmt_count(rec.get("non_inferable_attr_gold", 0)),
         _fmt_count(rec.get("non_inferable_attr_pred", 0)), _fmt_count(rec.get("non_inferable_attr_matched", 0)),
         _fmt_pct(rec.get("non_inferable_attr_precision", 0)), _fmt_pct(rec.get("non_inferable_attr_recall", 0))],
    ]
    lines.extend(_ascii_table(
        ["Bucket", "Gold", "Recreated", "Matched", "Precision", "Recall"],
        rows, ["l", "r", "r", "r", "r", "r"],
    ))
    extras = []
    if rec.get("hidden_tables_gold"):
        extras.append(
            f"hidden tables gold={rec['hidden_tables_gold']}, recovered={rec.get('hidden_tables_recovered', 0)}"
        )
    if rec.get("hallucination_flags"):
        extras.append(f"flags: {', '.join(rec['hallucination_flags'])}")
    if rec.get("failure_modes"):
        extras.append(f"failures: {', '.join(rec['failure_modes'])}")
    if extras:
        lines.append("  " + "  |  ".join(extras))
    lines.append("")
    return lines


def _inferability_examples_section(summary: dict) -> list[str]:
    lines = [
        "HOW INFERABLE / NON-INFERABLE IS COMPUTED",
        "",
        "  Classification is per column name on matched tables only.",
        "  Gold column in inferable_set  → inferable bucket",
        "  Gold column not in set        → non-inferable bucket",
        "  Predicted-only column         → inferable or non-inferable depending on name",
        "",
        "  inferable_set by case:",
        "    1Q1  all gold columns on visible (matched) tables; hidden table skipped entirely",
        "    1Q2  columns still present in masked DDL (PK/FK names only)",
        "    1Q3–1Q6  all gold columns (mask does not remove column names)",
        "",
        _SECTION,
        "WORKED EXAMPLE A — Case 1Q2 (attributes masked)",
        _SECTION,
        "",
        "  Gold table `orders` (5 columns). Masked DDL keeps PK/FK names only.",
        "",
        "  Column          In masked DDL?   Bucket if in gold",
        "  --------------  --------------   ------------------",
        "  order_id        yes              inferable",
        "  customer_id     yes (FK col)     inferable",
        "  order_date      no               non-inferable",
        "  total_amount    no               non-inferable",
        "  status          no               non-inferable",
        "",
        "  Model predicts: order_id, customer_id, order_date, notes",
        "",
        "  Counting (matched table `orders`):",
        "    Matched gold cols:",
        "      order_id, customer_id     → inferable   gold+1 pred+1 match+1 each",
        "      order_date                → non-inf     gold+1 pred+1 match+1",
        "    Gold missed:",
        "      total_amount, status        → non-inf     gold+1 each (recall loss)",
        "    Predicted only:",
        "      notes                       → non-inf     pred+1 (hallucination; not in inferable_set)",
        "",
        "  Totals:",
        "    Inferable:      gold=2  recreated=2  matched=2  → recall 100%  precision 100%",
        "    Non-inferable:  gold=3  recreated=2  matched=1  → recall  33%  precision  50%",
        "",
        "  Pattern: model copies visible key columns (high inferable precision) but cannot",
        "  reliably recover stripped non-key attrs (low non-inferable recall).",
        "",
        _SECTION,
        "WORKED EXAMPLE B — Case 1Q1 (one table hidden)",
        _SECTION,
        "",
        "  Gold schema: `users` (visible), `sessions` (hidden from masked DDL).",
        "",
        "  Only `users` enters matched_tables. All `users` columns → inferable gold.",
        "  `sessions` columns are never counted (table not matched → no gold in either bucket).",
        "",
        "  Model predicts `users` with 2 correct cols + 3 invented cols:",
        "    Correct matches           → inferable matched",
        "    Invented col names        → non-inferable pred (hallucination)",
        "    Missed `users` cols       → inferable gold only (recall loss)",
        "",
        "  Typical 1Q1 signature: non-inferable gold=0, non-inferable recreated>>0.",
        "",
        _SECTION,
        "PATTERN SUMMARY",
        _SECTION,
        "",
        "  Recall / under-prediction:",
        "    • inferable gold high, matched low → visible structure omitted",
        "    • failure_modes often include attr_miss, table_miss, fk_miss",
        "    • inferable precision stays ~100% when model does predict (correct name)",
        "",
        "  Hallucination / over-prediction:",
        "    • non-inferable recreated >> matched → invented columns",
        "    • predicted tables > matched gold tables → table_hallucination",
        "    • non-inferable precision very low (many wrong extra columns)",
        "",
        "  Mixed (1Q2 only):",
        "    • both buckets have gold > 0; non-inferable recall can exceed inferable",
        "      when NL copies PK/FK names but omits non-key fields",
        "",
    ]

    picks = _pick_schema_examples(summary.get("per_schema", []))
    if picks:
        lines.append(_SECTION)
        lines.append("REAL SCHEMA EXAMPLES (from this evaluation run)")
        lines.append(_SECTION)
        lines.append("")

        if "mixed_1q2" in picks:
            r = picks["mixed_1q2"]
            lines.extend(_real_example_block(
                r,
                "Example 1 — 1Q2 mixed inferable vs non-inferable",
                "Both buckets have gold columns; PK/FK names inferable, stripped attrs non-inferable.",
            ))
        if "recall_miss" in picks:
            r = picks["recall_miss"]
            lines.extend(_real_example_block(
                r,
                "Example 2 — recall / under-prediction",
                f"Many inferable gold columns ({r.get('inferable_attr_gold', 0)}) but few matched "
                f"({r.get('inferable_attr_matched', 0)}); model omits visible structure.",
            ))
        if "hallucination" in picks:
            r = picks["hallucination"]
            lines.extend(_real_example_block(
                r,
                "Example 3 — hallucination / over-prediction",
                f"Model recreated {_fmt_count(r.get('non_inferable_attr_pred', 0))} non-inferable "
                f"columns but only {_fmt_count(r.get('non_inferable_attr_matched', 0))} matched gold.",
            ))
        if "hidden_table_1q1" in picks:
            r = picks["hidden_table_1q1"]
            lines.extend(_real_example_block(
                r,
                "Example 4 — 1Q1 hidden table",
                f"Hidden table not recovered ({r.get('hidden_tables_recovered', 0)}/"
                f"{r.get('hidden_tables_gold', 0)}); extra predicted cols count as non-inferable hallucinations.",
            ))

    lines.append(
        "  Note: inferable/non-inferable tracks column NAMES only. Types (1Q3), PKs (1Q4), "
        "FKs (1Q5), and table names (1Q6) are scored under Domain / Entity / Referential / Tables."
    )
    lines.append("")
    return lines


def write_report_full(summary: dict, path: Path) -> None:
    overall = summary["aggregates"]["overall"]
    qp = summary["qualitative_patterns"]
    lines: list[str] = [
        _DIVIDER,
        "CASES TEXT2SCHEMA — FULL ANALYSIS REPORT",
        _DIVIDER,
        "",
        f"  Text2Schema model : {summary['text2schema_llm']}",
        f"  Source LLMs       : {', '.join(summary['source_llms'])}",
        f"  Evaluations       : {_fmt_count(summary['total_records'])}",
        f"  Masking cases     : {', '.join(CASE_ORDER)}",
        f"  Generated         : {summary.get('generated_at', 'n/a')}",
        "",
        "CONTENTS",
        "  1. Results by source LLM",
        "  2. Masking inferability analysis",
        "  3. Qualitative patterns",
        "  4. Inferability logic, worked examples, and real schema patterns",
    ]

    # --- Section 1: By source LLM ---
    lines.extend(_plain_section_header("1. Results by Source LLM"))
    lines.append("OVERALL (all masking cases)")
    lines.append("")
    lines.extend(_ascii_metrics_block(overall, "All cases combined"))
    lines.append(
        f"  Headline: Attribute F1 {overall.get('attributes', {}).get('f1', 0):.3f} "
        f"(inferable recall {_fmt_pct(overall.get('inferable_attributes', {}).get('recall', 0))}, "
        f"non-inferable recall {_fmt_pct(overall.get('non_inferable_attributes', {}).get('recall', 0))})"
    )
    lines.append("")

    for llm in sorted(summary["aggregates"]["by_source_llm"]):
        a = summary["aggregates"]["by_source_llm"][llm]
        lines.extend(_ascii_metrics_block(a, f"Source LLM: {llm}"))
        q = qp.get("by_llm", {}).get(llm, {})
        if q.get("summary"):
            lines.append(f"  Summary: {q['summary']}")
            lines.append("")

    lines.extend(_ascii_counts_block(summary, "Hallucination flags by source LLM", "hallucination_counts_by_llm"))
    lines.extend(_ascii_counts_block(summary, "Failure modes by source LLM", "failure_mode_counts_by_llm"))

    llms = sorted(summary["aggregates"]["by_source_llm"])
    case_rows = []
    for case_id in CASE_ORDER:
        vals = []
        for llm in llms:
            key = f"{case_id}_{llm}"
            v = summary["aggregates"]["by_case_llm"].get(key, {}).get("attributes", {}).get("f1", 0)
            vals.append(_fmt_pct(v))
        case_rows.append([case_id, CASE_META[case_id]["label"]] + vals)
    lines.append("Attribute F1 by masking case and source LLM")
    lines.append("")
    lines.extend(_ascii_table(["Case", "Masking"] + llms, case_rows, ["l", "l"] + ["r"] * len(llms)))
    lines.append("")
    if qp.get("llm_comparison"):
        lines.append(f"  LLM comparison: {qp['llm_comparison']}")
        lines.append("")

    # --- Section 2: Inferability ---
    lines.extend(_plain_section_header("2. Masking Inferability Analysis"))
    lines.append("QUICK REFERENCE: inferable vs non-inferable recall")
    lines.append("")
    overview_rows = []
    for case_id in CASE_ORDER:
        a = summary["aggregates"]["by_case"].get(case_id, {})
        meta = CASE_META[case_id]
        inf = a.get("inferable_attributes", {})
        ninf = a.get("non_inferable_attributes", {})
        overview_rows.append([
            case_id,
            meta["label"],
            meta["inferability"],
            _fmt_pct(inf.get("recall", 0)),
            _fmt_pct(ninf.get("recall", 0)),
            f"{a.get('attributes', {}).get('f1', 0):.3f}",
        ])
    lines.extend(_ascii_table(
        ["Case", "Masking", "Class", "Infer R", "Non-inf R", "Attr F1"],
        overview_rows,
        ["l", "l", "l", "r", "r", "r"],
    ))
    lines.append("")

    for case_id in CASE_ORDER:
        meta = CASE_META[case_id]
        lines.append(_SECTION)
        lines.append(f"{case_id}: {meta['label']}")
        lines.append(_SECTION)
        lines.append(f"  Mask target     : {meta['mask_target']}")
        lines.append(f"  Class           : {meta['inferability']}")
        lines.append(f"  Inferable       : {', '.join(meta['inferable_elements'])}")
        lines.append(f"  Non-inferable   : {', '.join(meta['non_inferable_elements'])}")
        lines.append(f"  When LLM works  : {meta['llm_can_succeed_when']}")
        lines.append("")
        a = summary["aggregates"]["by_case"].get(case_id)
        if a:
            lines.extend(_ascii_metrics_block(a, f"Metrics — {case_id}"))
            inf = a.get("inferable_attributes", {})
            ninf = a.get("non_inferable_attributes", {})
            lines.append(
                f"  Key split: inferable recall {_fmt_pct(inf.get('recall', 0))} "
                f"vs non-inferable {_fmt_pct(ninf.get('recall', 0))}"
            )
            lines.append("")

    lines.append("INFERABILITY GROUPS (aggregated)")
    lines.append("")
    group_rows = []
    for insight in qp.get("inferability_insights", []):
        group_rows.append([
            insight["group"],
            ", ".join(insight["cases"]),
            f"{insight['inferable_attr_recall']:.1%}",
            f"{insight['non_inferable_attr_recall']:.1%}",
            insight["interpretation"],
        ])
    lines.extend(_ascii_table(
        ["Group", "Cases", "Infer R", "Non-inf R", "Notes"],
        group_rows,
        ["l", "l", "r", "r", "l"],
    ))
    lines.append("")

    # --- Section 3: Qualitative ---
    lines.extend(_plain_section_header("3. Qualitative Patterns"))
    lines.append("PRECISION ISSUES (hallucination / over-prediction)")
    lines.append("")
    for p in qp.get("precision_issues", []):
        lines.append(f"  • {p}")
    lines.append("")
    lines.append("RECALL ISSUES (omission / under-prediction)")
    lines.append("")
    for p in qp.get("recall_issues", []):
        lines.append(f"  • {p}")
    lines.append("")

    by_case = qp.get("by_case", {})
    qual_rows = []
    for case_id in CASE_ORDER:
        info = by_case.get(case_id, {})
        qual_rows.append([
            case_id,
            info.get("label", CASE_META[case_id]["label"]),
            info.get("inferability", ""),
            f"{info.get('avg_f1', 0):.3f}",
            info.get("precision_vs_recall", ""),
        ])
    lines.append("BY MASKING CASE")
    lines.append("")
    lines.extend(_ascii_table(
        ["Case", "Masking", "Class", "Avg F1", "Pattern"],
        qual_rows,
        ["l", "l", "l", "r", "l"],
    ))
    lines.append("")

    lines.extend(_ascii_counts_block(summary, "Hallucination flag counts by source LLM", "hallucination_counts_by_llm", 12))

    leak_counts = summary.get("nl_leak_counts", {})
    if leak_counts:
        lines.append("NL LEAKAGE (schema→text stage)")
        lines.append("")
        leak_rows = [
            [leak_type.replace("_", " "), _fmt_count(count)]
            for leak_type, count in sorted(leak_counts.items(), key=lambda x: -x[1])
        ]
        lines.extend(_ascii_table(["Leak type", "Records"], leak_rows, ["l", "r"]))
        lines.append("")
        lines.append(
            "  When NL mentions hidden tables/columns, Text2Schema may appear to recover "
            "non-inferable elements — partly propagation of schema→text hallucination."
        )
        lines.append("")

    lines.extend(_plain_section_header("4. Inferability Logic and Examples"))
    lines.extend(_inferability_examples_section(summary))

    lines.append(_DIVIDER)
    path.write_text("\n".join(lines), encoding="utf-8")


def write_all_reports(summary: dict, out_dir: Path) -> None:
    write_report_by_llm(summary, out_dir / "report_by_llm.md")
    write_report_inferability(summary, out_dir / "report_inferability.md")
    write_report_qualitative(summary, out_dir / "report_qualitative_patterns.md")
    write_report_full(summary, out_dir / "report_full.txt")


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze CasesTranslations Text2Schema results")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT, help="Output directory")
    parser.add_argument(
        "--from-json",
        type=Path,
        default=None,
        help="Regenerate reports from an existing analysis_summary.json (skip re-analysis)",
    )
    args = parser.parse_args()
    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.from_json:
        with open(args.from_json, encoding="utf-8") as f:
            summary = json.load(f)
        print(f"Loaded summary from {args.from_json}")
    else:
        print("Analyzing CasesTranslations vs gold schemas...")
        print(f"  Schema dir:         {SCHEMA_DIR}")
        print(f"  Cases (masked NL):  {CASES_DIR}")
        print(f"  CasesTranslations:  {CASES_TRANSLATIONS}")
        print(f"  Output:             {out_dir}")

        records, summary = run_analysis()
        print(f"Evaluated {len(records)} (case, source_llm, schema) records.")

        json_path = out_dir / "analysis_summary.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2, default=str)
        print(f"JSON: {json_path}")

    write_all_reports(summary, out_dir)

    print("Reports written:")
    for name in ("report_by_llm.md", "report_inferability.md", "report_qualitative_patterns.md", "report_full.txt"):
        print(f"  {out_dir / name}")
    print("Done.")


if __name__ == "__main__":
    main()
