#!/usr/bin/env python3
"""Locate frozen GPT-5.4-mini descriptions (765) and Exp4 constructor preds (3,825).

Reads paths from ``E3_AUDIT/provenance/E3_SOURCE_INVENTORY.md`` conventions and
optional ``SCHEMA_BRIDGE_DATA``. Does not download or fabricate predictions.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

DESC_PATHS = {
    "enterprise": "LLMTranslations/Exp2/Schema2Text2_gpt54mini",
    "rschema": "RSchema_ExpResults4/Experiment2/schema2text_gpt54mini",
    "schemabench": "Text2ER/SchemaBench/Experiment/schema2text_gpt54mini",
}
# Local dry-run outputs (E1 CLI) are also accepted.
LOCAL_DESC = {
    "enterprise": ROOT / "experiments/E1/outputs/enterprise_detailed_gpt54mini",
    "rschema": ROOT / "experiments/E1/outputs/rschema_detailed_gpt54mini",
    "schemabench": ROOT / "experiments/E1/outputs/schemabench_detailed_gpt54mini",
}
PRED_PATTERNS = {
    "enterprise": "LLMTranslations/Exp4/Text2Schema2_{llm}",
    "rschema": "RSchema_ExpResults4/Exp4/text2schema_{llm}",
    "schemabench": "Text2ER/SchemaBench/Exp4/text2schema_{llm}",
}
LLMS = ("codellama13b", "llama31", "deepseek", "sonnet46", "gpt54mini")
# Historical name variants on disk
LLM_ALT = {
    "codellama13b": ("codellama13b", "codellama"),
    "llama31": ("llama31", "llama"),
    "deepseek": ("deepseek",),
    "sonnet46": ("sonnet46", "claude_sonnet_4_6"),
    "gpt54mini": ("gpt54mini", "gpt_5_4_mini"),
}


def _count_files(path: Path) -> int:
    if not path.is_dir():
        return 0
    return sum(1 for p in path.iterdir() if p.suffix in {".json", ".txt"} and p.is_file())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-root", default=None)
    ap.add_argument("--strict", action="store_true", help="exit 2 if PRIMARY trees missing")
    args = ap.parse_args()
    data_root = Path(args.data_root or os.environ.get("SCHEMA_BRIDGE_DATA", "/data"))

    print(f"SCHEMA_BRIDGE_DATA={data_root}")
    print("=== Frozen GPT-5.4-mini Detailed descriptions ===")
    desc_ok = True
    for ds, rel in DESC_PATHS.items():
        host = data_root / rel
        local = LOCAL_DESC[ds]
        n_host = _count_files(host)
        n_local = _count_files(local)
        status = "FOUND" if (n_host or n_local) else "MISS "
        print(f"  {status}  {ds}: host={host} (n≈{n_host}) local={local} (n≈{n_local})")
        if not (n_host or n_local):
            desc_ok = False

    print("=== Exp4 constructor reconstructions (5 × population) ===")
    pred_ok = True
    for ds, pattern in PRED_PATTERNS.items():
        for llm in LLMS:
            found = None
            n = 0
            for alt in LLM_ALT[llm]:
                path = data_root / pattern.format(llm=alt)
                c = _count_files(path)
                if c:
                    found, n = path, c
                    break
            status = "FOUND" if found else "MISS "
            print(f"  {status}  {ds}/{llm}: {found or (data_root / pattern.format(llm=llm))} (n≈{n})")
            if not found:
                pred_ok = False

    print()
    print("Code present on this branch: prepare_inputs.py, validate_inputs.py,")
    print("run.py (dry-run constructor CLI), generate_table_ix.py, evaluate_e3_primary.py (Hall4).")
    print("PRIMARY offline eval: PYTHONHASHSEED=0 python3 experiments/E3/evaluate.py")
    if not desc_ok or not pred_ok:
        print("Status: BLOCKED for PRIMARY recompute until frozen NL + Exp4 trees are mounted.")
        print("Checksums: results/metrics/reproduced/E3_AUDIT/provenance/artifact_checksums_summary.json")
        if args.strict:
            return 2
        return 0
    print("Status: description + constructor trees located.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
