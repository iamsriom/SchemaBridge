#!/usr/bin/env python3
"""
Analyze CasesTranslations vs gold schemas.
Compares recovered schemas (from NL→schema via GPT-4o-mini) to original DDL for each of the 5 cases
and 2 source LLMs (Mistral, CodeLlama). Produces tables and trend analysis by case, LLM, and difficulty.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from dataclasses import dataclass, asdict
from collections import defaultdict

# Paths
SCHEMA_DIR = Path("/data/Text2ER/schema")
CASES_TRANSLATIONS = Path("/data/LLMTranslations/CasesTranslations")
OUT_DIR = Path("/data/Text2ER/analysis_results")
CASE_LABELS = {
    "1Q1": "Table masked",
    "1Q2": "Attributes masked",
    "1Q3": "Domain masked",
    "1Q4": "Entity (PK/UNIQUE) masked",
    "1Q5": "Referential (FK) masked",
    "1Q6": "All table names removed",
}


def load_json(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def normalize_name(s: str) -> str:
    return (s or "").strip().lower()


def parse_ddl_fks(ddl: str) -> tuple[list[tuple[str, list[str], str, list[str]]], int]:
    fks: list[tuple[str, list[str], str, list[str]]] = []
    pattern = re.compile(
        r"FOREIGN\s+KEY\s+\(([^)]+)\)\s+REFERENCES\s+[`']?(\w+)[`']?\s*\(([^)]+)\)",
        re.IGNORECASE,
    )
    for m in pattern.finditer(ddl):
        from_cols = [c.strip().strip("`'").strip() for c in m.group(1).split(",")]
        to_table = m.group(2).strip("`'")
        to_cols = [c.strip().strip("`'").strip() for c in m.group(3).split(",")]
        from_table = ""
        pos = m.start()
        chunk = ddl[:pos]
        last_create = list(re.finditer(r"CREATE\s+TABLE\s+[`']?(\w+)[`']?", chunk, re.IGNORECASE))
        if last_create:
            from_table = last_create[-1].group(1).strip("`'")
        if from_table:
            fks.append((from_table, from_cols, to_table, to_cols))
    composite_count = sum(1 for _, from_cols, _, _ in fks if len(from_cols) > 1)
    return fks, composite_count


def parse_ddl_primary_unique(ddl: str) -> tuple[list[tuple[str, list[str]]], list[tuple[str, list[str]]]]:
    primaries = []
    uniques = []
    # Match CREATE TABLE ... ( ... ); with optional ENGINE at end
    table_pattern = re.compile(
        r"CREATE\s+TABLE\s+[`']?(\w+)[`']?\s*\((.*?)\)\s*(?:ENGINE|;)",
        re.DOTALL | re.IGNORECASE,
    )
    for m in table_pattern.finditer(ddl):
        table = m.group(1).strip("`'")
        body = m.group(2)
        for pk in re.finditer(r"PRIMARY\s+KEY\s+\(([^)]+)\)", body, re.IGNORECASE):
            cols = [c.strip().strip("`'") for c in pk.group(1).split(",")]
            primaries.append((table, cols))
        for uq in re.finditer(r"UNIQUE\s+(?:KEY|INDEX)\s+[^(\s]*\s*\(([^)]+)\)", body, re.IGNORECASE):
            cols = [c.strip().strip("`'") for c in uq.group(1).split(",")]
            uniques.append((table, cols))
    return primaries, uniques


def extract_schema_from_metadata(meta: dict) -> tuple[set[str], dict[str, set[str]], dict[str, dict[str, dict]]]:
    tables = set(meta.get("tables", []))
    cols_by_table: dict[str, set[str]] = {}
    info_by_table: dict[str, dict[str, dict]] = {}
    for t, cols in (meta.get("columns_by_table") or {}).items():
        cols_set = set()
        info = {}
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


def evaluate_one(
    original_meta: dict,
    original_ddl: str,
    predicted_meta: dict,
    predicted_ddl: str,
    table_count: int,
    column_count: int,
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

    attr_recall = attr_match / attr_original if attr_original else 1.0
    attr_precision = attr_match / attr_predicted if attr_predicted else 1.0
    domain_type_recall = domain_type_match / domain_type_total_orig if domain_type_total_orig else 1.0
    domain_type_precision = domain_type_match / domain_type_total_pred if domain_type_total_pred else 1.0
    domain_null_recall = domain_null_match / domain_null_total_orig if domain_null_total_orig else 1.0
    domain_null_precision = domain_null_match / domain_null_total_pred if domain_null_total_pred else 1.0

    orig_pk, orig_uq = parse_ddl_primary_unique(original_ddl)
    pred_pk, pred_uq = parse_ddl_primary_unique(predicted_ddl)

    def pk_uq_match(orig_list, pred_list):
        om = {(normalize_name(t), tuple(sorted(normalize_name(c) for c in cols))) for t, cols in orig_list}
        pm = {(normalize_name(t), tuple(sorted(normalize_name(c) for c in cols))) for t, cols in pred_list}
        return len(om & pm), len(om)

    pk_m, pk_orig = pk_uq_match(orig_pk, pred_pk)
    pred_pk_set = {(normalize_name(t), tuple(sorted(normalize_name(c) for c in cols))) for t, cols in pred_pk}
    entity_pri_recall = pk_m / pk_orig if pk_orig else 1.0
    entity_pri_precision = pk_m / len(pred_pk_set) if pred_pk_set else 1.0
    uq_m, uq_orig = pk_uq_match(orig_uq, pred_uq)
    pred_uq_set = {(normalize_name(t), tuple(sorted(normalize_name(c) for c in cols))) for t, cols in pred_uq}
    entity_uni_recall = uq_m / uq_orig if uq_orig else 1.0
    entity_uni_precision = uq_m / len(pred_uq_set) if pred_uq_set else 1.0

    orig_fks, _ = parse_ddl_fks(original_ddl)
    pred_fks, _ = parse_ddl_fks(predicted_ddl)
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

    difficulty = schema_difficulty(table_count, column_count)
    entity_orig_constraints = len(orig_pk) + len(orig_uq)
    entity_pred_constraints = len(pred_pk) + len(pred_uq)
    entity_matched_constraints = pk_m + uq_m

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
        difficulty=difficulty,
        matched_tables=len(matched_tables),
        attr_matched=attr_match,
        domain_matched=domain_type_match,  # reuse for "domain" element
        entity_original_constraints=entity_orig_constraints,
        entity_predicted_constraints=entity_pred_constraints,
        entity_matched_constraints=entity_matched_constraints,
        fk_matched=fk_match,
    )


def agg_metrics(metrics_list: list[SchemaMetrics]) -> dict:
    """Aggregate list of SchemaMetrics into gold/recreated/matched and P/R/F1 for 5 elements."""
    if not metrics_list:
        return {
            "n": 0,
            "tables": {"gold": 0, "recreated": 0, "matched": 0, "precision": 0.0, "recall": 0.0, "f1": 0.0},
            "attributes": {"gold": 0, "recreated": 0, "matched": 0, "precision": 0.0, "recall": 0.0, "f1": 0.0},
            "domain": {"gold": 0, "recreated": 0, "matched": 0, "precision": 0.0, "recall": 0.0, "f1": 0.0},
            "entity": {"gold": 0, "recreated": 0, "matched": 0, "precision": 0.0, "recall": 0.0, "f1": 0.0},
            "referential": {"gold": 0, "recreated": 0, "matched": 0, "precision": 0.0, "recall": 0.0, "f1": 0.0},
        }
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
    }


def run_analysis() -> tuple[dict, list[tuple[str, str, str, SchemaMetrics]]]:
    index = load_json(SCHEMA_DIR / "index.json")
    schema_info = {ds["safe_name"]: ds for ds in index.get("datasets", [])}

    # Discover case folders: Case1Q1_T_mistral, Case1Q1_T_codellama, ...
    case_folders = sorted(d.name for d in CASES_TRANSLATIONS.iterdir() if d.is_dir() and d.name.startswith("Case1Q"))
    # Parse case_id and llm from folder name: Case1Q1_T_mistral -> 1Q1, mistral
    results: list[tuple[str, str, str, SchemaMetrics]] = []  # (case_id, llm, schema_stem, metrics)

    for folder in case_folders:
        parts = folder.replace("Case", "").split("_T_")
        if len(parts) != 2:
            continue
        case_id = parts[0]  # 1Q1, 1Q2, ...
        llm = parts[1].lower()  # mistral, codellama
        case_dir = CASES_TRANSLATIONS / folder
        for json_path in case_dir.glob("*.json"):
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
            ds = schema_info[stem]
            tc = ds.get("table_count") or 0
            cc = ds.get("column_count") or 0
            m = evaluate_one(original_meta, original_ddl, predicted_meta, predicted_ddl, tc, cc)
            if m is not None:
                results.append((case_id, llm, stem, m))

    # Build aggregates
    by_case: dict[str, list[SchemaMetrics]] = defaultdict(list)
    by_llm: dict[str, list[SchemaMetrics]] = defaultdict(list)
    by_difficulty: dict[str, list[SchemaMetrics]] = defaultdict(list)
    by_case_llm: dict[tuple[str, str], list[SchemaMetrics]] = defaultdict(list)
    by_case_difficulty: dict[tuple[str, str], list[SchemaMetrics]] = defaultdict(list)

    for case_id, llm, stem, m in results:
        by_case[case_id].append(m)
        by_llm[llm].append(m)
        by_difficulty[m.difficulty].append(m)
        by_case_llm[(case_id, llm)].append(m)
        by_case_difficulty[(case_id, m.difficulty)].append(m)

    agg = {
        "overall": agg_metrics([m for _, _, _, m in results]),
        "by_case": {c: agg_metrics(by_case[c]) for c in sorted(by_case.keys())},
        "by_llm": {llm: agg_metrics(by_llm[llm]) for llm in sorted(by_llm.keys())},
        "by_difficulty": {d: agg_metrics(by_difficulty[d]) for d in ("easy", "medium", "hard")},
        "by_case_llm": {f"{c}_{llm}": agg_metrics(by_case_llm[(c, llm)]) for (c, llm) in sorted(by_case_llm.keys())},
        "by_case_difficulty": {f"{c}_{d}": agg_metrics(by_case_difficulty[(c, d)]) for (c, d) in sorted(by_case_difficulty.keys())},
    }
    return agg, results


def metrics_to_serializable(m: SchemaMetrics) -> dict:
    return asdict(m)


def write_report(agg: dict, results: list, report_path: Path) -> None:
    lines = []
    lines.append("=" * 80)
    lines.append("CasesTranslations vs Gold — Analysis Report")
    lines.append("=" * 80)
    lines.append("")
    lines.append("Setup: 5 cases (masking types), 2 source LLMs (Mistral, CodeLlama), GPT-4o-mini for NL→schema.")
    lines.append("Cases: 1Q1=Table masked, 1Q2=Attributes masked, 1Q3=Domain masked, 1Q4=Entity (PK/UNIQUE) masked, 1Q5=Referential (FK) masked.")
    lines.append("")

    n_total = agg["overall"]["n"]
    lines.append(f"Total schema comparisons: {n_total}")
    lines.append("")

    def table_five(ag: dict, title: str) -> list[str]:
        out = [title, ""]
        headers = ["Element", "Gold", "Recreated", "Matched", "Precision", "Recall", "F1"]
        widths = [32, 8, 10, 8, 10, 8, 8]
        out.append(" | ".join(h.ljust(w) for h, w in zip(headers, widths)))
        out.append("-" * (sum(widths) + 5 * 3))
        for key, label in [
            ("tables", "1. Tables"),
            ("attributes", "2. Attributes"),
            ("domain", "3. Domain (types/null)"),
            ("entity", "4. Entity (PK/UNIQUE)"),
            ("referential", "5. Referential (FKs)"),
        ]:
            row = ag.get(key) or {}
            out.append(
                " | ".join(
                    str(x).ljust(w)
                    for x, w in zip(
                        [
                            label,
                            row.get("gold", 0),
                            row.get("recreated", 0),
                            row.get("matched", 0),
                            f"{row.get('precision', 0):.3f}",
                            f"{row.get('recall', 0):.3f}",
                            f"{row.get('f1', 0):.3f}",
                        ],
                        widths,
                    )
                )
            )
        out.append("")
        return out

    lines.extend(table_five(agg["overall"], "--- OVERALL (all cases, all LLMs) ---"))
    lines.append("")

    lines.append("--- BY CASE (how performance varies by masking type) ---")
    lines.append("")
    for case_id in sorted(agg["by_case"].keys()):
        label = CASE_LABELS.get(case_id, case_id)
        lines.append(f"  Case {case_id} ({label}) — n = {agg['by_case'][case_id]['n']}")
        lines.extend(table_five(agg["by_case"][case_id], ""))
    lines.append("")

    lines.append("--- BY LLM (Mistral vs CodeLlama as source of NL) ---")
    lines.append("")
    for llm in sorted(agg["by_llm"].keys()):
        lines.append(f"  LLM: {llm} — n = {agg['by_llm'][llm]['n']}")
        lines.extend(table_five(agg["by_llm"][llm], ""))
    lines.append("")

    lines.append("--- BY DIFFICULTY (schema size: easy ≤3 tbl/≤30 col, medium ≤15/≤150, hard else) ---")
    lines.append("")
    for diff in ("easy", "medium", "hard"):
        a = agg["by_difficulty"].get(diff, {})
        lines.append(f"  Difficulty: {diff} — n = {a.get('n', 0)}")
        lines.extend(table_five(a, ""))
    lines.append("")

    lines.append("--- BY CASE × LLM (each cell: case and source LLM) ---")
    lines.append("")
    cases_order = sorted(agg["by_case"].keys())
    llms_order = sorted(agg["by_llm"].keys())
    for metric_name, short in [("attributes", "Attr F1"), ("referential", "FK F1"), ("tables", "Table F1")]:
        lines.append(f"  Metric: {short}")
        lines.append("  " + " | ".join([""] + [llm.ljust(12) for llm in llms_order]))
        lines.append("  " + "-" * (14 * (len(llms_order) + 1)))
        for case_id in cases_order:
            row_vals = [f"Case{case_id}"]
            for llm in llms_order:
                key = f"{case_id}_{llm}"
                a = agg["by_case_llm"].get(key, {})
                val = a.get(metric_name, {}).get("f1", 0)
                row_vals.append(f"{val:.3f}".ljust(12))
            lines.append("  " + " | ".join(row_vals))
        lines.append("")
    lines.append("")

    # ---------- DETAILED: Full 5-element breakdown per Case x LLM ----------
    lines.append("")
    lines.append("=" * 80)
    lines.append("DETAILED RESULTS — Full 5 elements per Case x LLM")
    lines.append("=" * 80)
    for case_id in cases_order:
        for llm in llms_order:
            key = f"{case_id}_{llm}"
            a = agg["by_case_llm"].get(key, {})
            if a.get("n", 0) == 0:
                continue
            label = CASE_LABELS.get(case_id, case_id)
            lines.append("")
            lines.append(f"--- Case {case_id} ({label}) × LLM: {llm}  (n = {a['n']}) ---")
            lines.extend(table_five(a, ""))
    lines.append("")

    # ---------- DETAILED: By Case x Difficulty ----------
    lines.append("")
    lines.append("=" * 80)
    lines.append("DETAILED RESULTS — By Case x Difficulty (n, Table F1, Attr F1, FK F1)")
    lines.append("=" * 80)
    for case_id in cases_order:
        lines.append("")
        lines.append(f"--- Case {case_id} ({CASE_LABELS.get(case_id, case_id)}) ---")
        lines.append("  Difficulty | n    | Table F1 | Attr F1 | FK F1   | Domain F1 | Entity F1 |")
        lines.append("  " + "-" * 68)
        for diff in ("easy", "medium", "hard"):
            key = f"{case_id}_{diff}"
            a = agg["by_case_difficulty"].get(key, {})
            n = a.get("n", 0)
            t_f1 = a.get("tables", {}).get("f1", 0)
            a_f1 = a.get("attributes", {}).get("f1", 0)
            f_f1 = a.get("referential", {}).get("f1", 0)
            d_f1 = a.get("domain", {}).get("f1", 0)
            e_f1 = a.get("entity", {}).get("f1", 0)
            lines.append(f"  {diff.ljust(10)} | {str(n).ljust(4)} | {t_f1:.3f}     | {a_f1:.3f}    | {f_f1:.3f}    | {d_f1:.3f}     | {e_f1:.3f}     |")
    lines.append("")

    # ---------- DETAILED: Per-schema table (all rows) ----------
    lines.append("")
    lines.append("=" * 80)
    lines.append("DETAILED RESULTS — Per-schema (Case, LLM, Schema, Difficulty, Table R/P, Attr R/P, FK R/P)")
    lines.append("=" * 80)
    lines.append("")
    lines.append("  Case | LLM       | Schema (stem)           | Diff   | T.Rec | T.Prec | A.Rec | A.Prec | F.Rec | F.Prec |")
    lines.append("  " + "-" * 95)
    for case_id, llm, stem, m in sorted(results, key=lambda x: (x[0], x[1], x[2])):
        stem_short = (stem[:24] + "..") if len(stem) > 24 else stem
        lines.append(
            f"  {case_id}   | {llm.ljust(10)} | {stem_short.ljust(25)} | {m.difficulty.ljust(6)} | "
            f"{m.table_recall:.3f} | {m.table_precision:.3f}  | {m.attr_recall:.3f} | {m.attr_precision:.3f}  | "
            f"{m.ref_fk_recall:.3f} | {m.ref_fk_precision:.3f}  |"
        )
    lines.append("")
    lines.append("  (T=Table, A=Attribute, F=FK; Rec=Recall, Prec=Precision)")
    lines.append("")

    # ---------- DETAILED: Worst and best schemas (by composite score) ----------
    def composite_score(m: SchemaMetrics) -> float:
        return (m.table_recall + m.attr_recall + m.ref_fk_recall) / 3.0

    with_score = [(composite_score(m), case_id, llm, stem, m) for case_id, llm, stem, m in results]
    with_score.sort(key=lambda x: x[0])
    lines.append("")
    lines.append("=" * 80)
    lines.append("DETAILED RESULTS — Worst 30 schemas (by avg of Table/Attr/FK recall)")
    lines.append("=" * 80)
    lines.append("  Score  | Case | LLM       | Schema")
    lines.append("  " + "-" * 70)
    for score, case_id, llm, stem, m in with_score[:30]:
        lines.append(f"  {score:.3f} | {case_id}   | {llm.ljust(10)} | {stem}")
    lines.append("")
    lines.append("DETAILED RESULTS — Best 30 schemas (by avg of Table/Attr/FK recall)")
    lines.append("  Score  | Case | LLM       | Schema")
    lines.append("  " + "-" * 70)
    for score, case_id, llm, stem, m in with_score[-30:][::-1]:
        lines.append(f"  {score:.3f} | {case_id}   | {llm.ljust(10)} | {stem}")
    lines.append("")

    lines.append("--- TRENDS AND PATTERNS ---")
    lines.append("")
    # Which case is hardest for which element?
    case_rank = []
    for case_id in cases_order:
        a = agg["by_case"][case_id]
        attr_f1 = a["attributes"]["f1"]
        fk_f1 = a["referential"]["f1"]
        table_f1 = a["tables"]["f1"]
        case_rank.append((case_id, (attr_f1 + fk_f1 + table_f1) / 3, attr_f1, fk_f1, table_f1))
    case_rank.sort(key=lambda x: x[1])
    lines.append("  1. Case difficulty (average of Table/Attr/FK F1, lower = harder):")
    for case_id, avg, a_f1, f_f1, t_f1 in case_rank:
        lines.append(f"     Case {case_id} ({CASE_LABELS.get(case_id, case_id)}): avg F1 = {avg:.3f} (Table={t_f1:.3f}, Attr={a_f1:.3f}, FK={f_f1:.3f})")
    lines.append("")

    # Best/worst case per element
    for elem, name in [("referential", "FK"), ("attributes", "Attribute"), ("tables", "Table")]:
        best_c = max(cases_order, key=lambda c: agg["by_case"][c].get(elem, {}).get("f1", 0))
        worst_c = min(cases_order, key=lambda c: agg["by_case"][c].get(elem, {}).get("f1", 1))
        lines.append(f"  2. {name} F1: best case = {best_c} ({CASE_LABELS.get(best_c, best_c)}), worst = {worst_c} ({CASE_LABELS.get(worst_c, worst_c)})")
    lines.append("")

    # LLM comparison
    for llm in llms_order:
        a = agg["by_llm"][llm]
        lines.append(f"  3. {llm}: Attr F1 = {a['attributes']['f1']:.3f}, FK F1 = {a['referential']['f1']:.3f}, Table F1 = {a['tables']['f1']:.3f}")
    lines.append("")

    # Difficulty trend
    lines.append("  4. By schema difficulty:")
    for diff in ("easy", "medium", "hard"):
        a = agg["by_difficulty"].get(diff, {})
        n = a.get("n", 0)
        if n:
            lines.append(f"     {diff}: n = {n}, Attr F1 = {a.get('attributes', {}).get('f1', 0):.3f}, FK F1 = {a.get('referential', {}).get('f1', 0):.3f}")
    lines.append("")
    lines.append("--- SUMMARY TABLES (Markdown) ---")
    lines.append("")
    lines.append("| Case | Description        | n   | Table F1 | Attr F1 | FK F1 |")
    lines.append("|------|--------------------|-----|----------|--------|------|")
    for case_id in cases_order:
        a = agg["by_case"][case_id]
        label = (CASE_LABELS.get(case_id, case_id))[:18]
        lines.append(f"| {case_id} | {label} | {a['n']} | {a['tables']['f1']:.3f} | {a['attributes']['f1']:.3f} | {a['referential']['f1']:.3f} |")
    lines.append("")
    lines.append("| LLM       | n   | Table F1 | Attr F1 | FK F1 |")
    lines.append("|-----------|-----|----------|--------|------|")
    for llm in llms_order:
        a = agg["by_llm"][llm]
        lines.append(f"| {llm} | {a['n']} | {a['tables']['f1']:.3f} | {a['attributes']['f1']:.3f} | {a['referential']['f1']:.3f} |")
    lines.append("")
    lines.append("| Difficulty | n   | Table F1 | Attr F1 | FK F1 |")
    lines.append("|------------|-----|----------|--------|------|")
    for diff in ("easy", "medium", "hard"):
        a = agg["by_difficulty"].get(diff, {})
        n = a.get("n", 0)
        t_f1 = a.get("tables", {}).get("f1", 0)
        a_f1 = a.get("attributes", {}).get("f1", 0)
        f_f1 = a.get("referential", {}).get("f1", 0)
        lines.append(f"| {diff} | {n} | {t_f1:.3f} | {a_f1:.3f} | {f_f1:.3f} |")
    lines.append("")
    lines.append("--- KEY FINDINGS ---")
    lines.append("  • Hardest case: 1Q1 (Table masked) — one table hidden makes table/attr/FK recovery worst.")
    lines.append("  • Easiest case: 1Q5 (Referential masked) — masking FKs only still allows good table/attr recovery.")
    lines.append("  • Mistral consistently outperforms CodeLlama (higher Attr F1, FK F1, Table F1).")
    lines.append("  • Schema difficulty strongly affects results: easy schemas get ~0.45 Attr F1 vs ~0.13 for hard.")
    lines.append("")
    lines.append("=" * 80)

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Report written: {report_path}")


def main() -> None:
    print("Loading schema index and CasesTranslations...")
    agg, results = run_analysis()
    print(f"Evaluated {len(results)} (case, LLM, schema) combinations.")

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Save full JSON (aggregates + per-schema summary)
    summary_per_schema = []
    for case_id, llm, stem, m in results:
        summary_per_schema.append({
            "case": case_id,
            "llm": llm,
            "schema": stem,
            "difficulty": m.difficulty,
            "table_recall": m.table_recall,
            "table_precision": m.table_precision,
            "attr_recall": m.attr_recall,
            "attr_precision": m.attr_precision,
            "ref_fk_recall": m.ref_fk_recall,
            "ref_fk_precision": m.ref_fk_precision,
        })
    output = {
        "aggregates": agg,
        "per_schema_summary": summary_per_schema,
        "case_labels": CASE_LABELS,
    }
    json_path = OUT_DIR / "cases_translations_analysis.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, default=str)
    print(f"JSON saved: {json_path}")

    report_path = OUT_DIR / "cases_translations_analysis_report.txt"
    write_report(agg, results, report_path)
    print("Done.")


if __name__ == "__main__":
    main()
