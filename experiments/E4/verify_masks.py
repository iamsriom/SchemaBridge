#!/usr/bin/env python3
"""Verify E4 mask functions produce expected DDL changes (no LLM).

Recovered from ``/data/Text2ER/verify_masks_standalone.py``; imports
``experiments/E4/masking.py`` (vendored Text2ER Step 2).
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

E4 = Path(__file__).resolve().parent
sys.path.insert(0, str(E4))

from masking import (  # noqa: E402
    _find_table_blocks,
    mask_attributes,
    mask_domain_integrity,
    mask_entity_integrity,
    mask_referential_integrity,
    mask_table,
)

SAMPLE_DDL = """-- Schema for database: Test

CREATE TABLE `parent` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `name` varchar(100) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_name` (`name`)
) ENGINE=InnoDB;

CREATE TABLE `child` (
  `id` int(11) NOT NULL,
  `parent_id` int(11) NOT NULL,
  `value` decimal(10,2) DEFAULT NULL,
  PRIMARY KEY (`id`,`parent_id`),
  CONSTRAINT `fk_parent` FOREIGN KEY (`parent_id`) REFERENCES `parent` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB;
"""


def main() -> int:
    gold = SAMPLE_DDL
    blocks = _find_table_blocks(gold)
    n_tables = len(blocks)
    assert n_tables == 2, f"Expected 2 tables, got {n_tables}"
    errors: list[str] = []

    rng = random.Random(42)
    m1 = mask_table(gold, rng=rng)
    b1 = _find_table_blocks(m1)
    if len(b1) != 1:
        errors.append(f"mask_table: expected 1 table, got {len(b1)}")
    else:
        print("[Case1Q1_T] mask_table: OK (1 table removed)")

    m2 = mask_attributes(gold)
    if "varchar(100)" in m2 or "int(11)" in m2 or "decimal(10,2)" in m2:
        errors.append("mask_attributes: column types should be stripped")
    if "PRIMARY KEY" not in m2 or "FOREIGN KEY" not in m2 or "REFERENCES" not in m2:
        errors.append("mask_attributes: should keep PK/FK/REFERENCES")
    if not any("mask_attributes" in e for e in errors):
        print("[Case1Q2_T] mask_attributes: OK (only PK/FK/refs kept)")

    m3 = mask_domain_integrity(gold)
    if "int(11)" in m3 or "varchar(100)" in m3 or "NOT NULL" in m3 or "DEFAULT NULL" in m3:
        errors.append("mask_domain_integrity: types/nullability should be stripped")
    if "`id`" not in m3 or "`name`" not in m3:
        errors.append("mask_domain_integrity: column names should remain")
    if not any("mask_domain" in e for e in errors):
        print("[Case1Q3_T] mask_domain_integrity: OK (types/NULL stripped)")

    m4 = mask_entity_integrity(gold)
    if "PRIMARY KEY" in m4 or "UNIQUE" in m4:
        errors.append("mask_entity_integrity: PRIMARY KEY and UNIQUE should be removed")
    if "FOREIGN KEY" not in m4:
        errors.append("mask_entity_integrity: FOREIGN KEY should remain")
    if not any("mask_entity" in e for e in errors):
        print("[Case1Q4_T] mask_entity_integrity: OK (PK/UNIQUE removed)")

    m5 = mask_referential_integrity(gold)
    if "FOREIGN KEY" in m5 or "REFERENCES" in m5:
        errors.append("mask_referential_integrity: FOREIGN KEY and REFERENCES should be removed")
    if "PRIMARY KEY" not in m5:
        errors.append("mask_referential_integrity: PRIMARY KEY should remain")
    if not any("mask_referential" in e for e in errors):
        print("[Case1Q5_T] mask_referential_integrity: OK (FK/REFERENCES removed)")

    if errors:
        for e in errors:
            print("FAIL:", e)
        return 1
    print("\nAll 5 masks verified OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
