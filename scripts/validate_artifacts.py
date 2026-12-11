#!/usr/bin/env python3
"""Validate expected artifact counts for offline reproduction."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

E0_DIRECT = {
    "rschema_exp4_codellama13b": 518,
    "rschema_exp4_llama31": 518,
    "rschema_exp4_deepseek": 518,
    "rschema_exp4_claude_sonnet_4_6": 518,
    "rschema_exp4_gpt_5_4_mini": 518,
    "schemabench_exp2_codellama13b": 239,
    "schemabench_exp2_llama31": 239,
    "schemabench_exp2_deepseek": 239,
    "schemabench_exp2_claude_sonnet_4_6": 239,
    "schemabench_exp2_gpt_5_4_mini": 239,
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--experiment", choices=("E0", "E4", "E5", "all"), default="all")
    args = ap.parse_args()
    rc = 0
    if args.experiment in ("E0", "all"):
        root = ROOT / "results/predictions/e0"
        total = 0
        for name, n_exp in E0_DIRECT.items():
            d = root / name
            n = len(list(d.glob("*.json"))) if d.is_dir() else 0
            total += n
            status = "OK" if n == n_exp else "FAIL"
            if status != "OK":
                rc = 1
            print(f"{status} E0 {name}: {n}/{n_exp}")
        print(f"E0 Direct total JSON: {total}/3785")
    if args.experiment in ("E4", "all"):
        need = [
            ROOT / "results/metrics/reproduced/E4_AUDIT/domain_joint_fixed_split.csv",
            ROOT / "results/metrics/reproduced/E4_AUDIT/e4_split_verification.csv",
            ROOT / "results/metrics/reproduced/E4_AUDIT/e4_recovery_verification.csv",
        ]
        for p in need:
            ok = p.is_file()
            print(f"{'OK' if ok else 'FAIL'} E4 {p.relative_to(ROOT)}")
            if not ok:
                rc = 1
        print("NOTE: E4 raw Direct/RT trees are private; aggregate CSVs only on main.")
    if args.experiment in ("E5", "all"):
        need = [
            ROOT / "experiments/e5_small/outputs/e5_small_per_schema.csv",
            ROOT / "experiments/e5_small/sample_manifest.csv",
            ROOT / "experiments/e5_small/cache/raw_runs.jsonl",
        ]
        for p in need:
            ok = p.is_file()
            print(f"{'OK' if ok else 'FAIL'} E5 {p.relative_to(ROOT)}")
            if not ok:
                rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
