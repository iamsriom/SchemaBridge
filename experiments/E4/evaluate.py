#!/usr/bin/env python3
"""Canonical E4 offline evaluation entry point.

Routes to the primary evaluator (aggregate-based recompute by default).

    python3 experiments/E4/evaluate.py
    python3 experiments/E4/evaluate.py --smoke
    python3 experiments/E4/evaluate.py --export-frozen-reference
    python3 experiments/E4/evaluate.py --raw
"""
from __future__ import annotations

import sys
from pathlib import Path

E4 = Path(__file__).resolve().parent
sys.path.insert(0, str(E4))

from evaluate_e4_primary import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
