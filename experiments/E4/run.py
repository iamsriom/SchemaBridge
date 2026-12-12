#!/usr/bin/env python3
"""E4 generation entry point.

Offline by default:
  * masking stage → ``run_masking.py`` (no LLM)
  * raw artifact inventory → ``check_raw_artifacts.py``

Paid Direct / round-trip reconstruction (GPT-4o-mini on masked DDL) is refused
unless private prediction trees are already present; this package does not ship
API keys or call paid endpoints.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

E4 = Path(__file__).resolve().parent
ROOT = E4.parents[1]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "action",
        nargs="?",
        default="help",
        choices=("help", "mask", "check-raw", "evaluate"),
        help="mask=apply DDL masks; check-raw=inventory private trees; evaluate=aggregate recompute",
    )
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--write", action="store_true", help="with mask: write masked JSON")
    args, rest = ap.parse_known_args()

    if args.action == "help":
        print(__doc__)
        print("Examples:")
        print("  python3 experiments/E4/run.py mask --limit 3")
        print("  python3 experiments/E4/run.py check-raw")
        print("  python3 experiments/E4/run.py evaluate")
        print("  python3 experiments/E4/verify_masks.py")
        print("Paid Direct/RT generation is not available in this package.")
        return 0

    if args.action == "mask":
        cmd = [sys.executable, str(E4 / "run_masking.py")]
        if args.limit is not None:
            cmd += ["--limit", str(args.limit)]
        if args.write:
            cmd.append("--write")
        cmd += rest
        return subprocess.call(cmd, cwd=ROOT)

    if args.action == "check-raw":
        return subprocess.call([sys.executable, str(E4 / "check_raw_artifacts.py")] + rest, cwd=ROOT)

    if args.action == "evaluate":
        return subprocess.call([sys.executable, str(E4 / "evaluate.py")] + rest, cwd=ROOT)

    return 1


if __name__ == "__main__":
    sys.exit(main())
