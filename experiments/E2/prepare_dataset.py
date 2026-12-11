#!/usr/bin/env python3
"""Validate E2 PRIMARY gold references and optional local prediction layout.

Does not download or generate predictions. Prints expected directory layout and
checks gold files + the RSchema-381 eligibility manifest.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "results/metrics/reproduced/E2_AUDIT/manifests/RSCHEMA_381_ELIGIBLE.csv"
# Prefer packaged datasets/; fall back to SCHEMABRIDGE_DATA_ROOT or /data.
PACKAGED = ROOT / "datasets"


def _resolve_data_root(cli: str | None) -> Path:
    if cli:
        return Path(cli)
    env = os.environ.get("SCHEMABRIDGE_DATA_ROOT") or os.environ.get("SCHEMA_BRIDGE_DATA")
    if env:
        return Path(env)
    if (PACKAGED / "rschema" / "annotation_ddl.jsonl").is_file():
        return PACKAGED
    return Path("/data")


def gold_paths(data_root: Path) -> dict[str, Path]:
    if data_root == PACKAGED or (data_root / "rschema").is_dir():
        return {
            "Enterprise-145": data_root / "enterprise145/schema/index.json"
            if (data_root / "enterprise145/schema/index.json").is_file()
            else ROOT / "datasets/enterprise145/schema/index.json",
            "RSchema_ddl": data_root / "rschema/annotation_ddl.jsonl",
            "RSchema_annotation": data_root / "rschema/annotation.jsonl",
            "SchemaBench": data_root / "schemabench/annotation_ddl.jsonl",
        }
    return {
        "Enterprise-145": data_root / "Text2ER/schema/index.json",
        "RSchema_ddl": data_root / "RSchema/annotation_ddl.jsonl",
        "RSchema_annotation": data_root / "RSchema/annotation.jsonl",
        "SchemaBench": data_root / "SchemaBench/Dataset/annotation_ddl.jsonl",
    }

PRED_LAYOUT = """
Expected original GPT-4o-mini reconstruction layout (not shipped in git):

  Enterprise Basic:    /data/LLMTranslations/Exp1/Text2Schema1_<model>/
  Enterprise Detailed: /data/LLMTranslations/Exp2/Text2Schema2_<model>/
  RSchema Basic:       /data/RSchema_ExpResults4/Exp1/text2schema_gpt4omini_schema2text_<model>/
  RSchema Detailed:    /data/RSchema_ExpResults4/Experiment2/text2schema_gpt4omini_schema2text_<model>/
  SchemaBench Basic:   /data/SchemaBench/Exp1/text2schema_gpt4omini_schema2text_<model>/
  SchemaBench Detailed:/data/Text2ER/SchemaBench/Experiment/text2schema_gpt4omini_schema2text_<model>/
                       (byte-identical copy may exist under /data/SchemaBench/Experiment/)

  <model> ∈ {codellama13b, llama31, deepseek, sonnet46, gpt54mini}

See results/metrics/reproduced/E2_AUDIT/provenance/prediction_manifest.csv and
source_hashes.json for SHA-256 manifests of the PRIMARY prediction trees.
"""


def load_jsonl(path: Path) -> list:
    rows = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--print-layout", action="store_true")
    ap.add_argument("--data-root", default=None, help="dataset root (packaged datasets/ or SCHEMABRIDGE_DATA_ROOT)")
    args = ap.parse_args()
    if args.print_layout:
        print(PRED_LAYOUT)
        return 0

    data_root = _resolve_data_root(args.data_root)
    gold = gold_paths(data_root)
    print(f"data_root={data_root}")
    errors = []
    for name, path in gold.items():
        if not path.exists():
            errors.append(f"missing gold: {name} -> {path}")
            continue
        print(f"OK gold {name}: {path}")

    if not MANIFEST.exists():
        # Fall back to packaged E3 manifest if E2 copy missing
        alt = ROOT / "experiments/E3/manifests/RSCHEMA_381_ELIGIBLE.csv"
        if alt.is_file():
            MANIFEST.parent.mkdir(parents=True, exist_ok=True)
            MANIFEST.write_text(alt.read_text(encoding="utf-8"), encoding="utf-8")
            print(f"seeded RSchema-381 manifest from {alt}")
        else:
            errors.append(f"missing RSchema-381 manifest: {MANIFEST}")
    if MANIFEST.exists():
        with MANIFEST.open() as f:
            n = sum(1 for _ in csv.DictReader(f))
        if n != 381:
            errors.append(f"RSchema-381 manifest has {n} rows, expected 381")
        else:
            print(f"OK RSchema-381 manifest: {n} schema IDs")

    # Counts
    if gold["Enterprise-145"].exists():
        idx = json.loads(gold["Enterprise-145"].read_text())
        n = len(idx.get("datasets") or [])
        print(f"Enterprise-145 datasets: {n}")
        if n != 145:
            errors.append(f"Enterprise index has {n}, expected 145")
    if gold["SchemaBench"].exists():
        n = len(load_jsonl(gold["SchemaBench"]))
        print(f"SchemaBench records: {n}")
        if n != 239:
            errors.append(f"SchemaBench has {n}, expected 239")
    if gold["RSchema_ddl"].exists():
        n = len(load_jsonl(gold["RSchema_ddl"]))
        print(f"RSchema annotation_ddl.jsonl records: {n} (eligible PRIMARY subset = 381)")

    print(PRED_LAYOUT)
    if errors:
        for e in errors:
            print("ERROR:", e, file=sys.stderr)
        return 1
    print("PRIMARY gold validation passed (145 / 381 / 239).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
