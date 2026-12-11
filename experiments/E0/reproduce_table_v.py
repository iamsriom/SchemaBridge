#!/usr/bin/env python3
"""Historical diagnostic wrapper — delegates to the canonical E0 evaluator.

Do **not** use this script as an independent metric protocol. The previous
implementation documented five-dimensional hallucination, typed nGED, and only
three open-weight models. That protocol is obsolete.

Canonical evaluator (Hall4 T/A/E/R, ``names_only`` nGED, all five Direct models)::

    python3 experiments/E0/reproduce_genuine_tables.py
    python3 experiments/E0/evaluate.py

This file remains only so older docs/commands keep working.
"""
from __future__ import annotations

import sys
from pathlib import Path

E0_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(E0_DIR))

print(
    "WARNING: reproduce_table_v.py is a historical wrapper. "
    "Delegating to reproduce_genuine_tables.py (Hall4, names_only nGED, all Direct models).",
    file=sys.stderr,
)

from reproduce_genuine_tables import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
