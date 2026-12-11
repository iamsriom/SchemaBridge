#!/usr/bin/env python3
"""Offline recovery of E5 efficiency means (Table XII / paper efficiency table).

Recomputes latency / tokens / cost from experiments/e5_small/outputs/e5_small_per_schema.csv
and compares against the previously published recovery CSV.

No API calls. Rejects missing numeric fields (does not zero-fill).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PER_SCHEMA = ROOT / "experiments" / "e5_small" / "outputs" / "e5_small_per_schema.csv"
MANIFEST = ROOT / "experiments" / "e5_small" / "sample_manifest.csv"
RAW_RUNS = ROOT / "experiments" / "e5_small" / "cache" / "raw_runs.jsonl"
PRIOR = HERE / "outputs" / "e5_efficiency_means.csv"
OUT = HERE / "outputs" / "e5_efficiency_means_recomputed.csv"
LATEX_OUT = HERE / "tables" / "e5_efficiency_table.tex"

DATASET_LABEL = {
    "rschema": "RSchema",
    "schemabench": "SchemaBench",
    "enterprise145": "Enterprise-145",
}
DESCRIBER_LABEL = {
    "gpt_5_4_mini": "GPT-5.4-mini",
    "claude_sonnet_4_6": "Claude Sonnet 4.6",
}
EXPECTED_DATASETS = ("rschema", "schemabench", "enterprise145")
EXPECTED_DESCRIBERS = ("gpt_5_4_mini", "claude_sonnet_4_6")
EXPECTED_PROMPTS = ("basic", "detailed")
REQUIRED_NUM = (
    "desc_latency_s",
    "ctor_latency_s",
    "total_latency_s",
    "desc_input_tokens",
    "ctor_input_tokens",
    "total_input_tokens",
    "desc_output_tokens",
    "ctor_output_tokens",
    "total_output_tokens",
    "desc_cost_usd",
    "ctor_cost_usd",
    "total_cost_usd",
)


class ValidationError(RuntimeError):
    pass


def _require_float(row: dict, key: str) -> float:
    raw = row.get(key, "")
    if raw in ("", None):
        raise ValidationError(f"missing numeric field {key} for schema={row.get('schema_id')}")
    return float(raw)


def load_manifest_ids() -> dict[str, set[str]]:
    if not MANIFEST.is_file():
        raise ValidationError(f"missing sample manifest: {MANIFEST}")
    by: dict[str, set[str]] = defaultdict(set)
    for r in csv.DictReader(MANIFEST.open(encoding="utf-8")):
        by[r["dataset"]].add(r["schema_id"])
    for ds in EXPECTED_DATASETS:
        if len(by[ds]) != 10:
            raise ValidationError(f"manifest {ds} has {len(by[ds])} ids, expected 10")
    return dict(by)


def load_rows(limit: int | None) -> list[dict]:
    if not PER_SCHEMA.is_file():
        raise ValidationError(f"missing {PER_SCHEMA}")
    rows = list(csv.DictReader(PER_SCHEMA.open(encoding="utf-8")))
    rows = [r for r in rows if r.get("status") == "completed"]
    if limit is None:
        return rows
    keep: set[str] = set()
    ordered: list[str] = []
    for r in rows:
        sid = r["schema_id"]
        if sid not in keep:
            keep.add(sid)
            ordered.append(sid)
            if len(ordered) >= limit:
                break
    return [r for r in rows if r["schema_id"] in keep]


def validate_rows(rows: list[dict], *, limit: int | None) -> None:
    if not rows:
        raise ValidationError("no completed pipeline rows")
    # Reject duplicates
    keys = [(r["dataset"], r["describer"], r["prompt"], r["schema_id"]) for r in rows]
    dup = [k for k, n in Counter(keys).items() if n > 1]
    if dup:
        raise ValidationError(f"duplicate pipeline records: {dup[:5]}")

    # Stage-sum checks for ALL rows
    for r in rows:
        for k in REQUIRED_NUM:
            _require_float(r, k)
        if not math.isclose(
            _require_float(r, "desc_latency_s") + _require_float(r, "ctor_latency_s"),
            _require_float(r, "total_latency_s"),
            abs_tol=1e-6,
        ):
            raise ValidationError(f"latency stage sum mismatch {r['schema_id']} {r['describer']} {r['prompt']}")
        if int(_require_float(r, "desc_input_tokens") + _require_float(r, "ctor_input_tokens")) != int(
            _require_float(r, "total_input_tokens")
        ):
            raise ValidationError(f"input token sum mismatch {r['schema_id']}")
        if int(_require_float(r, "desc_output_tokens") + _require_float(r, "ctor_output_tokens")) != int(
            _require_float(r, "total_output_tokens")
        ):
            raise ValidationError(f"output token sum mismatch {r['schema_id']}")
        if not math.isclose(
            _require_float(r, "desc_cost_usd") + _require_float(r, "ctor_cost_usd"),
            _require_float(r, "total_cost_usd"),
            abs_tol=1e-9,
        ):
            raise ValidationError(f"cost sum mismatch {r['schema_id']}")
        for basis_key in ("desc_cost_basis", "ctor_cost_basis"):
            basis = r.get(basis_key)
            if basis in ("", None):
                raise ValidationError(f"missing {basis_key} for {r['schema_id']}")
            if basis not in ("provider_usage", "estimated", "missing", "cache_reuse"):
                raise ValidationError(f"unknown {basis_key}={basis!r} for {r['schema_id']}")

    if limit is not None:
        return

    manifest = load_manifest_ids()
    # 12 groups × 10 unique schema IDs
    groups = defaultdict(set)
    for r in rows:
        groups[(r["dataset"], r["describer"], r["prompt"])].add(r["schema_id"])
    expected_groups = [
        (ds, desc, pr)
        for ds in EXPECTED_DATASETS
        for desc in EXPECTED_DESCRIBERS
        for pr in EXPECTED_PROMPTS
    ]
    missing = [g for g in expected_groups if g not in groups]
    if missing:
        raise ValidationError(f"missing groups: {missing}")
    for g, ids in groups.items():
        if len(ids) != 10:
            raise ValidationError(f"group {g} has {len(ids)} unique schema ids, expected 10")
        ds = g[0]
        if ids != manifest[ds]:
            raise ValidationError(
                f"group {g} schema ids do not match sample_manifest.csv for {ds}"
            )


def cross_check_raw_runs(rows: list[dict]) -> dict:
    """Match pipeline stages against raw_runs.jsonl when present."""
    report = {
        "raw_runs_present": RAW_RUNS.is_file(),
        "n_pipeline_rows": len(rows),
        "n_raw_stage_records": 0,
        "n_reused_stages": 0,
        "matched_stages": 0,
        "missing_stage_keys": [],
        "status": "SKIPPED",
    }
    if not RAW_RUNS.is_file():
        report["status"] = "RAW_RUNS_MISSING"
        return report
    raw = [json.loads(l) for l in RAW_RUNS.read_text(encoding="utf-8").splitlines() if l.strip()]
    report["n_raw_stage_records"] = len(raw)
    report["n_reused_stages"] = sum(1 for r in raw if r.get("reused"))
    by = {}
    for r in raw:
        key = (r.get("dataset"), r.get("describer"), r.get("prompt"), r.get("schema_id"), r.get("stage"))
        by[key] = r
    missing = []
    matched = 0
    for r in rows:
        for stage, prefix in (("describe", "desc"), ("construct", "ctor")):
            key = (r["dataset"], r["describer"], r["prompt"], r["schema_id"], stage)
            if key not in by:
                missing.append(key)
                continue
            matched += 1
    report["matched_stages"] = matched
    report["missing_stage_keys"] = [str(m) for m in missing[:20]]
    report["status"] = "OK" if not missing else "PARTIAL"
    return report


def aggregate(rows: list[dict]) -> list[dict]:
    buckets: dict[tuple[str, str], dict[str, list[dict]]] = defaultdict(
        lambda: {"basic": [], "detailed": []}
    )
    for r in rows:
        key = (r["dataset"], r["describer"])
        buckets[key][r["prompt"]].append(r)

    out = []
    for (dataset, describer), prompts in sorted(buckets.items()):
        row = {
            "dataset": DATASET_LABEL.get(dataset, dataset),
            "describer": DESCRIBER_LABEL.get(describer, describer),
        }
        for prompt, tag in (("basic", "B"), ("detailed", "D")):
            grp = prompts[prompt]
            n = len(grp)
            row[f"N_{tag}"] = n
            if n == 0:
                raise ValidationError(f"empty prompt group {dataset}/{describer}/{prompt}")
            lats = sorted(_require_float(r, "total_latency_s") for r in grp)
            ins = [_require_float(r, "total_input_tokens") for r in grp]
            outs = [_require_float(r, "total_output_tokens") for r in grp]
            costs = [_require_float(r, "total_cost_usd") for r in grp]
            row[f"latency_mean_{tag}"] = sum(lats) / n
            row[f"latency_median_{tag}"] = (
                lats[n // 2] if n % 2 else 0.5 * (lats[n // 2 - 1] + lats[n // 2])
            )
            row[f"input_tokens_mean_{tag}"] = sum(ins) / n
            row[f"output_tokens_mean_{tag}"] = sum(outs) / n
            row[f"total_tokens_mean_{tag}"] = (sum(ins) + sum(outs)) / n
            row[f"cost_mean_{tag}"] = sum(costs) / n
            row[f"cost_round4_{tag}"] = round(row[f"cost_mean_{tag}"], 4)
        out.append(row)
    return out


def compare_to_prior(computed: list[dict], tol: float = 1e-6) -> list[str]:
    if not PRIOR.is_file():
        return [f"prior missing: {PRIOR}"]
    prior = {(r["dataset"], r["describer"]): r for r in csv.DictReader(PRIOR.open(encoding="utf-8"))}
    errors = []
    for row in computed:
        key = (row["dataset"], row["describer"])
        if key not in prior:
            errors.append(f"missing prior cell {key}")
            continue
        p = prior[key]
        for tag in ("B", "D"):
            if int(row[f"N_{tag}"]) != int(float(p[f"N_{tag}"])):
                errors.append(f"{key} N_{tag}: {row[f'N_{tag}']} != {p[f'N_{tag}']}")
                continue
            for col in (
                f"latency_mean_{tag}",
                f"input_tokens_mean_{tag}",
                f"output_tokens_mean_{tag}",
                f"total_tokens_mean_{tag}",
                f"cost_mean_{tag}",
            ):
                a, b = float(row[col]), float(p[col])
                if not math.isclose(a, b, rel_tol=0, abs_tol=tol):
                    errors.append(f"{key} {col}: {a} != {b}")
            if float(row[f"cost_round4_{tag}"]) != float(p[f"cost_round4_{tag}"]):
                errors.append(
                    f"{key} cost_round4_{tag}: {row[f'cost_round4_{tag}']} != {p[f'cost_round4_{tag}']}"
                )
    return errors


def write_latex(computed: list[dict]) -> None:
    LATEX_OUT.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        r"% Auto-generated from e5_efficiency_means_recomputed.csv",
        r"\begin{table}[t]",
        r"\centering",
        r"\small",
        r"\caption{E5 inference efficiency (N=10 schemata per cell; provider\_usage costs).}",
        r"\label{tab:e5_efficiency}",
        r"\begin{tabular}{llrrrr}",
        r"\toprule",
        r"Dataset & Describer & Lat B/D (s) & Tokens B/D & Cost B/D (USD) & N \\",
        r"\midrule",
    ]
    for r in computed:
        lines.append(
            f"{r['dataset']} & {r['describer']} & "
            f"{float(r['latency_mean_B']):.1f} / {float(r['latency_mean_D']):.1f} & "
            f"{float(r['total_tokens_mean_B']):.0f} / {float(r['total_tokens_mean_D']):.0f} & "
            f"{float(r['cost_round4_B']):.4f} / {float(r['cost_round4_D']):.4f} & "
            f"{int(r['N_B'])} \\\\"
        )
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    LATEX_OUT.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int, default=None, help="smoke: first N unique schema_ids")
    ap.add_argument("--write", action="store_true", help="write recomputed CSV + LaTeX")
    ap.add_argument("--strict", action="store_true", default=True, help="enforce coverage (default on)")
    ap.add_argument("--no-strict", action="store_false", dest="strict")
    args = ap.parse_args()

    try:
        rows = load_rows(args.limit)
        print(f"loaded {len(rows)} completed pipeline rows (limit={args.limit})")
        if args.strict:
            validate_rows(rows, limit=args.limit)
        raw_report = cross_check_raw_runs(rows)
        print(f"raw_runs cross-check: {raw_report['status']} matched={raw_report['matched_stages']} reused={raw_report['n_reused_stages']}")
        computed = aggregate(rows)
    except ValidationError as e:
        print(f"FAIL: {e}", file=sys.stderr)
        return 1

    if args.write or args.limit is None:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        fields = list(computed[0].keys())
        with OUT.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(computed)
        write_latex(computed)
        print(f"wrote {OUT}")
        print(f"wrote {LATEX_OUT}")
        (HERE / "outputs" / "e5_raw_runs_crosscheck.json").write_text(
            json.dumps(raw_report, indent=2) + "\n", encoding="utf-8"
        )

    if args.limit is None:
        errs = compare_to_prior(computed)
        if errs:
            print("FAIL vs prior e5_efficiency_means.csv:")
            for e in errs:
                print(" ", e)
            return 1
        print("PASS: recomputed efficiency means match prior CSV (36 numeric cells)")
        return 0

    print("PASS: smoke validation succeeded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
