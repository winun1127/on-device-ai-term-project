"""Size-vs-accuracy table: one row per variant (base, tuned-base, rN-pruned, rN-kd) from committed result files.

Params and shapes come from `compression/runs/rN-pruned.prune_report.json`. The base and the tuned base share
the unpruned architecture, so their params are round 1's `params_before`.
"""

import argparse
import csv
import json
from pathlib import Path

SETS = ["mobile_actions", "demo_test", "bfcl_simple", "bfcl_multiple"]
COLUMNS = ["variant", "round", "stage", "num_layers", "mlp_width", "params", "params_ratio", *SETS]


def _accuracies(results_dir: Path, variant: str) -> dict:
    return {s: json.loads((results_dir / variant / f"{s}.json").read_text())["accuracy"] for s in SETS}


def build_size_table(results_dir: Path, runs_dir: Path) -> list[dict]:
    reports = []
    n = 1
    while (p := runs_dir / f"r{n}-pruned.prune_report.json").exists():
        reports.append(json.loads(p.read_text()))
        n += 1
    full = reports[0]
    full_params = full["params_before"]
    shape = full["shape_before"]
    entries = [("base", 0, "base", shape, full_params), ("tuned-base", 0, "sft", shape, full_params)]
    for i, rep in enumerate(reports, start=1):
        for stage in ("pruned", "kd"):
            entries.append((f"r{i}-{stage}", i, stage, rep["shape_after"], rep["params_after"]))
    return [
        {
            "variant": variant,
            "round": rnd,
            "stage": stage,
            "num_layers": shp["num_hidden_layers"],
            "mlp_width": shp["intermediate_size"],
            "params": params,
            "params_ratio": round(params / full_params, 4),
            **_accuracies(results_dir, variant),
        }
        for variant, rnd, stage, shp, params in entries
    ]


def main(argv=None):
    root = Path(__file__).resolve().parents[3]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results-dir", type=Path, default=root / "evaluation" / "results")
    ap.add_argument("--runs-dir", type=Path, default=root / "compression" / "runs")
    ap.add_argument("--out", type=Path, default=root / "evaluation" / "results" / "size_vs_accuracy.csv")
    args = ap.parse_args(argv)
    rows = build_size_table(args.results_dir, args.runs_dir)
    with args.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows -> {args.out}")
