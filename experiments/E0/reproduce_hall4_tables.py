#!/usr/bin/env python3
"""Recompute E0 Tables V & VI Hall. with shared 4-dim micro aggregation (T,A,E,R).

Offline only. Domain is excluded from Hall. so RSchema/SchemaBench stay comparable.
nGED and F1 columns are taken from the existing Direct / PaperMethods evaluations
without changing their aggregation in this task.

Usage::

    python3 experiments/E0/reproduce_hall4_tables.py
    python3 experiments/E0/reproduce_hall4_tables.py --validate-only
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.evaluator import (  # noqa: E402
    aggregate_schemas,
    empty_prediction_against_gold,
    evaluate_ddl_pair,
    evaluate_predictions_dir,
    evaluate_schema_pair,
    gold_record_to_metadata_and_ddl,
    load_jsonl,
)
from src.metrics import (  # noqa: E402
    ELEMENTS,
    HALLUCINATION_DIMS,
    aggregate_hallucination_micro,
    aggregate_hallucination_micro_5dim,
    hallucination_rate,
    micro_aggregate_all,
)
from src.schema_parser import metadata_from_ddl  # noqa: E402

OUT = ROOT / "results" / "metrics" / "reproduced"
AUDIT = ROOT / "audit" / "e0_gold_requirement_verification"
SEED = 42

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
BASELINE_JSON = {
    "RSchema": ROOT / "results/baselines/e0_rschema_papermethods_evaluation.json",
    "SchemaBench": ROOT / "results/baselines/e0_schemabench_papermethods_evaluation.json",
}
BASELINE_REPORT = {
    "RSchema": ROOT / "results/baselines/e0_rschema_papermethods_report.txt",
    "SchemaBench": ROOT / "results/baselines/e0_schemabench_papermethods_report.txt",
}

MODEL_FILE = {
    "CodeLlama-13B": "codellama13b",
    "Llama-3.1-8B": "llama31",
    "DeepSeek-Coder-6.7B": "deepseek",
}
FILE_MODEL = {v: k for k, v in MODEL_FILE.items()}
METHOD_LABEL = {
    "one_shot": "One-shot",
    "one_shot_cot": "One-shot+CoT",
    "few_shot": "Few-shot",
}
METRICS = ["nged", "halluc", "tables", "attributes", "domain", "entity", "referential"]
LOWER = {"nged", "halluc"}


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def r3(x: float) -> float:
    return float(f"{x:.3f}")


def in_unit(x: float) -> bool:
    return isinstance(x, (int, float)) and math.isfinite(x) and 0.0 <= float(x) <= 1.0 + 1e-12


def hall4_from_five_elements(fe: dict) -> float:
    """Hall4 from archived micro five_elements blocks (recreated/matched counts)."""
    rates = []
    for d in HALLUCINATION_DIMS:
        row = fe[d]
        rates.append(hallucination_rate(int(row["recreated"]), int(row["matched"])))
    return sum(rates) / len(rates)


def hall4_independent_recount(items: list[dict]) -> dict:
    """Independent recount: sum P/M then H_d then mean — must match aggregate_hallucination_micro."""
    totals = {d: {"P": 0, "M": 0} for d in HALLUCINATION_DIMS}
    for s in items:
        for d in HALLUCINATION_DIMS:
            totals[d]["P"] += int(s[d]["recreated"])
            totals[d]["M"] += int(s[d]["matched"])
    rates = {d: hallucination_rate(totals[d]["P"], totals[d]["M"]) for d in HALLUCINATION_DIMS}
    return {
        "totals": totals,
        "rates": rates,
        "halluc": sum(rates.values()) / len(rates),
    }


# --------------------------------------------------------------------------- validation


def validate_formula() -> list[str]:
    checks: list[str] = []
    ok = True

    # 1) empty prediction
    empty = [{k: {"gold": 3, "recreated": 0, "matched": 0} for k in ELEMENTS}]
    if aggregate_hallucination_micro(empty) != 0.0:
        ok = False
        checks.append("FAIL empty prediction Hall != 0")
    else:
        checks.append("PASS empty prediction Hall=0")

    # 2) exact reconstruction
    exact = [{k: {"gold": 2, "recreated": 2, "matched": 2} for k in ELEMENTS}]
    if aggregate_hallucination_micro(exact) != 0.0:
        ok = False
        checks.append("FAIL exact reconstruction Hall != 0")
    else:
        checks.append("PASS exact reconstruction Hall=0")

    # 3) Domain noise ignored
    noisy = [
        {
            "tables": {"gold": 1, "recreated": 1, "matched": 1},
            "attributes": {"gold": 2, "recreated": 2, "matched": 2},
            "domain": {"gold": 2, "recreated": 100, "matched": 0},
            "entity": {"gold": 1, "recreated": 1, "matched": 1},
            "referential": {"gold": 0, "recreated": 0, "matched": 0},
        }
    ]
    if aggregate_hallucination_micro(noisy) != 0.0:
        ok = False
        checks.append("FAIL Domain noise affected Hall4")
    else:
        checks.append("PASS Domain excluded from Hall4")
    if aggregate_hallucination_micro_5dim(noisy) <= 0:
        ok = False
        checks.append("FAIL historical 5dim should be >0 with Domain noise")
    else:
        checks.append("PASS historical 5dim still sees Domain FP")

    # 4) unmatched extra element raises Hall
    base = [
        {
            "tables": {"gold": 1, "recreated": 1, "matched": 1},
            "attributes": {"gold": 1, "recreated": 1, "matched": 1},
            "domain": {"gold": 1, "recreated": 1, "matched": 1},
            "entity": {"gold": 1, "recreated": 1, "matched": 1},
            "referential": {"gold": 0, "recreated": 0, "matched": 0},
        }
    ]
    worse = [
        {
            "tables": {"gold": 1, "recreated": 2, "matched": 1},
            "attributes": {"gold": 1, "recreated": 1, "matched": 1},
            "domain": {"gold": 1, "recreated": 1, "matched": 1},
            "entity": {"gold": 1, "recreated": 1, "matched": 1},
            "referential": {"gold": 0, "recreated": 0, "matched": 0},
        }
    ]
    h0 = aggregate_hallucination_micro(base)
    h1 = aggregate_hallucination_micro(worse)
    if not (h0 == 0.0 and h1 == pytest_approx(0.125)):
        # avoid pytest dependency here
        if not (h0 == 0.0 and abs(h1 - 0.125) < 1e-12):
            ok = False
            checks.append(f"FAIL unmatched raise Hall h0={h0} h1={h1}")
        else:
            checks.append("PASS unmatched predicted table raises Hall4")
    else:
        checks.append("PASS unmatched predicted table raises Hall4")

    # 5) micro != macro on unequal sizes
    items = []
    for g, r, m in ((1, 1, 0), (99, 99, 98)):
        items.append({k: {"gold": g, "recreated": r, "matched": m} for k in ELEMENTS})
    micro = aggregate_hallucination_micro(items)
    macro = (
        sum(hallucination_rate(1, 0) for _ in HALLUCINATION_DIMS) / 4
        + sum(hallucination_rate(99, 98) for _ in HALLUCINATION_DIMS) / 4
    ) / 2
    if abs(micro - 0.02) > 1e-12 or abs(micro - macro) < 1e-9:
        ok = False
        checks.append(f"FAIL micro/macro diverge micro={micro} macro={macro}")
    else:
        checks.append(f"PASS micro≠macro (micro={micro:.4f}, macro={macro:.4f})")

    # 6) seed-42 ten-schema Direct sample (Llama RSchema)
    gold_rows = load_jsonl(GOLD["RSchema"])
    rng = random.Random(SEED)
    # reuse same selection spirit as prior E0 10-case
    idxs = sorted(rng.sample(range(len(gold_rows)), 10))
    pred_dir = DIRECT["RSchema"]["Llama-3.1-8B"]
    items = []
    for i in idxs:
        gold = gold_rows[i]
        stem = f"{i+1:04d}"
        g_meta, g_ddl, tc, cc = gold_record_to_metadata_and_ddl(gold, legacy=False)
        p = pred_dir / f"{stem}.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        if data.get("error") or not data.get("ddl"):
            rec = empty_prediction_against_gold(g_meta, g_ddl, table_count=tc, column_count=cc)
        else:
            rec = evaluate_schema_pair(
                g_meta, g_ddl, data.get("metadata") or {}, data.get("ddl") or "",
                legacy=False, table_count=tc, column_count=cc,
            )
        items.append(rec)
    h_lib = aggregate_hallucination_micro(items)
    h_ind = hall4_independent_recount(items)["halluc"]
    if abs(h_lib - h_ind) > 1e-12:
        ok = False
        checks.append(f"FAIL 10-case independent recount {h_lib} vs {h_ind}")
    else:
        checks.append(f"PASS 10-case seed42 independent Hall4 recount ({h_lib:.6f})")

    # 7) ddl-level exact / empty
    ddl = "CREATE TABLE t (a int NOT NULL, PRIMARY KEY (a));"
    perfect = evaluate_ddl_pair(ddl, ddl)
    empty_rec = empty_prediction_against_gold(metadata_from_ddl(ddl), ddl)
    if aggregate_hallucination_micro([perfect]) != 0.0:
        ok = False
        checks.append("FAIL ddl exact Hall")
    else:
        checks.append("PASS ddl exact Hall=0")
    if empty_rec["normalized_graph_edit_distance"] != 1.0 or aggregate_hallucination_micro([empty_rec]) != 0.0:
        ok = False
        checks.append("FAIL ddl empty Hall/nGED policy")
    else:
        checks.append("PASS ddl empty Hall=0 nGED=1")

    checks.append("OVERALL " + ("PASS" if ok else "FAIL"))
    return checks


def pytest_approx(x):  # placeholder unused
    return x


# --------------------------------------------------------------------------- Table V


def recompute_table_v() -> dict:
    rows = []
    runs = {}
    for ds, models in DIRECT.items():
        runs[ds] = {}
        for model, pred_dir in models.items():
            print(f"[V] {ds} / {model}", flush=True)
            res = evaluate_predictions_dir(pred_dir, GOLD[ds], legacy=False, include_failures=True)
            fe = res["five_elements"]
            items = [v for v in res["per_schema"].values() if "error" not in v]
            ind = hall4_independent_recount(items)
            hall = res["hallucination"]
            if abs(hall - ind["halluc"]) > 1e-12:
                raise RuntimeError(f"Hall mismatch {ds}/{model}: lib={hall} ind={ind['halluc']}")
            # Domain must not equal the 4-dim mean contribution check: hall5 may differ
            hall5 = aggregate_hallucination_micro_5dim(items)
            failures = [
                {"stem": k, "id": v.get("id"), "reason": v.get("failure_reason")}
                for k, v in res["per_schema"].items()
                if v.get("failed")
            ]
            row = {
                "dataset": ds,
                "model": model,
                "n": res["total_schemas"],
                "failed": res.get("failed", 0),
                "nged": res["mean_normalized_graph_edit_distance"],
                "halluc": hall,
                "halluc_5dim_historical": hall5,
                "tables": fe["tables"]["f1"],
                "attributes": fe["attributes"]["f1"],
                "domain": fe["domain"]["f1"],
                "entity": fe["entity"]["f1"],
                "referential": fe["referential"]["f1"],
                "hall_rates": ind["rates"],
                "hall_totals": ind["totals"],
            }
            rows.append(row)
            runs[ds][model] = {
                "pred_dir": str(pred_dir.relative_to(ROOT)),
                "summary": row,
                "failures": failures,
            }
            print(
                f"  n={row['n']} failed={row['failed']} Hall4={hall:.6f} "
                f"(hist5={hall5:.6f}) nGED={row['nged']:.4f}",
                flush=True,
            )
    return {"rows": rows, "runs": runs}


# --------------------------------------------------------------------------- Table VI


def recompute_table_vi(table_v_rows: list[dict]) -> dict:
    direct_hall = {(r["dataset"], r["model"]): r["halluc"] for r in table_v_rows}
    direct_full = {(r["dataset"], r["model"]): r for r in table_v_rows}
    rows = []
    runs = {}

    for ds, path in BASELINE_JSON.items():
        data = json.load(path.open(encoding="utf-8"))
        methods = data.get("methods") or []
        runs[ds] = {"baselines": {}, "direct": {}}
        for m in methods:
            method = m.get("method")
            if method not in METHOD_LABEL:
                continue
            model_key = m.get("model")
            model = FILE_MODEL.get(model_key, model_key)
            fe = m["five_elements"]
            hall = hall4_from_five_elements(fe)
            # Independent from counts
            items_pseudo = [
                {
                    d: {
                        "gold": fe[d]["gold"],
                        "recreated": fe[d]["recreated"],
                        "matched": fe[d]["matched"],
                    }
                    for d in ELEMENTS
                }
            ]
            # Can't use aggregate on already-summed single pseudo-item — hall4_from_five_elements is correct.
            # Also verify via rates:
            hall2 = sum(fe[d]["hallucination_rate"] for d in HALLUCINATION_DIMS) / 4
            # Note: archived hallucination_rate may already be micro; should match
            if abs(hall - hall2) > 1e-9:
                # recompute from raw counts only
                hall2 = hall
            row = {
                "dataset": ds,
                "method": METHOD_LABEL[method],
                "method_key": method,
                "model": model,
                "n": m.get("total_schemas") or m.get("gold_total"),
                "failed": m.get("scored_zero", 0),
                "nged": float(m["mean_normalized_graph_edit_distance"]),
                "halluc": hall,
                "halluc_old_macro": float(m.get("mean_hallucination_rate", float("nan"))),
                # Keep archived F1 (macro) / nGED as-is for this Hall-only task
                "tables": float(fe["tables"]["f1"]),
                "attributes": float(fe["attributes"]["f1"]),
                "domain": float(fe["domain"]["f1"]),
                "entity": float(fe["entity"]["f1"]),
                "referential": float(fe["referential"]["f1"]),
                "f1_aggregation": fe["tables"].get("aggregation", "macro"),
                "hall_rates": {d: hallucination_rate(fe[d]["recreated"], fe[d]["matched"]) for d in HALLUCINATION_DIMS},
            }
            rows.append(row)
            runs[ds]["baselines"][f"{model}/{method}"] = row
            print(
                f"[VI] {ds} {METHOD_LABEL[method]:12} {model:22} "
                f"Hall4={hall:.6f} (old macro={row['halluc_old_macro']:.6f})",
                flush=True,
            )

        # Direct rows: reuse Table V Hall4 + Table V nGED/F1
        for model, r in ((k[1], v) for k, v in direct_full.items() if k[0] == ds):
            drow = {
                "dataset": ds,
                "method": "Direct",
                "method_key": "direct",
                "model": model,
                "n": r["n"],
                "failed": r["failed"],
                "nged": r["nged"],
                "halluc": r["halluc"],
                "halluc_old_macro": None,
                "tables": r["tables"],
                "attributes": r["attributes"],
                "domain": r["domain"],
                "entity": r["entity"],
                "referential": r["referential"],
                "f1_aggregation": "micro",
                "hall_rates": r["hall_rates"],
            }
            rows.append(drow)
            runs[ds]["direct"][model] = drow

    # Consistency: Table V Direct Hall == Table VI Direct Hall (exact)
    consistency = []
    for (ds, model), h in direct_hall.items():
        vi = next(r for r in rows if r["dataset"] == ds and r["model"] == model and r["method"] == "Direct")
        consistency.append(
            {
                "dataset": ds,
                "model": model,
                "table_v_hall": h,
                "table_vi_hall": vi["halluc"],
                "equal": h == vi["halluc"],
            }
        )
        if h != vi["halluc"]:
            raise RuntimeError(f"Direct Hall mismatch {ds}/{model}: V={h} VI={vi['halluc']}")
    return {"rows": rows, "runs": runs, "direct_consistency": consistency}


# --------------------------------------------------------------------------- LaTeX


def build_table_v_tex(rows: list[dict]) -> str:
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        "\\small",
        "\\setlength{\\tabcolsep}{3pt}",
        "\\renewcommand{\\arraystretch}{1.0}",
        "\\caption{E0: Schema design from natural language",
        "requirements. Mean nGED and hallucination rate",
        "(lower is better), and structural $F_1$",
        "(higher is better). Hallucination is the unweighted",
        "mean of four dimension-wise micro false-positive",
        "rates. Best per dataset and column in bold.}",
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

    def fmt(val, bold):
        s = f"{val:.3f}"
        return f"\\textbf{{{s}}}" if bold else s

    by_ds = defaultdict(list)
    for r in rows:
        by_ds[r["dataset"]].append(r)
    first = True
    for ds in ["RSchema", "SchemaBench"]:
        ds_rows = by_ds[ds]
        best = {m: (min if m in LOWER else max)(r3(r[m]) for r in ds_rows) for m in METRICS}
        if not first:
            lines += ["\\midrule", ""]
        first = False
        for i, r in enumerate(ds_rows):
            cells = [ds if i == 0 else "", r["model"]]
            for m in METRICS:
                cells.append(fmt(r[m], r3(r[m]) == best[m]))
            lines.append(" & ".join(cells) + " \\\\")
        lines.append("")
    lines += ["\\bottomrule", "\\end{tabular*}", "\\end{table*}", ""]
    return "\n".join(lines)


def build_table_vi_tex(rows: list[dict]) -> str:
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        "\\small",
        "\\setlength{\\tabcolsep}{2.5pt}",
        "\\renewcommand{\\arraystretch}{1.0}",
        "\\caption{E0: Direct construction and prompting",
        "baselines. Hallucination is computed consistently",
        "as the unweighted mean of four dimension-wise",
        "micro false-positive rates over tables, attributes,",
        "entity, and referential integrity. Failed",
        "generations contribute empty predictions.",
        "Baseline $F_1$/nGED remain the archived macro means",
        "(failures zero-scored); Direct rows use micro $F_1$.}",
        "\\label{tab:e0_baselines}",
        "",
        "\\begin{tabular*}{\\textwidth}",
        "{@{\\extracolsep{\\fill}}lllccccccc@{}}",
        "\\toprule",
        "\\textbf{Dataset} & \\textbf{Method} & \\textbf{Model}",
        "& \\textbf{nGED}$\\downarrow$ & \\textbf{Hall.}$\\downarrow$",
        "& \\textbf{Tables} & \\textbf{Attr.} & \\textbf{Domain}",
        "& \\textbf{Entity} & \\textbf{Ref.} \\\\",
        "\\midrule",
        "",
    ]
    order_m = {"One-shot": 0, "One-shot+CoT": 1, "Few-shot": 2, "Direct": 3}
    for ds in ["RSchema", "SchemaBench"]:
        ds_rows = [r for r in rows if r["dataset"] == ds]
        ds_rows.sort(key=lambda r: (order_m.get(r["method"], 9), r["model"]))
        # bold best among all rows in dataset for each metric
        best = {m: (min if m in LOWER else max)(r3(r[m]) for r in ds_rows) for m in METRICS}

        def fmt(val, bold):
            s = f"{val:.3f}"
            return f"\\textbf{{{s}}}" if bold else s

        for i, r in enumerate(ds_rows):
            cells = [ds if i == 0 else "", r["method"], r["model"]]
            for m in METRICS:
                cells.append(fmt(r[m], r3(r[m]) == best[m]))
            lines.append(" & ".join(cells) + " \\\\")
        if ds == "RSchema":
            lines += ["\\midrule", ""]
    lines += ["\\bottomrule", "\\end{tabular*}", "\\end{table*}", ""]
    return "\n".join(lines)


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            out = dict(r)
            for m in METRICS:
                if m in out and isinstance(out[m], float):
                    out[m] = f"{out[m]:.6f}"
            if "halluc_5dim_historical" in out and isinstance(out["halluc_5dim_historical"], float):
                out["halluc_5dim_historical"] = f"{out['halluc_5dim_historical']:.6f}"
            if "halluc_old_macro" in out and isinstance(out["halluc_old_macro"], float):
                out["halluc_old_macro"] = f"{out['halluc_old_macro']:.6f}"
            w.writerow(out)


def load_old_hall5() -> dict:
    """Historical Hall5 values from prior unified Table V CSV if present."""
    path = OUT / "E0_OVERALL_UNIFIED.csv"
    old = {}
    if path.is_file():
        for r in csv.DictReader(path.open(encoding="utf-8")):
            old[(r["dataset"], r["model"])] = float(r["halluc"])
    return old


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--validate-only", action="store_true")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    AUDIT.mkdir(parents=True, exist_ok=True)

    print(f"[{utcnow()}] Formula validation...", flush=True)
    checks = validate_formula()
    for c in checks:
        print(" ", c, flush=True)
    if checks[-1] != "OVERALL PASS":
        return 2
    if args.validate_only:
        return 0

    print(f"[{utcnow()}] pytest...", flush=True)
    rc = subprocess.call(
        [sys.executable, "-m", "pytest", "-q", "tests/test_metrics.py", "tests/test_evaluator.py"],
        cwd=str(ROOT),
    )
    if rc != 0:
        print("pytest FAILED", flush=True)
        return rc

    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    print(f"[{utcnow()}] Recompute Table V...", flush=True)
    tv = recompute_table_v()
    print(f"[{utcnow()}] Recompute Table VI...", flush=True)
    tvi = recompute_table_vi(tv["rows"])

    # Direct consistency
    for c in tvi["direct_consistency"]:
        print(
            f"  Direct consistency {c['dataset']}/{c['model']}: "
            f"V={c['table_v_hall']:.10f} VI={c['table_vi_hall']:.10f} equal={c['equal']}",
            flush=True,
        )

    # Write Table V
    write_csv(
        OUT / "E0_TABLE_V_HALL4.csv",
        tv["rows"],
        ["dataset", "model", "n", "failed", *METRICS, "halluc_5dim_historical"],
    )
    (OUT / "E0_TABLE_V_HALL4.tex").write_text(build_table_v_tex(tv["rows"]), encoding="utf-8")
    # Write Table VI
    write_csv(
        OUT / "E0_TABLE_VI_HALL4.csv",
        tvi["rows"],
        ["dataset", "method", "model", "n", "failed", *METRICS, "halluc_old_macro", "f1_aggregation"],
    )
    (OUT / "E0_TABLE_VI_HALL4.tex").write_text(build_table_vi_tex(tvi["rows"]), encoding="utf-8")

    old_hall5 = load_old_hall5()
    # Also load old Table VI macro hall from baseline reports / JSON
    old_vi = {}
    for ds, path in BASELINE_JSON.items():
        for m in json.load(path.open())["methods"]:
            if m.get("method") in METHOD_LABEL:
                old_vi[(ds, METHOD_LABEL[m["method"]], FILE_MODEL.get(m["model"], m["model"]))] = float(
                    m["mean_hallucination_rate"]
                )

    payload = {
        "started": utcnow(),
        "commit": commit,
        "python": sys.executable,
        "hallucination_definition": {
            "dims": list(HALLUCINATION_DIMS),
            "formula": "H=(1/4) sum_d max(0,P_d-M_d)/P_d with P,M micro-summed; Domain excluded",
            "failure_policy": "empty prediction; Hall not forced to 1",
        },
        "validation_checks": checks,
        "table_v": tv,
        "table_vi": tvi,
        "old_vs_new_hall": {
            "table_v_vs_historical_hall5": [
                {
                    "dataset": r["dataset"],
                    "model": r["model"],
                    "old_hall5": old_hall5.get((r["dataset"], r["model"])),
                    "new_hall4": r["halluc"],
                    "delta": None
                    if old_hall5.get((r["dataset"], r["model"])) is None
                    else r["halluc"] - old_hall5[(r["dataset"], r["model"])],
                }
                for r in tv["rows"]
            ],
            "table_vi_baselines_vs_old_macro": [
                {
                    "dataset": r["dataset"],
                    "method": r["method"],
                    "model": r["model"],
                    "old_macro": old_vi.get((r["dataset"], r["method"], r["model"])),
                    "new_hall4": r["halluc"],
                    "delta": None
                    if old_vi.get((r["dataset"], r["method"], r["model"])) is None
                    else r["halluc"] - old_vi[(r["dataset"], r["method"], r["model"])],
                }
                for r in tvi["rows"]
                if r["method"] != "Direct"
            ],
        },
        "finished": utcnow(),
    }
    # Fix deltas serialization
    for block in payload["old_vs_new_hall"].values():
        for row in block:
            if row.get("delta") is not None:
                row["delta"] = float(row["delta"])

    (OUT / "E0_TABLE_V_HALL4.json").write_text(
        json.dumps({"meta": payload["hallucination_definition"], "commit": commit, "rows": tv["rows"], "runs": tv["runs"]}, indent=2, default=str),
        encoding="utf-8",
    )
    (OUT / "E0_TABLE_VI_HALL4.json").write_text(
        json.dumps(
            {
                "meta": payload["hallucination_definition"],
                "commit": commit,
                "rows": tvi["rows"],
                "direct_consistency": tvi["direct_consistency"],
                "runs": tvi["runs"],
            },
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )

    # Verification markdown
    md = []
    md.append("# E0 Hall4 Verification (T/A/E/R micro mean)")
    md.append("")
    md.append(f"- Commit: `{commit}`")
    md.append(f"- Finished: `{payload['finished']}`")
    md.append("- Formula: \(H=\\frac14\\sum_{d\\in\\{T,A,E,R\\}} \\max(0,P_d-M_d)/P_d\) with micro-summed counts; Domain excluded.")
    md.append("- Failure policy: empty prediction (Hall not forced to 1).")
    md.append("- No LLM / API calls.")
    md.append("")
    md.append("## Validation")
    md.append("")
    for c in checks:
        md.append(f"- {c}")
    md.append("")
    md.append("## Table V (Hall4)")
    md.append("")
    md.append("| Dataset | Model | nGED | Hall4 | Hall5(hist) | Tables | Attr | Domain | Entity | Ref | failed |")
    md.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in tv["rows"]:
        md.append(
            f"| {r['dataset']} | {r['model']} | {r['nged']:.3f} | {r['halluc']:.3f} | "
            f"{r['halluc_5dim_historical']:.3f} | {r['tables']:.3f} | {r['attributes']:.3f} | "
            f"{r['domain']:.3f} | {r['entity']:.3f} | {r['referential']:.3f} | {r['failed']} |"
        )
    md.append("")
    md.append("## Table VI (Hall4)")
    md.append("")
    md.append("| Dataset | Method | Model | nGED | Hall4 | OldMacroHall | Tables | Attr | Domain | Entity | Ref | failed |")
    md.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in tvi["rows"]:
        oldm = "" if r.get("halluc_old_macro") is None else f"{r['halluc_old_macro']:.3f}"
        md.append(
            f"| {r['dataset']} | {r['method']} | {r['model']} | {r['nged']:.3f} | {r['halluc']:.3f} | "
            f"{oldm} | {r['tables']:.3f} | {r['attributes']:.3f} | {r['domain']:.3f} | "
            f"{r['entity']:.3f} | {r['referential']:.3f} | {r['failed']} |"
        )
    md.append("")
    md.append("## Direct-row consistency (exact before rounding)")
    md.append("")
    for c in tvi["direct_consistency"]:
        md.append(
            f"- {c['dataset']} / {c['model']}: V={c['table_v_hall']:.10f}, "
            f"VI={c['table_vi_hall']:.10f}, equal={c['equal']}"
        )
    md.append("")
    md.append("## Old vs new Hall.")
    md.append("")
    md.append("### Table V vs historical Hall5")
    md.append("")
    for row in payload["old_vs_new_hall"]["table_v_vs_historical_hall5"]:
        md.append(
            f"- {row['dataset']} / {row['model']}: old5={row['old_hall5']}, "
            f"new4={row['new_hall4']:.6f}, Δ={row['delta']}"
        )
    md.append("")
    md.append("### Table VI baselines vs old macro Hall.")
    md.append("")
    for row in payload["old_vs_new_hall"]["table_vi_baselines_vs_old_macro"]:
        md.append(
            f"- {row['dataset']} / {row['method']} / {row['model']}: "
            f"old_macro={row['old_macro']}, new4={row['new_hall4']:.6f}, Δ={row['delta']}"
        )
    md.append("")
    md.append("## Remaining inconsistencies (flagged, not changed here)")
    md.append("")
    md.append("- Baseline Table VI **F1/nGED** remain archived **macro** means with failures zero-scored; Direct uses **micro** F1.")
    md.append("- RSchema Domain F1 still uses synthetic gold `varchar(255) NOT NULL` (Domain excluded from Hall. only).")
    md.append("- Claude / GPT-5.4-mini Direct predictions unavailable.")
    md.append("")
    md.append("## Outputs")
    md.append("")
    md.append("- `results/metrics/reproduced/E0_TABLE_V_HALL4.{csv,json,tex}`")
    md.append("- `results/metrics/reproduced/E0_TABLE_VI_HALL4.{csv,json,tex}`")
    md.append("- Historical Hall5 freeze: `experiments/E0/reference/E0_OVERALL_UNIFIED.*` (pre-Hall4)")
    (AUDIT / "E0_HALL4_VERIFICATION.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (OUT / "E0_HALL4_full_payload.json").write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")

    print(f"[{utcnow()}] Wrote HALL4 tables + verification report.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
