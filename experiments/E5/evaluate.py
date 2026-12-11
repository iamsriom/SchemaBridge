#!/usr/bin/env python3
"""Canonical E5 offline evaluation: efficiency table recovery from e5_small records."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments" / "e5_efficiency_recovery"))

if __name__ == "__main__":
    # Default to full write+compare when no args
    if len(sys.argv) == 1:
        sys.argv.append("--write")
    from recover_efficiency_table import main  # noqa: E402

    sys.exit(main())
