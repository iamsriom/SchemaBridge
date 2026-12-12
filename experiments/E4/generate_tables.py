#!/usr/bin/env python3
"""Generate E4 LaTeX tables from computed aggregate metrics (not hardcoded floats)."""
from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT / "results" / "metrics" / "reproduced" / "E4_AUDIT"
COMPUTED = AUDIT / "computed"
OUT = AUDIT / "latex"

DIM_ORDER_SPLIT = [
    ("MT Tables", "MT Tables"),
    ("MA Attributes", "MA Attributes"),
    ("MD Domain", "MD Domain"),
    ("ME Entity", "ME Entity"),
    ("MR Referential", "MR Referential"),
]
DIM_ORDER_REC = [d for d, _ in DIM_ORDER_SPLIT]


def _fmt_n(n: int) -> str:
    s = f"{n:,}"
    return s.replace(",", "{,}")


def load_split() -> dict:
    path = COMPUTED / "E4_SPLIT_COMPUTED.csv"
    if not path.is_file():
        raise FileNotFoundError(f"missing {path}; run recompute_from_audit_artifacts.py --write first")
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    out: dict[str, dict[str, dict]] = {}
    for r in rows:
        out.setdefault(r["dimension"], {})[r["group"]] = r
    return out


def load_recovery() -> dict:
    path = COMPUTED / "E4_RECOVERY_COMPUTED.csv"
    if not path.is_file():
        raise FileNotFoundError(f"missing {path}; run recompute_from_audit_artifacts.py --write first")
    return {r["dimension"]: r for r in csv.DictReader(path.open(encoding="utf-8"))}


def render_split(split: dict) -> str:
    lines = [
        "% Auto-generated from E4_AUDIT/computed/E4_SPLIT_COMPUTED.csv (AGGREGATE-ONLY)",
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\caption{\textbf{Inferable vs.\ non-inferable masked information (E4 Split).}",
        r"Empirical recalls from Direct GPT-4o-mini reconstruction, pooled across Enterprise-145, SchemaBench, and RSchema; gold counts in parentheses. Domain uses joint data-type and nullability matching per column. Aggregate-only reproduction from released audit counts.}",
        r"\label{tab:e4_split}",
        r"\begin{tabular}{lrr}",
        r"\toprule",
        r"\textbf{Masked dimension} & \textbf{Inferable recall (Gold $N$)} & \textbf{Non-inferable recall (Gold $N$)} \\",
        r"\midrule",
    ]
    missing = [dim for dim, _ in DIM_ORDER_SPLIT if dim not in split]
    if missing:
        raise KeyError(
            "E4_SPLIT_COMPUTED.csv missing dimensions required for LaTeX: "
            f"{missing}. Run recompute_from_audit_artifacts.py --write without --smoke."
        )
    for dim, label in DIM_ORDER_SPLIT:
        inf = split[dim]["inferable"]
        non = split[dim]["non_inferable"]
        lines.append(
            f"{label:15} & {float(inf['recall']):.3f} ({_fmt_n(int(float(inf['gold_n'])))}) "
            f"& {float(non['recall']):.3f} ({_fmt_n(int(float(non['gold_n'])))}) \\\\"
        )
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table*}", ""]
    return "\n".join(lines)


def render_recovery(rec: dict) -> str:
    lines = [
        "% Auto-generated from E4_AUDIT/computed/E4_RECOVERY_COMPUTED.csv (AGGREGATE-ONLY)",
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\caption{\textbf{Direct vs.\ round-trip recovery of inferable masked elements (E4 Recovery).}",
        r"Retention $=\mathrm{RT}/\mathrm{Direct}$ recomputed at full precision before 3\,d.p.\ rounding. Aggregate-only reproduction.}",
        r"\label{tab:e4_recovery}",
        r"\begin{tabular}{lrrrr}",
        r"\toprule",
        r"\textbf{Dimension} & \textbf{Gold $N$} & \textbf{Direct} & \textbf{RT} & \textbf{Retention} \\",
        r"\midrule",
    ]
    for dim in DIM_ORDER_REC:
        r = rec[dim]
        lines.append(
            f"{dim:14} & {_fmt_n(int(float(r['gold_n'])))} & {float(r['direct']):.3f} "
            f"& {float(r['rt']):.3f} & {float(r['retention']):.3f} \\\\"
        )
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table*}", ""]
    return "\n".join(lines)


def main() -> int:
    try:
        split = load_split()
        rec = load_recovery()
    except FileNotFoundError as e:
        print(f"BLOCKED: {e}", file=sys.stderr)
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "tab_e4_split_corrected.tex").write_text(render_split(split), encoding="utf-8")
    (OUT / "tab_e4_recovery_corrected.tex").write_text(render_recovery(rec), encoding="utf-8")
    print(f"Wrote LaTeX from computed metrics under {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
