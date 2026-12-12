#!/usr/bin/env python3
"""
RSchema Exp4 Experiment2 round-trip: schema2text NL -> DDL+metadata via GPT-4o-mini.

Reads NL from:
    <DATA_ROOT>/RSchema_ExpResults4/Experiment2/schema2text_<source>/NNNN.json

Writes to:
    <DATA_ROOT>/RSchema_ExpResults4/Experiment2/text2schema_gpt4omini_schema2text_<source>/NNNN.txt
    <DATA_ROOT>/RSchema_ExpResults4/Experiment2/text2schema_gpt4omini_schema2text_<source>/NNNN.json

Uses the same SYSTEM_PROMPT and OpenAI call pattern as
Text2ER/experiments/text2schema2_GPT4omini.py.

Examples:
    python rschema_exp4_text2schema_gpt4omini.py --dry-run
    python rschema_exp4_text2schema_gpt4omini.py --source deepseek --limit 2
    python rschema_exp4_text2schema_gpt4omini.py --all-sources
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DATA_ROOT = Path("/data") if Path("/data").is_dir() else SCRIPT_DIR.parent.parent
TEXT2ER_ROOT = DATA_ROOT / "Text2ER"
BASE_ROOT = DATA_ROOT / "RSchema_ExpResults4" / "Experiment2"
PREFIX_IN = "schema2text_"
PREFIX_OUT = "text2schema_gpt4omini_schema2text_"
MODEL_NAME = "gpt-4o-mini"
TRANSLATOR = "gpt4omini"

API_KEY_CANDIDATES = [
    DATA_ROOT / "openai_api.txt",
    TEXT2ER_ROOT / "openai_api.txt",
    Path("/data/openai_api.txt"),
    Path("/mnt/text2er-data/openai_api.txt"),
]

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

Infer table and column names that fit the description. Use snake_case for names. Be consistent with the narrative. Output only the raw JSON object."""

KNOWN_SOURCES = ("codellama13b", "llama31", "deepseek")


def load_api_key() -> str:
    import os

    env = os.environ.get("OPENAI_API_KEY", "").strip()
    if env:
        return env
    for path in API_KEY_CANDIDATES:
        if path.is_file():
            key = path.read_text(encoding="utf-8").strip()
            if key:
                return key
    print("Error: OpenAI API key not found. Set OPENAI_API_KEY or create openai_api.txt", file=sys.stderr)
    sys.exit(1)


def serial_stem(text_number: int) -> str:
    return f"{text_number:04d}"


def output_paths(out_dir: Path, text_number: int) -> tuple[Path, Path]:
    stem = serial_stem(text_number)
    return out_dir / f"{stem}.txt", out_dir / f"{stem}.json"


def discover_sources(base: Path) -> list[str]:
    names: list[str] = []
    if not base.is_dir():
        return names
    for d in sorted(base.iterdir()):
        if d.is_dir() and d.name.startswith(PREFIX_IN):
            src = d.name[len(PREFIX_IN) :]
            if src and list(d.glob("[0-9][0-9][0-9][0-9].json")):
                names.append(src)
    return names


def extract_json_from_response(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```\s*$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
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
                    return json.loads(text[start : i + 1])
        raise


def load_input_record(json_path: Path) -> dict | None:
    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    text_number = data.get("text_number")
    if text_number is None:
        try:
            text_number = int(json_path.stem)
        except ValueError:
            return None
    nl_text = (data.get("nl_text") or "").strip()
    if not nl_text:
        txt_path = json_path.with_suffix(".txt")
        if txt_path.is_file():
            nl_text = txt_path.read_text(encoding="utf-8").strip()
    if not nl_text or nl_text.startswith("ERROR:"):
        return None
    return {
        "text_number": int(text_number),
        "id": data.get("id"),
        "database": data.get("database") or f"rschema_{int(text_number):04d}",
        "nl_text": nl_text,
        "gold_question": data.get("gold_question"),
        "source_schema2text_llm": data.get("llm"),
        "input_json": str(json_path),
    }


def record_done(out_dir: Path, text_number: int) -> bool:
    out_txt, out_json = output_paths(out_dir, text_number)
    if not out_txt.is_file() or not out_json.is_file():
        return False
    try:
        data = json.loads(out_json.read_text(encoding="utf-8"))
    except Exception:
        return False
    ddl = (data.get("ddl") or "").strip()
    return bool(ddl) and not data.get("error") and "CREATE TABLE" in ddl.upper()


def text_to_schema(nl_text: str, database_name: str, client) -> dict:
    user_content = "\n".join(
        [
            f"Database name: {database_name}",
            "",
            "Natural language description:",
            nl_text,
        ]
    )
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        temperature=0.2,
    )
    raw = (response.choices[0].message.content or "").strip()
    if not raw:
        raise ValueError("Empty model response")
    out = extract_json_from_response(raw)
    if "ddl" not in out or "metadata" not in out:
        raise ValueError("Model response missing 'ddl' or 'metadata'")
    return out


def save_result(
    out_dir: Path,
    source_llm: str,
    rec: dict,
    result: dict | None,
    error: str | None = None,
) -> None:
    out_txt, out_json = output_paths(out_dir, rec["text_number"])
    database = rec["database"]
    nl_text = rec["nl_text"]

    out_obj: dict = {
        "text_number": rec["text_number"],
        "id": rec["id"],
        "llm": TRANSLATOR,
        "model_id": MODEL_NAME,
        "source_schema2text_llm": source_llm,
        "database": database,
        "nl_text": nl_text,
        "gold_question": rec.get("gold_question"),
        "input_json": rec.get("input_json"),
    }

    if result:
        ddl = result.get("ddl") or ""
        metadata = result.get("metadata") or {}
        if isinstance(metadata, dict):
            metadata.setdefault("database", database)
            if "tables" not in metadata and "columns_by_table" in metadata:
                metadata["tables"] = list(metadata["columns_by_table"].keys())
        else:
            metadata = {"database": database, "tables": [], "columns_by_table": {}}
        out_txt.write_text(ddl, encoding="utf-8")
        out_obj["ddl"] = ddl
        out_obj["metadata"] = metadata
    else:
        out_obj["error"] = error
        out_obj["ddl"] = None
        out_obj["metadata"] = {"database": database, "tables": [], "columns_by_table": {}}
        out_txt.write_text(f"ERROR: {error}\n", encoding="utf-8")

    out_json.write_text(json.dumps(out_obj, indent=2, default=str, ensure_ascii=False), encoding="utf-8")


def run_source(
    source_llm: str,
    base_root: Path,
    client,
    *,
    skip_existing: bool,
    limit: int | None,
    sleep_s: float,
) -> dict:
    in_dir = base_root / f"{PREFIX_IN}{source_llm}"
    out_dir = base_root / f"{PREFIX_OUT}{source_llm}"
    out_dir.mkdir(parents=True, exist_ok=True)

    json_paths = sorted(in_dir.glob("[0-9][0-9][0-9][0-9].json"))
    if limit and limit > 0:
        json_paths = json_paths[:limit]

    stats = {"source": source_llm, "ok": 0, "err": 0, "skipped": 0, "missing_nl": 0, "total": len(json_paths)}
    manifest: list[dict] = []

    for i, json_path in enumerate(json_paths, 1):
        rec = load_input_record(json_path)
        if not rec:
            stats["missing_nl"] += 1
            print(f"  [{source_llm}] [{i}/{len(json_paths)}] {json_path.stem} SKIP (no usable NL)", flush=True)
            continue

        tn = rec["text_number"]
        if skip_existing and record_done(out_dir, tn):
            stats["skipped"] += 1
            if i % 50 == 0 or i == len(json_paths):
                print(f"  [{source_llm}] [{i}/{len(json_paths)}] progress ok={stats['ok']} skip={stats['skipped']}", flush=True)
            continue

        try:
            result = text_to_schema(rec["nl_text"], rec["database"], client)
            save_result(out_dir, source_llm, rec, result)
            stats["ok"] += 1
            print(f"  [{source_llm}] [{i}/{len(json_paths)}] {serial_stem(tn)} OK", flush=True)
        except Exception as e:
            save_result(out_dir, source_llm, rec, None, error=str(e))
            stats["err"] += 1
            print(f"  [{source_llm}] [{i}/{len(json_paths)}] {serial_stem(tn)} ERROR: {e}", file=sys.stderr, flush=True)

        manifest.append({"text_number": tn, "id": rec.get("id"), "file": serial_stem(tn)})
        if sleep_s > 0:
            time.sleep(sleep_s)

    _rebuild_index_jsonl(out_dir)

    return stats


def _rebuild_index_jsonl(out_dir: Path) -> int:
    """Write index.jsonl from all valid NNNN.json outputs (not just this run)."""
    rows: list[dict] = []
    for p in sorted(out_dir.glob("[0-9][0-9][0-9][0-9].json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        tn = data.get("text_number")
        if tn is None:
            try:
                tn = int(p.stem)
            except ValueError:
                continue
        rows.append({"text_number": int(tn), "id": data.get("id"), "file": p.stem})
    index_path = out_dir / "index.jsonl"
    with index_path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Exp4 schema2text NL -> schema via GPT-4o-mini")
    parser.add_argument("--base-dir", type=Path, default=BASE_ROOT)
    parser.add_argument("--source", action="append", dest="sources", help="schema2text source LLM")
    parser.add_argument("--all-sources", action="store_true", help="Process all schema2text_* folders")
    parser.add_argument("--limit", type=int, default=None, help="Max records per source")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-skip-existing", action="store_true")
    parser.add_argument("--sleep", type=float, default=0.0, help="Seconds between API calls")
    args = parser.parse_args()

    if args.all_sources:
        sources = discover_sources(args.base_dir)
    else:
        sources = args.sources or discover_sources(args.base_dir)
    if not sources:
        print("No schema2text_* input folders found under", args.base_dir, file=sys.stderr)
        sys.exit(1)

    print(f"Base: {args.base_dir}")
    print(f"Sources: {sources}")
    print(f"Output prefix: {PREFIX_OUT}<source>/")
    print(f"Model: {MODEL_NAME}")

    if args.dry_run:
        for src in sources:
            in_dir = args.base_dir / f"{PREFIX_IN}{src}"
            n = len(list(in_dir.glob("[0-9][0-9][0-9][0-9].json")))
            out_dir = args.base_dir / f"{PREFIX_OUT}{src}"
            print(f"  {src}: {n} inputs -> {out_dir}")
        return

    try:
        from openai import OpenAI
    except ImportError:
        print("Install openai: pip install openai", file=sys.stderr)
        sys.exit(1)

    client = OpenAI(api_key=load_api_key())
    skip_existing = not args.no_skip_existing
    all_stats: list[dict] = []
    t0 = time.time()

    for src in sources:
        print(f"\n=== source: {src} ===", flush=True)
        stats = run_source(
            src,
            args.base_dir,
            client,
            skip_existing=skip_existing,
            limit=args.limit,
            sleep_s=args.sleep,
        )
        all_stats.append(stats)
        print(
            f"[{src}] done: ok={stats['ok']} err={stats['err']} "
            f"skipped={stats['skipped']} missing_nl={stats['missing_nl']}",
            flush=True,
        )

    summary = {
        "generated": datetime.now(timezone.utc).isoformat(),
        "model": MODEL_NAME,
        "base_dir": str(args.base_dir),
        "sources": all_stats,
        "elapsed_s": round(time.time() - t0, 1),
    }
    log_dir = DATA_ROOT / "RSchema_ExpResults4" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    summary_path = log_dir / f"text2schema_gpt4omini_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nFinished in {summary['elapsed_s']}s. Summary: {summary_path}")


if __name__ == "__main__":
    main()
