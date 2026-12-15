#!/usr/bin/env python3
"""Inventory check for paper-path E4 raw recompute artifacts.

Reports FOUND/MISS for Direct GPT-4o-mini trees, RT trees, Exp5 CSVs, and the
authoritative Text2ER element-level evaluators.

Exit codes:
  0 — all required artifacts present
  2 — BLOCKED (missing required artifacts); default
  Use ``--ok-if-blocked`` only for informational inventory that must not fail CI.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

REQUIRED_FOR_RAW = [
    ("Text2ER analyzer", "Text2ER/analyze_exp3_inferability.py"),
    ("Domain helper", "Text2ER/exp3_domain_facts.py"),
    ("Joint Domain matcher", "Text2ER/evaluate_cases_full.py"),
    ("Exp5 CSVs", "A_Final_Result/Exp5"),
    ("Enterprise Direct", "LLMTranslations/Cases_GPT4omini"),
    ("SchemaBench Direct", "SchemaBench/Experiment3_GPT4omini"),
    ("RSchema Direct", "Text2ER/RSchema_ExpResults4/Experiment3_Gpt4omini"),
    ("Enterprise RT", "LLMTranslations/CasesTranslations"),
    ("SchemaBench RT", "SchemaBench/Experiment3_Translations"),
    ("RSchema RT", "Text2ER/RSchema_ExpResults4/Experiment3_Translations"),
]

OPTIONAL_RELATED = [
    ("Enterprise masked NL (open)", "LLMTranslations/Cases"),
    ("Enterprise Cases2", "LLMTranslations/Cases2"),
    ("RSchema open Case1Q*", "Text2ER/RSchema_ExpResults4/Experiment3"),
    ("Vendored E4 masks", str(ROOT / "experiments/E4/masking.py")),
    ("Vendored Cases analyzers", str(ROOT / "experiments/E4/vendor")),
]


def _exists(data_root: Path, rel: str) -> bool:
    p = Path(rel)
    if p.is_absolute():
        return p.exists()
    return (data_root / rel).exists() or Path(rel).exists()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-root", default=None)
    ap.add_argument(
        "--strict",
        action="store_true",
        help="deprecated alias: blocked already exits 2 by default",
    )
    ap.add_argument(
        "--ok-if-blocked",
        action="store_true",
        help="exit 0 even when artifacts are missing (informational inventory only)",
    )
    args = ap.parse_args()
    data_root = Path(args.data_root or os.environ.get("SCHEMA_BRIDGE_DATA", "/data"))

    print(f"SCHEMA_BRIDGE_DATA={data_root}")
    print("=== Required for paper raw element-level recompute ===")
    missing = []
    for label, rel in REQUIRED_FOR_RAW:
        ok = _exists(data_root, rel)
        print(f"  {'FOUND' if ok else 'MISS '}  {label}: {rel}")
        if not ok:
            missing.append(rel)

    print("=== Related offline assets (not sufficient for paper Direct) ===")
    for label, rel in OPTIONAL_RELATED:
        ok = _exists(data_root, rel)
        print(f"  {'FOUND' if ok else 'MISS '}  {label}: {rel}")

    if missing:
        print("\nStatus: BLOCKED for raw Direct/RT element-level recompute.")
        print("Use aggregate-only path: python3 experiments/E4/evaluate.py")
        print("Masking stage (no LLM): python3 experiments/E4/run_masking.py --limit 3")
        if args.ok_if_blocked:
            return 0
        return 2
    print("\nStatus: all required raw artifacts present.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
