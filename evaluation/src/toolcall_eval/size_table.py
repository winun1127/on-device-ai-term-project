"""Size-vs-accuracy table: one row per variant (base, tuned-base, rN-pruned, rN-kd, rN-qat, exports) from
committed result files.

Params and shapes come from `compression/runs/rN-pruned.prune_report.json`. The base and the tuned base share
the unpruned architecture, so their params are round 1's `params_before`. A QAT rerun of round N's KD
(`compression/runs/rN-qat.train_record.json`) shares round N's shape. Each `.litertlm` export
(`compression/runs/<variant>.export_record.json`) copies its source variant's row and adds the converter
recipe (`quant`) and file size (`litertlm_bytes`); both are empty for the unquantized bf16 variants.
"""

import argparse
import csv
import json
from pathlib import Path

SETS = ["mobile_actions", "demo_test", "bfcl_simple", "bfcl_multiple"]
COLUMNS = ["variant", "round", "stage", "num_layers", "mlp_width", "params", "params_ratio", *SETS,
           "quant", "litertlm_bytes"]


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
        if (runs_dir / f"r{i}-qat.train_record.json").exists():
            entries.append((f"r{i}-qat", i, "qat", rep["shape_after"], rep["params_after"]))
    rows = [
        {
            "variant": variant,
            "round": rnd,
            "stage": stage,
            "num_layers": shp["num_hidden_layers"],
            "mlp_width": shp["intermediate_size"],
            "params": params,
            "params_ratio": round(params / full_params, 4),
            **_accuracies(results_dir, variant),
            "quant": "",
            "litertlm_bytes": "",
        }
        for variant, rnd, stage, shp, params in entries
    ]
    by_variant = {r["variant"]: r for r in rows}
    for p in sorted(runs_dir.glob("*.export_record.json")):
        rec = json.loads(p.read_text())
        rows.append(by_variant[rec["src"]] | {
            "variant": rec["variant"], **_accuracies(results_dir, rec["variant"]),
            "quant": rec["recipe"], "litertlm_bytes": rec["litertlm_bytes"],
        })
    return rows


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
