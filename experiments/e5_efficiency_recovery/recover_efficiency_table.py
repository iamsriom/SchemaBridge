#!/usr/bin/env python3
"""Offline recovery of E5 efficiency means (Table XII / paper efficiency table).

Recomputes latency / tokens / cost from experiments/e5_small/outputs/e5_small_per_schema.csv
and compares against the previously published recovery CSV.

No API calls. Supports --limit for smoke tests on the first N schemata per cell.
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PER_SCHEMA = ROOT / "experiments" / "e5_small" / "outputs" / "e5_small_per_schema.csv"
PRIOR = HERE / "outputs" / "e5_efficiency_means.csv"
OUT = HERE / "outputs" / "e5_efficiency_means_recomputed.csv"

DATASET_LABEL = {
    "rschema": "RSchema",
    "schemabench": "SchemaBench",
    "enterprise145": "Enterprise-145",
}
DESCRIBER_LABEL = {
    "gpt_5_4_mini": "GPT-5.4-mini",
    "claude_sonnet_4_6": "Claude Sonnet 4.6",
}


def _f(x: str) -> float:
    return float(x) if x not in ("", None) else 0.0


def load_rows(limit: int | None) -> list[dict]:
    rows = list(csv.DictReader(PER_SCHEMA.open(encoding="utf-8")))
    rows = [r for r in rows if r.get("status") == "completed"]
    if limit is None:
        return rows
    # First `limit` unique schema_ids overall for a fast smoke, keep both prompts/describers
    # when those schema rows exist.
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
                for metric in (
                    "latency_mean",
                    "latency_median",
                    "input_tokens_mean",
                    "output_tokens_mean",
                    "total_tokens_mean",
                    "cost_mean",
                    "cost_round4",
                ):
                    row[f"{metric}_{tag}"] = ""
                continue
            lats = sorted(_f(r["total_latency_s"]) for r in grp)
            ins = [_f(r["total_input_tokens"]) for r in grp]
            outs = [_f(r["total_output_tokens"]) for r in grp]
            costs = [_f(r["total_cost_usd"]) for r in grp]
            row[f"latency_mean_{tag}"] = sum(lats) / n
            row[f"latency_median_{tag}"] = lats[n // 2] if n % 2 else 0.5 * (lats[n // 2 - 1] + lats[n // 2])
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
        # Only compare when this smoke has full N=10; otherwise compare schema-level formula via cost_round4 when N matches
        for tag in ("B", "D"):
            n_c = int(row[f"N_{tag}"] or 0)
            n_p = int(float(p[f"N_{tag}"]))
            if n_c != n_p:
                # smoke subset: skip aggregate equality, still require finite values
                if n_c == 0 or row[f"cost_mean_{tag}"] == "":
                    errors.append(f"{key} {tag}: empty smoke aggregate")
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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int, default=None, help="smoke: first N unique schema_ids")
    ap.add_argument("--write", action="store_true", help="write recomputed CSV")
    args = ap.parse_args()

    if not PER_SCHEMA.is_file():
        print(f"BLOCKED: missing {PER_SCHEMA}", file=sys.stderr)
        return 2

    rows = load_rows(args.limit)
    print(f"loaded {len(rows)} completed pipeline rows from {PER_SCHEMA.name} (limit={args.limit})")
    computed = aggregate(rows)
    fields = list(computed[0].keys()) if computed else []
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if args.write or args.limit is None:
        with OUT.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(computed)
        print(f"wrote {OUT}")

    if args.limit is None:
        errs = compare_to_prior(computed)
        if errs:
            print("FAIL vs prior e5_efficiency_means.csv:")
            for e in errs:
                print(" ", e)
            return 1
        print("PASS: recomputed efficiency means match prior e5_efficiency_means.csv")
        for row in computed:
            print(
                f"  {row['dataset']:15} {row['describer']:20} "
                f"cost B/D={row['cost_round4_B']}/{row['cost_round4_D']} "
                f"lat B/D={float(row['latency_mean_B']):.1f}/{float(row['latency_mean_D']):.1f}"
            )
        return 0

    # Smoke: recompute means for the subset and verify stage sums for 1–2 schemas
    sample_ids = sorted({r["schema_id"] for r in rows})
    print(f"SMOKE schema_ids={sample_ids}")
    bad = 0
    for sid in sample_ids:
        sub = [r for r in rows if r["schema_id"] == sid]
        for r in sub:
            desc = _f(r["desc_latency_s"]) + _f(r["ctor_latency_s"])
            tot = _f(r["total_latency_s"])
            if not math.isclose(desc, tot, abs_tol=1e-6):
                print(f"FAIL latency sum {sid} {r['describer']} {r['prompt']}: {desc} != {tot}")
                bad += 1
            tok = _f(r["desc_input_tokens"]) + _f(r["ctor_input_tokens"])
            if int(tok) != int(_f(r["total_input_tokens"])):
                print(f"FAIL input tokens {sid}: {tok} != {r['total_input_tokens']}")
                bad += 1
            cost = _f(r["desc_cost_usd"]) + _f(r["ctor_cost_usd"])
            if not math.isclose(cost, _f(r["total_cost_usd"]), abs_tol=1e-9):
                print(f"FAIL cost sum {sid}: {cost} != {r['total_cost_usd']}")
                bad += 1
            print(
                f"  OK {sid} {r['describer']}/{r['prompt']}: "
                f"lat={tot:.3f}s tokens={int(_f(r['total_input_tokens'])+_f(r['total_output_tokens']))} "
                f"cost={_f(r['total_cost_usd']):.6f} basis={r['desc_cost_basis']}/{r['ctor_cost_basis']}"
            )
    if bad:
        return 1
    print("PASS: smoke stage sums match totals for sampled schemata")
    return 0


if __name__ == "__main__":
    sys.exit(main())
