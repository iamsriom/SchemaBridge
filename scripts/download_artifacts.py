#!/usr/bin/env python3
"""Download / materialize SchemaBridge reproduction artifacts into gitignored paths.

Currently supports E0 Direct predictions from origin/icde2027-e0-verified via git archive.
Does not commit credentials or prediction dumps into the working tree index.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def fetch_e0_direct() -> int:
    dest = ROOT / "results" / "predictions" / "e0"
    dest.mkdir(parents=True, exist_ok=True)
    print("Extracting E0 Direct predictions from origin/icde2027-e0-verified ...")
    cmd = ["git", "archive", "origin/icde2027-e0-verified", "results/predictions/e0"]
    p = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE)
    if p.returncode != 0:
        print("FAILED: ensure origin/icde2027-e0-verified is fetched", file=sys.stderr)
        return p.returncode
    tar = subprocess.run(["tar", "-x", "-C", str(ROOT)], input=p.stdout)
    n = sum(1 for _ in dest.rglob("*.json"))
    print(f"OK: {n} JSON files under {dest} (gitignored; not staged)")
    return tar.returncode


def fetch_e0_baselines() -> int:
    """Archive PaperMethods aggregate JSON used when per-schema trees are absent."""
    dest = ROOT / "results" / "baselines"
    dest.mkdir(parents=True, exist_ok=True)
    print("Extracting E0 PaperMethods archive baselines from origin/icde2027-e0-verified ...")
    cmd = ["git", "archive", "origin/icde2027-e0-verified", "results/baselines"]
    p = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE)
    if p.returncode != 0:
        print("FAILED: baselines archive", file=sys.stderr)
        return p.returncode
    tar = subprocess.run(["tar", "-x", "-C", str(ROOT)], input=p.stdout)
    n = sum(1 for _ in dest.glob("e0_*papermethods*"))
    print(f"OK: {n} baseline artifact(s) under {dest}")
    return tar.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--experiment", choices=("E0", "all"), default="E0")
    ap.add_argument(
        "--baselines",
        action="store_true",
        help="also extract results/baselines PaperMethods aggregates",
    )
    args = ap.parse_args()
    subprocess.run(["git", "fetch", "origin", "icde2027-e0-verified"], cwd=ROOT, check=False)
    rc = 0
    if args.experiment in ("E0", "all"):
        rc = fetch_e0_direct()
        if rc == 0 and args.baselines:
            rc = fetch_e0_baselines()
    return rc


if __name__ == "__main__":
    sys.exit(main())
