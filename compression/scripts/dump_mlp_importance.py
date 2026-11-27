"""Recompute the per-channel MLP importance of past Pruning Rounds for plotting.

`prune_report.json` keeps only each layer's kept_mass_fraction. This reruns `prune.importance`
on each report's source model with the report's calibration settings and writes
`runs/<name>.mlp_importance.npz`: `importance` (layers x intermediate_size, original layer
order) and `cutoff` (the smallest kept channel's importance per layer). The recomputed
kept_mass_fraction is checked against the report.

Usage: uv run python scripts/dump_mlp_importance.py runs/r1-pruned.prune_report.json [...]
"""

import json
import sys
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from toolcall_slm.prune import importance, load_calibration


def dump(report_path):
    report_path = Path(report_path)
    rep = json.loads(report_path.read_text())
    cal = rep["calibration"]
    width = rep["shape_after"]["intermediate_size"]
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = AutoModelForCausalLM.from_pretrained(rep["src"], dtype="auto").to(device).eval()
    tokenizer = AutoTokenizer.from_pretrained(rep["src"])
    texts = load_calibration(cal["data"], cal["num_samples"], cal["seed"])
    _, mlp_imp, _ = importance(model, tokenizer, texts, cal["max_length"], device)

    imp = torch.stack(mlp_imp)
    top = imp.topk(width, dim=1).values
    cutoff = top[:, -1]
    kept_mass = top.sum(1) / imp.sum(1)
    for i, v in rep["mlp_importance"]["kept_mass_fraction"].items():
        assert abs(kept_mass[int(i)].item() - v) < 1e-3, (i, kept_mass[int(i)].item(), v)

    out = report_path.with_name(report_path.name.replace(".prune_report.json", ".mlp_importance.npz"))
    np.savez_compressed(out, importance=imp.float().numpy(), cutoff=cutoff.float().numpy())
    print(out)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        dump(p)
