#!/usr/bin/env python3
"""
Evaluate Cases3_Text2Schema predictions against gold schemas in Text2ER/schema.

Writes results.json and report.txt to /data/Results/Cases3Text2SchemaEval/ by default,
or to /data/Results/Cases3Text2SchemaEval_<timestamp>/ when --timestamped is set.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from analyze_cases_translations import (
    SchemaMetrics,
    agg_metrics,
    evaluate_one,
    load_json,
)

SCHEMA_DIR = Path("/data/Text2ER/schema")
PRED_BASE = Path("/data/LLMTranslations/Cases3_Text2Schema")
DEFAULT_OUT = Path("/data/Results/Cases3Text2SchemaEval")

CASE_LABELS = {
    "TableCase1": "0% table names hidden",
    "TableCase2": "25% table names hidden",
    "TableCase3": "50% table names hidden",
    "TableCase4": "75% table names hidden",
    "AttrCase1": "0% attributes hidden",
    "AttrCase2": "25% attributes hidden",
    "AttrCase3": "50% attributes hidden",
    "AttrCase4": "75% attributes hidden",
}


def discover_case_folders(base: Path) -> list[str]:
    names = []
    if not base.is_dir():
        return names
    for d in sorted(base.iterdir()):
        if d.is_dir() and (d.name.startswith("TableCase") or d.name.startswith("AttrCase")):
            if list(d.glob("*.json")):
                names.append(d.name)
    return names


def parse_folder(folder: str) -> tuple[str, str] | None:
    if "_" not in folder:
        return None
    case_id, llm = folder.rsplit("_", 1)
    if not (case_id.startswith("TableCase") or case_id.startswith("AttrCase")):
        return None
    return case_id, llm.lower()


def run_analysis() -> tuple[dict, list[tuple[str, str, str, SchemaMetrics]]]:
    index = load_json(SCHEMA_DIR / "index.json")
    schema_info = {ds["safe_name"]: ds for ds in index.get("datasets", [])}
    results: list[tuple[str, str, str, SchemaMetrics]] = []

    for folder in discover_case_folders(PRED_BASE):
        parsed = parse_folder(folder)
        if not parsed:
            continue
        case_id, llm = parsed
        case_dir = PRED_BASE / folder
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
            m = evaluate_one(
                original_meta,
                original_ddl,
                predicted_meta,
                predicted_ddl,
                ds.get("table_count") or 0,
                ds.get("column_count") or 0,
            )
            if m is not None:
                results.append((case_id, llm, stem, m))

    by_case: dict[str, list[SchemaMetrics]] = defaultdict(list)
    by_llm: dict[str, list[SchemaMetrics]] = defaultdict(list)
    by_difficulty: dict[str, list[SchemaMetrics]] = defaultdict(list)
    by_case_llm: dict[tuple[str, str], list[SchemaMetrics]] = defaultdict(list)

    for case_id, llm, _stem, m in results:
        by_case[case_id].append(m)
        by_llm[llm].append(m)
        by_difficulty[m.difficulty].append(m)
        by_case_llm[(case_id, llm)].append(m)

    agg = {
        "overall": agg_metrics([m for _, _, _, m in results]),
        "by_case": {c: agg_metrics(by_case[c]) for c in sorted(by_case)},
        "by_llm": {llm: agg_metrics(by_llm[llm]) for llm in sorted(by_llm)},
        "by_difficulty": {d: agg_metrics(by_difficulty[d]) for d in ("easy", "medium", "hard")},
        "by_case_llm": {
            f"{c}_{llm}": agg_metrics(by_case_llm[(c, llm)])
            for (c, llm) in sorted(by_case_llm)
        },
    }
    return agg, results


def _metric_line(label: str, row: dict) -> str:
    return (
        f"{label:<26} | gold={row['gold']:>6} | recreated={row['recreated']:>6} "
        f"| matched={row['matched']:>6} | P={row['precision']:.3f} | "
        f"R={row['recall']:.3f} | F1={row['f1']:.3f}"
    )


def write_report(agg: dict, out_dir: Path, generated: str) -> None:
    lines = [
        "=" * 90,
        "Cases3_Text2Schema vs Gold - Evaluation Report",
        "=" * 90,
        f"Generated: {generated}",
        f"Input predictions: {PRED_BASE}",
        f"Gold schemas: {SCHEMA_DIR}",
        "",
        "Setup:",
        "- Predicted schemas from Cases3 NL->schema reconstruction.",
        "- Cases: TableCase1-4 and AttrCase1-4.",
        "- Metrics over five schema elements: tables, attributes, domain, entity, referential.",
        "",
        f"Total schema comparisons: {agg['overall']['n']}",
        "",
        "--- OVERALL ---",
    ]
    for key, num, name in [
        ("tables", "1", "Tables"),
        ("attributes", "2", "Attributes"),
        ("domain", "3", "Domain (types/null)"),
        ("entity", "4", "Entity (PK/UNIQUE)"),
        ("referential", "5", "Referential (FKs)"),
    ]:
        lines.append(_metric_line(f"{num}. {name}", agg["overall"][key]))

    lines.extend(["", "--- BY CASE ---", ""])
    for case_id in sorted(agg["by_case"]):
        a = agg["by_case"][case_id]
        label = CASE_LABELS.get(case_id, case_id)
        lines.append(f"{case_id} ({label}) - n={a['n']}")
        for key, name in [
            ("tables", "Tables"),
            ("attributes", "Attributes"),
            ("domain", "Domain"),
            ("entity", "Entity"),
            ("referential", "Referential"),
        ]:
            lines.append(_metric_line(name, a[key]))
        lines.append("")

    lines.extend(["--- BY LLM ---"])
    for llm in sorted(agg["by_llm"]):
        a = agg["by_llm"][llm]
        lines.append(
            f"{llm}: n={a['n']}, Table F1={a['tables']['f1']:.3f}, "
            f"Attr F1={a['attributes']['f1']:.3f}, Domain F1={a['domain']['f1']:.3f}, "
            f"Entity F1={a['entity']['f1']:.3f}, FK F1={a['referential']['f1']:.3f}"
        )

    lines.extend(["", "--- BY DIFFICULTY ---"])
    for diff in ("easy", "medium", "hard"):
        a = agg["by_difficulty"].get(diff, {})
        if a.get("n"):
            lines.append(
                f"{diff}: n={a['n']}, Table F1={a['tables']['f1']:.3f}, "
                f"Attr F1={a['attributes']['f1']:.3f}, FK F1={a['referential']['f1']:.3f}"
            )

    lines.extend(["", "--- BY CASE x LLM ---"])
    for key in sorted(agg["by_case_llm"]):
        a = agg["by_case_llm"][key]
        lines.append(
            f"{key}: n={a['n']}, Table F1={a['tables']['f1']:.3f}, "
            f"Attr F1={a['attributes']['f1']:.3f}, FK F1={a['referential']['f1']:.3f}"
        )

    lines.extend(["", "--- KEY FINDINGS ---"])
    if agg["by_case"]:
        best_table = max(agg["by_case"], key=lambda c: agg["by_case"][c]["tables"]["f1"])
        best_attr = max(agg["by_case"], key=lambda c: agg["by_case"][c]["attributes"]["f1"])
        best_fk = max(agg["by_case"], key=lambda c: agg["by_case"][c]["referential"]["f1"])
        lines.append(f"- Best case for table recovery: {best_table} (F1={agg['by_case'][best_table]['tables']['f1']:.3f})")
        lines.append(f"- Best case for attribute recovery: {best_attr} (F1={agg['by_case'][best_attr]['attributes']['f1']:.3f})")
        lines.append(f"- Best case for FK recovery: {best_fk} (F1={agg['by_case'][best_fk]['referential']['f1']:.3f})")
    lines.extend(["", "=" * 90])

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Cases3_Text2Schema vs gold.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT,
        help=f"Output directory (default: {DEFAULT_OUT})",
    )
    parser.add_argument(
        "--timestamped",
        action="store_true",
        help="Write to Cases3Text2SchemaEval_<timestamp>/ instead of --out-dir.",
    )
    args = parser.parse_args()

    if not PRED_BASE.is_dir():
        print("Error: predictions not found:", PRED_BASE, file=sys.stderr)
        sys.exit(1)

    out_dir = args.out_dir
    if args.timestamped:
        out_dir = Path(f"/data/Results/Cases3Text2SchemaEval_{datetime.now().strftime('%Y%m%d_%H%M%S')}")

    agg, results = run_analysis()
    generated = datetime.now().isoformat(timespec="seconds")

    out_dir.mkdir(parents=True, exist_ok=True)
    summary = []
    for case_id, llm, stem, m in results:
        summary.append(
            {
                "case": case_id,
                "llm": llm,
                "schema": stem,
                "difficulty": m.difficulty,
                "table_f1": round(
                    2
                    * m.table_precision
                    * m.table_recall
                    / (m.table_precision + m.table_recall)
                    if (m.table_precision + m.table_recall)
                    else 0.0,
                    4,
                ),
                "attr_f1": round(
                    2
                    * m.attr_precision
                    * m.attr_recall
                    / (m.attr_precision + m.attr_recall)
                    if (m.attr_precision + m.attr_recall)
                    else 0.0,
                    4,
                ),
                "ref_fk_f1": round(
                    2
                    * m.ref_fk_precision
                    * m.ref_fk_recall
                    / (m.ref_fk_precision + m.ref_fk_recall)
                    if (m.ref_fk_precision + m.ref_fk_recall)
                    else 0.0,
                    4,
                ),
            }
        )

    payload = {
        "generated": generated,
        "pred_base": str(PRED_BASE),
        "schema_dir": str(SCHEMA_DIR),
        "aggregates": agg,
        "per_schema_summary": summary,
        "case_labels": CASE_LABELS,
    }
    json_path = out_dir / "results.json"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    write_report(agg, out_dir, generated)

    print(f"Evaluated {len(results)} combinations")
    print(f"JSON: {json_path}")
    print(f"Report: {out_dir / 'report.txt'}")


if __name__ == "__main__":
    main()
