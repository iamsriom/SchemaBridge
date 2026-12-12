"""
Read NL text from LLMTranslations/Cases (Case1Q1_T_mistral, Case1Q1_T_codellama, etc.)
and convert each .txt description back to schema (DDL + metadata) using GPT-4o-mini.
Results saved to CasesTranslations/<CaseFolder>/ with same folder naming (e.g. Case1Q1_T_mistral).

Uses the same SYSTEM_PROMPT and output structure as text2schema1_GPT4omini.py.

  cd /data/Text2ER && .venv/bin/python experiments/cases_text2schema_gpt4omini.py --limit 10   # test 10 per case
  .venv/bin/python experiments/cases_text2schema_gpt4omini.py                                  # full run
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
BASE_CASES = Path("/data/LLMTranslations/Cases")
BASE_OUT = Path("/data/LLMTranslations/CasesTranslations")
API_KEY_FILE = PROJECT_ROOT / "openai_api.txt"


def _nl_is_unusable(nl_text: str) -> bool:
    """Matches structural_imputation_pipeline.cases_nl_is_unusable (keep in sync)."""
    t = (nl_text or "").strip()
    if not t:
        return True
    if t.startswith("["):
        return True
    u = t.lstrip()
    if u.startswith("`"):
        return True
    if u.upper().startswith("CREATE TABLE"):
        return True
    return False


SYSTEM_PROMPT = """You are an expert at inferring relational database schemas from natural language descriptions.

Your task is to output a valid database schema that matches the description. You must respond with exactly one JSON object (no markdown, no extra text) with two keys:

1. "ddl": A string containing MySQL-style DDL. Use this exact format:
   - Start with a comment: -- Schema for database: <DatabaseName>
   - For each table: CREATE TABLE `table_name` ( ... ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb3;
   - Include column definitions with types (e.g. int(11), varchar(255), datetime, char(6)).
   - Use NOT NULL or DEFAULT NULL as appropriate.
   - Include PRIMARY KEY and FOREIGN KEY constraints. Use CONSTRAINT names like `table_ibfk_1`, REFERENCES with ON DELETE CASCADE ON UPDATE CASCADE where logical.
   - Use backticks for table and column names.

2. "metadata": A JSON object with this exact structure:
   - "database": string (database name)
   - "tables": array of table names (strings)
   - "columns_by_table": object mapping each table name to an array of column objects. Each column object must have:
     COLUMN_NAME, ORDINAL_POSITION (1-based), COLUMN_DEFAULT (null or string), IS_NULLABLE ("YES" or "NO"),
     DATA_TYPE, CHARACTER_MAXIMUM_LENGTH (number or null), NUMERIC_PRECISION (number or null), NUMERIC_SCALE (number or null),
     COLUMN_TYPE (e.g. "int(11)", "varchar(255)"), COLUMN_KEY ("PRI", "MUL", "UNI", or ""), EXTRA (string), COLUMN_COMMENT (string).

Infer table and column names that fit the description. Use snake_case for names. Be consistent with the narrative (e.g. accident ID linking tables). Output only the raw JSON object."""


def load_api_key() -> str:
    if not API_KEY_FILE.is_file():
        print("Error: API key file not found:", API_KEY_FILE, file=sys.stderr)
        sys.exit(1)
    return API_KEY_FILE.read_text().strip()


def discover_case_folders(base: Path) -> list[str]:
    """Return sorted list of folder names under Cases (e.g. Case1Q1_T_mistral) that have .txt files."""
    names = []
    if not base.is_dir():
        return names
    for d in sorted(base.iterdir()):
        if d.is_dir() and d.name.startswith("Case") and "_T_" in d.name:
            if list(d.glob("*.txt")):
                names.append(d.name)
    return names


def get_txt_files(input_dir: Path, limit: int | None = None) -> list[Path]:
    """Return sorted list of .txt paths; each must have a matching .json in the same dir."""
    paths = []
    for p in sorted(input_dir.glob("*.txt")):
        if (input_dir / f"{p.stem}.json").is_file():
            paths.append(p)
    if limit is not None:
        paths = paths[:limit]
    return paths


def extract_json_from_response(text: str) -> dict:
    """Extract a single JSON object from model response, stripping markdown code blocks if present."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```\s*$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        start = text.find("{")
        if start == -1:
            raise
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start : i + 1])
                    except json.JSONDecodeError:
                        break
        if "Expecting ','" in str(e) and hasattr(e, "pos") and e.pos is not None:
            try:
                repaired = text[: e.pos] + "," + text[e.pos :]
                return json.loads(repaired)
            except json.JSONDecodeError:
                pass
        repair = _repair_truncated_json(text[start:])
        if repair:
            return json.loads(repair)
        raise


def _extract_ddl_from_broken_response(text: str) -> dict | None:
    """When JSON is invalid, try to extract ddl string and build minimal metadata from it."""
    idx = text.find('"ddl"')
    if idx == -1:
        return None
    idx = text.find('"', idx + 5)
    if idx == -1:
        return None
    start = idx + 1
    parts = []
    i = start
    while i < len(text):
        c = text[i]
        if c == "\\" and i + 1 < len(text):
            parts.append(text[i : i + 2])
            i += 2
            continue
        if c == '"':
            j = i + 1
            while j < len(text) and text[j] in " \t\n\r":
                j += 1
            if j < len(text) and (text[j] in ",}" or text[j : j + 10] == '"metadata"'):
                break
        parts.append(c)
        i += 1
    else:
        return None
    ddl = "".join(parts).replace("\\n", "\n").replace('\\"', '"')
    tables = re.findall(r"CREATE\s+TABLE\s+[`']?(\w+)[`']?", ddl, re.IGNORECASE)
    tables = list(dict.fromkeys(tables))
    return {
        "ddl": ddl,
        "metadata": {"database": "", "tables": tables, "columns_by_table": {t: [] for t in tables}},
    }


def _repair_truncated_json(fragment: str) -> str | None:
    """Try to close truncated JSON."""
    if '"ddl"' not in fragment:
        return None
    suffix = '", "metadata": {"database": "", "tables": [], "columns_by_table": {}}}'
    closed = fragment.rstrip()
    if not closed.endswith('"'):
        closed += '"'
    closed += suffix
    try:
        json.loads(closed)
        return closed
    except json.JSONDecodeError:
        return None


def text_to_schema(
    nl_text: str,
    database_name: str,
    metadata_hint: dict | None,
    client,
    max_retries: int = 3,
    masked_ddl_fallback: str | None = None,
) -> dict:
    """Call GPT-4o-mini: NL when usable, else masked DDL from Cases .json (HF schema→text not re-run yet)."""
    if masked_ddl_fallback and _nl_is_unusable(nl_text):
        user_parts = [
            f"Database name: {database_name}",
            "",
            "Usable natural language was not available. Use this masked/partial MySQL DDL (from the structural-imputation pipeline) to infer the full schema.",
            "",
            "Masked / partial DDL:",
            masked_ddl_fallback.strip(),
        ]
    else:
        user_parts = [
            f"Database name: {database_name}",
            "",
            "Natural language description:",
            nl_text,
        ]
    if metadata_hint:
        tables = metadata_hint.get("tables", [])
        if tables:
            user_parts.append("")
            user_parts.append("(Reference: the original schema had these table names: " + ", ".join(tables) + ". You may infer a similar or identical structure from the text above.)")
    user_content = "\n".join(user_parts)
    last_err = None
    last_raw = None
    for attempt in range(max_retries):
        try:
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_content},
                ],
                temperature=0.2,
                max_tokens=16384,
            )
            raw = (response.choices[0].message.content or "").strip()
            last_raw = raw
            if not raw:
                raise ValueError("Empty model response")
            out = extract_json_from_response(raw)
            if "ddl" not in out or "metadata" not in out:
                raise ValueError("Model response missing 'ddl' or 'metadata'")
            return out
        except (json.JSONDecodeError, ValueError) as e:
            last_err = e
            if attempt + 1 == max_retries:
                fallback = last_raw and _extract_ddl_from_broken_response(last_raw)
                if fallback:
                    return fallback
                raise last_err
    raise last_err


def run_for_case_folder(
    case_folder: str,
    input_dir: Path,
    output_dir: Path,
    txt_files: list[Path],
    client,
    skip_existing: bool = True,
) -> None:
    """Process one case folder (e.g. Case1Q1_T_mistral): read .txt + .json, call GPT-4o-mini, write to CasesTranslations."""
    output_dir.mkdir(parents=True, exist_ok=True)
    n = len(txt_files)
    for i, txt_path in enumerate(txt_files, 1):
        stem = txt_path.stem
        json_path = input_dir / f"{stem}.json"
        if skip_existing and (output_dir / f"{stem}.json").exists():
            print("  [%d/%d] %s SKIP (already translated)" % (i, n, stem))
            sys.stdout.flush()
            continue

        nl_text = txt_path.read_text(encoding="utf-8").strip()

        database_name = stem
        metadata_hint = None
        masked_fallback: str | None = None
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
            database_name = data.get("schema_stem") or data.get("database", stem)
            if data.get("masked_ddl"):
                md = (data.get("masked_ddl") or "").strip()
                if md:
                    masked_fallback = md
                tables = re.findall(r"CREATE\s+TABLE\s+[`']?(\w+)[`']?", data["masked_ddl"], re.IGNORECASE)
                if tables:
                    metadata_hint = {"tables": list(dict.fromkeys(tables))}
        except Exception:
            data = {}

        nl_bad = _nl_is_unusable(nl_text)
        if nl_bad:
            if not masked_fallback:
                print("  [%d/%d] %s SKIP (unusable NL and no masked_ddl in .json)" % (i, n, stem))
                continue
            print("  [%d/%d] %s NOTE: unusable .txt → GPT uses masked_ddl (re-run fix_cases_placeholder_translations.py when GPU is free for real NL)" % (i, n, stem))

        try:
            result = text_to_schema(
                nl_text,
                database_name,
                metadata_hint,
                client,
                masked_ddl_fallback=masked_fallback if nl_bad else None,
            )
            ddl = result["ddl"]
            metadata = result["metadata"]
            if isinstance(metadata, dict):
                metadata.setdefault("database", database_name)
                if "tables" not in metadata and "columns_by_table" in metadata:
                    metadata["tables"] = list(metadata["columns_by_table"].keys())
            else:
                metadata = {"database": database_name, "tables": [], "columns_by_table": {}}

            (output_dir / f"{stem}.txt").write_text(ddl, encoding="utf-8")
            out_obj = {
                "schema_stem": stem,
                "database": database_name,
                "case_folder": case_folder,
                "nl_text": nl_text,
                "ddl": ddl,
                "metadata": metadata,
            }
            (output_dir / f"{stem}.json").write_text(
                json.dumps(out_obj, indent=2, default=str),
                encoding="utf-8",
            )
            print("  [%d/%d] %s -> %s.txt, %s.json" % (i, n, stem, stem, stem))
        except Exception as e:
            print("  [%d/%d] %s ERROR: %s" % (i, n, stem, e), file=sys.stderr)
        sys.stdout.flush()


def main():
    parser = argparse.ArgumentParser(
        description="Convert LLMTranslations/Cases text translations back to schema via GPT-4o-mini. Output: CasesTranslations/<CaseFolder>/."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process only first N files per case folder (default: all). Use 10 to test.",
    )
    parser.add_argument(
        "--case",
        type=str,
        default=None,
        help="Process only this case folder (e.g. Case1Q1_T_mistral). Default: all.",
    )
    parser.add_argument(
        "--no-skip-existing",
        action="store_true",
        help="Re-run even if output already exists.",
    )
    parser.add_argument(
        "--log",
        type=str,
        default=None,
        help="Append output to this log file.",
    )
    args = parser.parse_args()

    if not BASE_CASES.is_dir():
        print("Error: Cases directory not found:", BASE_CASES, file=sys.stderr)
        sys.exit(1)

    case_folders = discover_case_folders(BASE_CASES)
    if args.case:
        if args.case not in case_folders:
            print("Error: Case folder not found:", args.case, file=sys.stderr)
            sys.exit(1)
        case_folders = [args.case]

    if not case_folders:
        print("Error: No case folders with .txt files in", BASE_CASES, file=sys.stderr)
        sys.exit(1)

    log_file = None
    if args.log:
        log_file = open(args.log, "a", encoding="utf-8")

    def tee(msg: str = ""):
        print(msg)
        if log_file:
            log_file.write(msg + "\n")
            log_file.flush()

    tee("Case folders: %s" % case_folders)
    tee("Output base: %s" % BASE_OUT)
    if args.limit:
        tee("Limit: %d per folder" % args.limit)

    api_key = load_api_key()
    try:
        from openai import OpenAI
    except ImportError:
        tee("Install openai: pip install openai")
        sys.exit(1)
    client = OpenAI(api_key=api_key)

    for case_folder in case_folders:
        input_dir = BASE_CASES / case_folder
        output_dir = BASE_OUT / case_folder
        txt_files = get_txt_files(input_dir, limit=args.limit)
        if not txt_files:
            tee("\n--- %s: no .txt files (skip) ---" % case_folder)
            continue
        tee("\n--- %s: %d files -> %s ---" % (case_folder, len(txt_files), output_dir))
        run_for_case_folder(
            case_folder,
            input_dir,
            output_dir,
            txt_files,
            client,
            skip_existing=not args.no_skip_existing,
        )
        tee("Done %s" % case_folder)

    if log_file:
        log_file.close()
    tee("\nResults in %s" % BASE_OUT.resolve())


if __name__ == "__main__":
    main()
