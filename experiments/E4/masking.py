#!/usr/bin/env python3
"""E4 DDL masking functions (1Q1–1Q5 / 1Q6) recovered from Text2ER.

Offline-only: no LLM, no network. Used by ``verify_masks.py`` and ``run_masking.py``.
Original source: ``/data/Text2ER/structural_imputation_pipeline.py`` (Step 2).
"""
from __future__ import annotations

import random
import re

def _find_table_blocks(ddl: str) -> list[tuple[int, int, str]]:
    """
    Find all CREATE TABLE ... ( ... ); blocks. Returns list of (start, end, block_text).
    Handles nested parentheses (e.g. CHECK constraints) by counting parens.
    """
    blocks = []
    pattern = re.compile(r"\bCREATE\s+TABLE\s+", re.IGNORECASE)
    pos = 0
    while True:
        m = pattern.search(ddl, pos)
        if not m:
            break
        start = m.start()
        # Find opening paren of column list (after table name)
        open_paren = ddl.find("(", m.end())
        if open_paren == -1:
            pos = m.end()
            continue
        depth = 1
        i = open_paren + 1
        while i < len(ddl) and depth > 0:
            if ddl[i] == "(":
                depth += 1
            elif ddl[i] == ")":
                depth -= 1
            i += 1
        if depth != 0:
            pos = m.end()
            continue
        # Include everything after the closing ")" up to and including the terminator (;\n or \n;\n)
        end = i
        rest = ddl[i:]
        # Match either ";\n" on same line as ) or "\n;\n" on next line
        match_trailing = re.match(r"[\s\S]*?(?:;\s*\n|\n;\s*\n)", rest)
        if match_trailing:
            end = i + match_trailing.end()
        else:
            # Fallback: include up to next ";" (newline may be missing at EOF)
            idx = rest.find(";")
            if idx >= 0:
                end = i + idx + 1
        blocks.append((start, end, ddl[start:end]))
        pos = end
    return blocks


def _extract_table_name_from_create_line(line: str) -> str | None:
    """Extract table name from first line of a CREATE TABLE block. Returns None if not matched."""
    m = re.match(r"\s*CREATE\s+TABLE\s+[`']?(\w+)[`']?\s*\(", line, re.IGNORECASE)
    return m.group(1).strip("`'") if m else None


def mask_table(ddl: str, rng: random.Random | None = None) -> str:
    """
    Mask 1: Hide one table.
    Find all CREATE TABLE blocks, randomly select exactly one and remove it.
    If the schema has only one table, skip masking (return original).
    """
    if rng is None:
        rng = random.Random()
    blocks = _find_table_blocks(ddl)
    if len(blocks) <= 1:
        return ddl
    idx = rng.randint(0, len(blocks) - 1)
    start, end, _ = blocks[idx]
    return ddl[:start].rstrip() + "\n\n" + ddl[end:].lstrip()


def mask_all_table_names(ddl: str) -> str:
    """
    New case: Remove all table names. Replace every table name with a placeholder
    (table_1, table_2, ...) only in CREATE TABLE and in REFERENCES so column names
    that match a table name are left unchanged (only table-name contexts are masked).
    """
    blocks = _find_table_blocks(ddl)
    if not blocks:
        return ddl
    # Collect table names in order of first appearance
    seen: set[str] = set()
    table_names_ordered: list[str] = []
    for _start, _end, block in blocks:
        first_line = block.split("\n")[0]
        name = _extract_table_name_from_create_line(first_line)
        if name and name not in seen:
            seen.add(name)
            table_names_ordered.append(name)
    if not table_names_ordered:
        return ddl
    # Map each name to placeholder (table_1, table_2, ...)
    name_to_placeholder = {name: f"table_{i+1}" for i, name in enumerate(table_names_ordered)}
    # Replace longest names first so substrings are not wrong (e.g. "user" vs "user_roles")
    sorted_names = sorted(name_to_placeholder.keys(), key=len, reverse=True)
    result = ddl
    for orig in sorted_names:
        repl = name_to_placeholder[orig]
        escaped = re.escape(orig)
        # Only replace where the name is used as a table identifier: followed by \s*\(
        # CREATE TABLE `name` ( or CREATE TABLE name (
        result = re.sub(
            r"(CREATE\s+TABLE\s+)[`']?" + escaped + r"[`']?(\s*\()",
            r"\g<1>`" + repl + r"`\g<2>",
            result,
            flags=re.IGNORECASE,
        )
        # REFERENCES `name` ( or REFERENCES name (
        result = re.sub(
            r"(REFERENCES\s+)[`']?" + escaped + r"[`']?(\s*\()",
            r"\g<1>`" + repl + r"`\g<2>",
            result,
            flags=re.IGNORECASE,
        )
    return result


def mask_attributes(ddl: str) -> str:
    """
    Mask 2: Hide attributes — keep only lines that define or reference
    Primary Keys, Foreign Keys, or References. Remove standard data columns
    (e.g. `name` varchar(50)).
    """
    blocks = _find_table_blocks(ddl)
    if not blocks:
        return ddl
    result = []
    pos = 0
    for start, end, block in blocks:
        result.append(ddl[pos:start])
        lines = block.split("\n")
        kept = []
        for i, line in enumerate(lines):
            stripped = line.strip()
            if not stripped or stripped.startswith("--"):
                kept.append(line)
                continue
            # Always keep first line of block (CREATE TABLE `name` ( )
            if i == 0 and re.match(r"^\s*CREATE\s+TABLE\s+", line, re.IGNORECASE):
                kept.append(line)
                continue
            # Keep: PRIMARY KEY, FOREIGN KEY, REFERENCES, or constraint lines containing them
            if re.search(r"\bPRIMARY\s+KEY\b", stripped, re.IGNORECASE):
                kept.append(line)
            elif re.search(r"\bFOREIGN\s+KEY\b", stripped, re.IGNORECASE):
                kept.append(line)
            elif re.search(r"\bREFERENCES\s+", stripped, re.IGNORECASE):
                kept.append(line)
            # Keep closing ); line
            elif stripped.startswith(")") or stripped == ");":
                kept.append(line)
            # Drop: plain column definitions (no PK/FK/REFERENCES)
            else:
                continue
        kept_text = "\n".join(kept)
        # Ensure we have parentheses; if everything was stripped, keep an empty shell (do NOT revert)
        if not re.search(r"\([\s\S]*\)", kept_text):
            kept_text = re.sub(r"\(.*\)", "()", block, flags=re.DOTALL)
        result.append(kept_text)
        pos = end
    result.append(ddl[pos:])
    return "".join(result)


# Common SQL data types and nullability (extend for your dialect)
TYPE_PATTERN = re.compile(
    r"\b(?:BIGINT|INT(?:EGER)?|TINYINT|SMALLINT|MEDIUMINT|INT\d*)\b",
    re.IGNORECASE,
)
TYPE_PATTERN_2 = re.compile(
    r"\b(?:VARCHAR\s*\(\s*\d+\s*\)|CHAR\s*\(\s*\d+\s*\)|CHARACTER\s+VARYING\s*\(\s*\d+\s*\))",
    re.IGNORECASE,
)
TYPE_PATTERN_3 = re.compile(
    r"\b(?:TEXT|MEDIUMTEXT|LONGTEXT|TINYTEXT|BLOB|MEDIUMBLOB|LONGBLOB)\b",
    re.IGNORECASE,
)
TYPE_PATTERN_4 = re.compile(
    r"\b(?:DATE|DATETIME|TIMESTAMP|TIME|YEAR)\b",
    re.IGNORECASE,
)
TYPE_PATTERN_5 = re.compile(
    r"\b(?:DECIMAL\s*\(\s*\d+\s*,\s*\d+\s*\)|NUMERIC\s*\(\s*\d+\s*,\s*\d+\s*\)|FLOAT|DOUBLE|REAL)\b",
    re.IGNORECASE,
)
TYPE_PATTERN_6 = re.compile(
    r"\b(?:ENUM\s*\([^)]+\)|SET\s*\([^)]+\))\b",
    re.IGNORECASE,
)
NULLABILITY_PATTERN = re.compile(
    r"\b(?:NOT\s+NULL|NULL)\b",
    re.IGNORECASE,
)
DEFAULT_PATTERN = re.compile(
    r"\bDEFAULT\s+(?:CURRENT_TIMESTAMP|NULL|\d+|'[^']*'|\"[^\"]*\")\b",
    re.IGNORECASE,
)
AUTO_INCREMENT_PATTERN = re.compile(r"\bAUTO_INCREMENT\b", re.IGNORECASE)


def mask_domain_integrity(ddl: str) -> str:
    """
    Mask 3: Hide domain integrity.
    Remove data types (INT, VARCHAR, TEXT, DATE, DECIMAL, etc.) and
    nullability (NOT NULL, NULL, DEFAULT ...). Output looks like pseudo-code:
    CREATE TABLE users ( id PRIMARY KEY, email, created_at );
    """
    def strip_type_and_nullability(line: str) -> str:
        s = line
        for pat in (
            TYPE_PATTERN_5,
            TYPE_PATTERN_4,
            TYPE_PATTERN_3,
            TYPE_PATTERN_2,
            TYPE_PATTERN_6,
            TYPE_PATTERN,
        ):
            s = pat.sub("", s)
        s = NULLABILITY_PATTERN.sub("", s)
        s = DEFAULT_PATTERN.sub("", s)
        s = AUTO_INCREMENT_PATTERN.sub("", s)
        # Collapse multiple spaces and trim trailing/leading commas/spaces
        s = re.sub(r"\s+", " ", s).strip()
        s = re.sub(r",\s*,", ",", s)
        s = re.sub(r"^\s*,\s*", "", s)
        s = re.sub(r"\s*,\s*$", "", s)
        return s

    lines = ddl.split("\n")
    out = []
    for line in lines:
        if "CREATE TABLE" in line.upper() or line.strip().startswith(")"):
            out.append(line)
            continue
        # KEY and CONSTRAINT lines have no data types; leave them unchanged to avoid breaking (e.g. KEY `name` (`col`))
        if re.search(r"\b(?:KEY\s+|CONSTRAINT\s+)\b", line, re.IGNORECASE):
            out.append(line)
            continue
        if re.search(r"\b(?:PRIMARY\s+KEY|FOREIGN\s+KEY|REFERENCES|UNIQUE)\b", line, re.IGNORECASE):
            out.append(strip_type_and_nullability(line))
        else:
            # Plain column: keep only identifier (first token, possibly backticked)
            col_match = re.match(r"^(\s*)([`\w]+)(\s*,?)", line)
            if col_match:
                out.append(col_match.group(1) + col_match.group(2) + col_match.group(3))
            else:
                out.append(strip_type_and_nullability(line))
    return "\n".join(out)


def mask_entity_integrity(ddl: str) -> str:
    """
    Mask 4: Hide entity integrity.
    Remove all PRIMARY KEY and UNIQUE constraints:
    - Inline: `id` int PRIMARY KEY -> `id` int
    - Table-level: CONSTRAINT pk_name PRIMARY KEY (col1, col2) -> remove line or constraint
    """
    lines = ddl.split("\n")
    out = []
    for line in lines:
        # Remove table-level CONSTRAINT ... PRIMARY KEY (...)
        if re.search(r"\bCONSTRAINT\s+\S+\s+PRIMARY\s+KEY\s*\([^)]+\)", line, re.IGNORECASE):
            continue
        # Remove standalone PRIMARY KEY (col1, col2) line
        if re.match(r"^\s*PRIMARY\s+KEY\s*\([^)]+\)\s*,?\s*$", line, re.IGNORECASE):
            continue
        # Remove UNIQUE (col) or UNIQUE KEY ...
        if re.match(r"^\s*UNIQUE\s+(?:KEY\s+)?(?:\([^)]+\)|\S+)\s*,?\s*$", line, re.IGNORECASE):
            continue
        if re.search(r"\bCONSTRAINT\s+\S+\s+UNIQUE\s+", line, re.IGNORECASE):
            continue
        # Inline: strip PRIMARY KEY and UNIQUE from column line
        s = re.sub(r"\bPRIMARY\s+KEY\b", "", line, flags=re.IGNORECASE)
        s = re.sub(r"\bUNIQUE\b", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\s+,", ",", s)
        s = re.sub(r",\s*,", ",", s)
        s = re.sub(r"\s+", " ", s).strip()
        if s and s != ",":
            out.append(s)
    # Remove trailing comma before closing paren (left when last line was a removed constraint)
    result = "\n".join(out)
    return re.sub(r",\s*\)", ")", result)


def mask_referential_integrity(ddl: str) -> str:
    """
    Mask 5: Hide referential integrity.
    Remove all FOREIGN KEY definitions and REFERENCES. Keep the column
    definitions (e.g. `user_id` int) but strip the structural link.
    """
    lines = ddl.split("\n")
    out = []
    for line in lines:
        # Remove entire line if it is only FOREIGN KEY (...) REFERENCES ...
        if re.match(
            r"^\s*(?:CONSTRAINT\s+\S+\s+)?FOREIGN\s+KEY\s*\([^)]+\)\s+REFERENCES\s+",
            line,
            re.IGNORECASE,
        ):
            continue
        # Inline REFERENCES parent(col) or parent(col1, col2) — remove "REFERENCES ..." from column line
        s = re.sub(r"\s+REFERENCES\s+\S+(?:\s*\(\s*[^)]+\s*\))?\s*,?\s*$", " ", line, flags=re.IGNORECASE)
        s = re.sub(r"\s+REFERENCES\s+\S+(?:\s*\(\s*[^)]+\s*\))?", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\s+", " ", s).strip()
        s = re.sub(r",\s*$", ",", s).strip()  # preserve trailing comma for column list
        if s and s != ",":
            out.append(s)
    # Remove trailing comma before closing paren (left when last line was a removed FK)
    result = "\n".join(out)
    return re.sub(r",\s*\)", ")", result)


