#!/usr/bin/env python3
"""Reproduce E0 Table V (tab:e0_overall) offline from archived Direct predictions.

Authoritative metric protocol
-----------------------------
* Parser: ``src.evaluator`` with ``legacy=False`` (corrected DDL parser).
* Structural F1: micro-averaged over the complete gold population.
* Hallucination: ``aggregate_hallucination_micro`` — unweighted mean of five
  dimension-wise micro false-positive rates
  ``H = (1/5) Σ_d max(0, Σ_i R_{i,d} − Σ_i M_{i,d}) / Σ_i R_{i,d}``
  (zero denominators contribute 0).
* Failures / empty / malformed predictions: scored as an *empty* schema against
  the retained gold record (gold counts included in micro F1; nGED = 1;
  Hall. is **not** forced to 1).
* No LLM / API calls.

Usage (from repo root)::

    python experiments/E0/reproduce_table_v.py
    python experiments/E0/reproduce_table_v.py --check-reference
    python experiments/E0/evaluate.py          # same entry point

Outputs under ``results/metrics/reproduced/``:
    E0_OVERALL_UNIFIED.csv / .json / .tex
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.evaluator import evaluate_predictions_dir  # noqa: E402
from src.metrics import ELEMENTS  # noqa: E402

OUT_DIR = ROOT / "results" / "metrics" / "reproduced"
REF_DIR = Path(__file__).resolve().parent / "reference"

DIRECT = {
    "RSchema": {
        "CodeLlama-13B": ROOT / "results/predictions/e0/rschema_exp4_codellama13b",
        "Llama-3.1-8B": ROOT / "results/predictions/e0/rschema_exp4_llama31",
        "DeepSeek-Coder-6.7B": ROOT / "results/predictions/e0/rschema_exp4_deepseek",
    },
    "SchemaBench": {
        "CodeLlama-13B": ROOT / "results/predictions/e0/schemabench_exp2_codellama13b",
        "Llama-3.1-8B": ROOT / "results/predictions/e0/schemabench_exp2_llama31",
        "DeepSeek-Coder-6.7B": ROOT / "results/predictions/e0/schemabench_exp2_deepseek",
    },
}
GOLD = {
    "RSchema": ROOT / "datasets/rschema/annotation.jsonl",
    "SchemaBench": ROOT / "datasets/schemabench/annotation_ddl.jsonl",
}
EXPECTED_N = {"RSchema": 518, "SchemaBench": 239}
METRICS = ["nged", "halluc", "tables", "attributes", "domain", "entity", "referential"]
LOWER = {"nged", "halluc"}
TOL = 0.0005


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def summarize(res: dict) -> dict:
    fe = res["five_elements"]
    return {
        "n": res["total_schemas"],
        "failed": res.get("failed", res.get("failed_count", 0)),
        "skipped": res.get("skipped", 0),
        "nged": res["mean_normalized_graph_edit_distance"],
        "halluc": res["hallucination"],
        "tables": fe["tables"]["f1"],
        "attributes": fe["attributes"]["f1"],
        "domain": fe["domain"]["f1"],
        "entity": fe["entity"]["f1"],
        "referential": fe["referential"]["f1"],
        "counts": {
            k: {kk: fe[k][kk] for kk in ("gold", "recreated", "matched", "hallucination_rate")}
            for k in ELEMENTS
        },
    }


def r3(x: float) -> float:
    return float(f"{x:.3f}")


def build_latex(rows: list[dict]) -> str:
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        "\\small",
        "\\setlength{\\tabcolsep}{3pt}",
        "\\renewcommand{\\arraystretch}{1.0}",
        "\\caption{E0: Schema design from natural language",
        "requirements. Mean nGED and micro-averaged",
        "hallucination rate (lower is better), and",
        "micro-averaged structural $F_1$ (higher is better).",
        "Best per dataset and column in bold.",
        "Claude Sonnet~4.6 and GPT-5.4-mini omitted (no Direct E0 predictions on disk).",
        "Failed predictions scored as empty schemas (nGED~$=$~1; Hall.\\ not forced to 1).}",
        "\\label{tab:e0_overall}",
        "",
        "\\begin{tabular*}{\\textwidth}",
        "{@{\\extracolsep{\\fill}}llccccccc@{}}",
        "\\toprule",
        "\\multirow{2}{*}{\\textbf{Dataset}}",
        "& \\multirow{2}{*}{\\textbf{Model}}",
        "& \\multirow{2}{*}{\\textbf{nGED} $\\downarrow$}",
        "& \\multirow{2}{*}{\\textbf{Hall.} $\\downarrow$}",
        "& \\multicolumn{5}{c}{\\textbf{Structural} $F_1$ $\\uparrow$} \\\\",
        "\\cmidrule(lr){5-9}",
        "& & & &",
        "\\textbf{Tables} & \\textbf{Attr.}",
        "& \\textbf{Domain} & \\textbf{Entity}",
        "& \\textbf{Ref.} \\\\",
        "\\midrule",
        "",
    ]

    def fmt(val: float, bold: bool) -> str:
        s = f"{val:.3f}"
        return f"\\textbf{{{s}}}" if bold else s

    by_ds: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_ds[r["dataset"]].append(r)

    first = True
    for ds in ["RSchema", "SchemaBench"]:
        ds_rows = by_ds[ds]
        best = {
            m: (min if m in LOWER else max)([r3(r[m]) for r in ds_rows]) for m in METRICS
        }
        if not first:
            lines.append("\\midrule")
            lines.append("")
        first = False
        for i, r in enumerate(ds_rows):
            cells = [ds if i == 0 else "", r["model"]]
            for m in METRICS:
                cells.append(fmt(r[m], r3(r[m]) == best[m]))
            lines.append(" & ".join(cells) + " \\\\")
        lines.append("")
    lines += ["\\bottomrule", "\\end{tabular*}", "\\end{table*}", ""]
    return "\n".join(lines)


def evaluate_all() -> dict:
    commit = "unavailable"
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:  # noqa: BLE001
        pass

    payload = {
        "started": utcnow(),
        "commit": commit,
        "python": sys.executable,
        "protocol": {
            "evaluator": "src.evaluator.evaluate_predictions_dir",
            "legacy": False,
            "include_failures": True,
            "hallucination": "aggregate_hallucination_micro (mean of 5 micro FP rates)",
            "failure_policy": "empty prediction vs gold; nGED=1; Hall not forced to 1",
        },
        "rows": [],
        "runs": {},
    }

    for ds, models in DIRECT.items():
        payload["runs"][ds] = {}
        for model, pred_dir in models.items():
            if not pred_dir.is_dir():
                raise FileNotFoundError(f"Missing predictions: {pred_dir}")
            if not GOLD[ds].is_file():
                raise FileNotFoundError(f"Missing gold: {GOLD[ds]}")
            print(f"[E0] {ds} / {model} ...", flush=True)
            res = evaluate_predictions_dir(
                pred_dir, GOLD[ds], legacy=False, include_failures=True
            )
            s = summarize(res)
            expected = EXPECTED_N[ds]
            if s["n"] != expected:
                raise RuntimeError(f"{ds}/{model}: scored {s['n']} != expected {expected}")
            for m in METRICS:
                if not (isinstance(s[m], float) and math.isfinite(s[m]) and 0.0 <= s[m] <= 1.0 + 1e-12):
                    raise RuntimeError(f"{ds}/{model}: {m} out of range: {s[m]}")
            failures = [
                {"stem": k, "id": v.get("id"), "reason": v.get("failure_reason")}
                for k, v in res["per_schema"].items()
                if v.get("failed")
            ]
            row = {"dataset": ds, "model": model, **{k: s[k] for k in METRICS}, "n": s["n"], "failed": s["failed"]}
            payload["rows"].append(row)
            payload["runs"][ds][model] = {
                "pred_dir": str(pred_dir.relative_to(ROOT)),
                "gold": str(GOLD[ds].relative_to(ROOT)),
                "json_files": len(list(pred_dir.glob("[0-9][0-9][0-9][0-9].json"))),
                "summary": s,
                "failures": failures,
            }
            print(
                f"  n={s['n']} failed={s['failed']} "
                f"nGED={s['nged']:.4f} Hall={s['halluc']:.4f} "
                f"T={s['tables']:.4f} A={s['attributes']:.4f} D={s['domain']:.4f} "
                f"E={s['entity']:.4f} R={s['referential']:.4f}",
                flush=True,
            )
    payload["finished"] = utcnow()
    return payload


def write_outputs(payload: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = payload["rows"]

    with (out_dir / "E0_OVERALL_UNIFIED.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["dataset", "model", "n", "failed", *METRICS])
        w.writeheader()
        for r in rows:
            w.writerow({**r, **{k: f"{r[k]:.6f}" for k in METRICS}})

    (out_dir / "E0_OVERALL_UNIFIED.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )
    (out_dir / "E0_OVERALL_UNIFIED.tex").write_text(build_latex(rows), encoding="utf-8")
    print(f"Wrote {out_dir / 'E0_OVERALL_UNIFIED.csv'}")
    print(f"Wrote {out_dir / 'E0_OVERALL_UNIFIED.json'}")
    print(f"Wrote {out_dir / 'E0_OVERALL_UNIFIED.tex'}")


def check_reference(payload: dict) -> int:
    ref_path = REF_DIR / "E0_OVERALL_UNIFIED.csv"
    if not ref_path.is_file():
        print(f"BLOCKED: reference file missing: {ref_path}")
        return 2
    ref_rows = list(csv.DictReader(ref_path.open(encoding="utf-8")))
    by_key = {(r["dataset"], r["model"]): r for r in payload["rows"]}
    ok = True
    print("Reference check (tolerance ±0.0005):")
    for ref in ref_rows:
        key = (ref["dataset"], ref["model"])
        got = by_key.get(key)
        if not got:
            print(f"  MISSING {key}")
            ok = False
            continue
        for m in METRICS:
            g, e = float(got[m]), float(ref[m])
            delta = abs(g - e)
            status = "PASS" if delta <= TOL else "FAIL"
            if status == "FAIL":
                ok = False
            print(f"  {status} {key[0]:12} {key[1]:22} {m:12} got={g:.6f} ref={e:.6f} Δ={delta:.6f}")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument(
        "--check-reference",
        action="store_true",
        help="compare recomputed metrics to experiments/E0/reference/E0_OVERALL_UNIFIED.csv",
    )
    ap.add_argument(
        "--out-dir",
        type=Path,
        default=OUT_DIR,
        help="output directory (default: results/metrics/reproduced)",
    )
    args = ap.parse_args()
    out_dir = args.out_dir

    payload = evaluate_all()
    write_outputs(payload, out_dir)
    if args.check_reference:
        return check_reference(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
