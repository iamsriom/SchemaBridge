#!/usr/bin/env python3
"""Historical Hall4 diagnostic wrapper — delegates to the canonical E0 evaluator.

The previous standalone Hall4 helper retained historical F1/nGED columns from
older evaluations and was not the sole source of truth for Tables V/VI.

Canonical evaluator (Hall4 T/A/E/R, ``names_only`` nGED, genuine Domain gold)::

    python3 experiments/E0/reproduce_genuine_tables.py
    python3 experiments/E0/evaluate.py

Reference Hall4 tables under ``experiments/E0/reference/hall4/`` remain for
audit comparison only.
"""
from __future__ import annotations

import sys
from pathlib import Path

E0_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(E0_DIR))

print(
    "WARNING: reproduce_hall4_tables.py is a historical wrapper. "
    "Delegating to reproduce_genuine_tables.py.",
    file=sys.stderr,
)

from reproduce_genuine_tables import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
