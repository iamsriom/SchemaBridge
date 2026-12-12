#!/usr/bin/env python3
"""Apply E4 structural masks to gold DDL (offline; no LLM).

Dry-run by default: prints counts and sample paths. Pass ``--write`` to materialize
masked DDL under ``experiments/E4/outputs/masked/``.

This recovers the *masking* stage of the Text2ER structural imputation pipeline.
Direct / round-trip reconstruction still requires private GPT-4o-mini prediction
trees (see ``check_raw_artifacts.py``) and is not performed here.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
E4 = Path(__file__).resolve().parent
sys.path.insert(0, str(E4))
sys.path.insert(0, str(ROOT))

from masking import (  # noqa: E402
    mask_attributes,
    mask_domain_integrity,
    mask_entity_integrity,
    mask_referential_integrity,
    mask_table,
)

MASKS = {
    "Case1Q1_T": ("MT Tables", mask_table),
    "Case1Q2_T": ("MA Attributes", mask_attributes),
    "Case1Q3_T": ("MD Domain", mask_domain_integrity),
    "Case1Q4_T": ("ME Entity", mask_entity_integrity),
    "Case1Q5_T": ("MR Referential", mask_referential_integrity),
}

DEFAULT_OUT = E4 / "outputs" / "masked"


def _enterprise_sql_files(data_root: Path) -> list[Path]:
    schema = data_root / "Text2ER" / "schema"
    if not schema.is_dir():
        schema = ROOT / "datasets" / "enterprise145" / "schema"
    return sorted(schema.glob("*.sql"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-root", default=None, help="data root (default: SCHEMA_BRIDGE_DATA or /data)")
    ap.add_argument("--limit", type=int, default=None, help="only first N gold SQL files")
    ap.add_argument("--case", choices=list(MASKS) + ["all"], default="all")
    ap.add_argument("--seed", type=int, default=42, help="RNG seed for mask_table")
    ap.add_argument("--write", action="store_true", help="write masked DDL JSON under --out-dir")
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()

    import os
    import random

    data_root = Path(args.data_root or os.environ.get("SCHEMA_BRIDGE_DATA", "/data"))
    files = _enterprise_sql_files(data_root)
    if not files:
        print(f"BLOCKED: no Enterprise gold SQL under {data_root}/Text2ER/schema or packaged datasets/", file=sys.stderr)
        return 2
    if args.limit is not None:
        files = files[: args.limit]

    cases = list(MASKS) if args.case == "all" else [args.case]
    print(f"gold_sql={len(files)} cases={cases} write={args.write} data_root={data_root}")

    written = 0
    for case in cases:
        label, fn = MASKS[case]
        out_dir = args.out_dir / case
        if args.write:
            out_dir.mkdir(parents=True, exist_ok=True)
        for i, path in enumerate(files):
            ddl = path.read_text(encoding="utf-8", errors="replace")
            if case == "Case1Q1_T":
                masked = fn(ddl, rng=random.Random(args.seed + i))
            else:
                masked = fn(ddl)
            if args.write:
                payload = {
                    "case": case,
                    "dimension": label,
                    "schema_file": path.name,
                    "gold_path": str(path),
                    "masked_ddl": masked,
                }
                (out_dir / f"{path.stem}.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
                written += 1
        print(f"  {case} ({label}): {len(files)} schemas")

    if args.write:
        print(f"Wrote {written} masked JSON files under {args.out_dir}")
    else:
        print("Dry-run only (pass --write to materialize masked DDL).")
        print("Direct/RT reconstruction is NOT run here; see check_raw_artifacts.py.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
