"""Pruning CLI: one Pruning Round's pruning step (HF checkpoint dir in -> dir out).

Importance is recomputed on the given model from calibration samples:
- MLP channel: mean |act(gate(x)) * up(x)| (the down_proj input) over calibration tokens.
  Every layer keeps its own top `--intermediate-size` channels, so all layers share one width.
- Layer: mean over tokens of 1 - cos(layer input, layer output). Lowest layers are removed.

The output is a standard Qwen3 checkpoint (only scalar `intermediate_size` and
`num_hidden_layers` change) plus `prune_report.json` with the importance values.

  uv run python -m toolcall_slm.prune SRC OUT --num-layers 33 --intermediate-size 8128 \
      --calib-data data/synthetic/train.jsonl
"""

import argparse
import json
import random
import shutil
import time
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer


def load_calibration(path, num_samples, seed):
    rows = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    random.Random(seed).shuffle(rows)
    return [r["prompt"] + r["completion"] for r in rows[:num_samples]]


@torch.no_grad()
def importance(model, tokenizer, texts, max_length, device):
    layers = model.model.layers
    n = len(layers)
    layer_sum = torch.zeros(n, dtype=torch.float64)
    mlp_sum = [torch.zeros(layer.mlp.down_proj.in_features, dtype=torch.float64) for layer in layers]
    tokens = 0
    hooks = []

    def layer_hook(i):
        def hook(module, args, kwargs, output):
            x = args[0] if args else kwargs["hidden_states"]
            y = output[0] if isinstance(output, tuple) else output
            cos = torch.nn.functional.cosine_similarity(x.float(), y.float(), dim=-1)
            layer_sum[i] += (1 - cos).sum().double().cpu()
        return hook

    def mlp_hook(i):
        def hook(module, args):
            mlp_sum[i] += args[0].float().abs().sum(dim=(0, 1)).double().cpu()
        return hook

    for i, layer in enumerate(layers):
        hooks.append(layer.register_forward_hook(layer_hook(i), with_kwargs=True))
        hooks.append(layer.mlp.down_proj.register_forward_pre_hook(mlp_hook(i)))
    try:
        for text in texts:
            ids = tokenizer(text, return_tensors="pt", truncation=True,
                            max_length=max_length).input_ids.to(device)
            model(input_ids=ids, use_cache=False)
            tokens += ids.numel()
    finally:
        for h in hooks:
            h.remove()
    return (layer_sum / tokens).tolist(), [s / tokens for s in mlp_sum], tokens


def _slice_linear(lin, rows=None, cols=None):
    w = lin.weight
    if rows is not None:
        w = w[rows]
        lin.out_features = len(rows)
    if cols is not None:
        w = w[:, cols]
        lin.in_features = len(cols)
    lin.weight = torch.nn.Parameter(w.contiguous().clone())


@torch.no_grad()
def prune(src, out, num_layers, intermediate_size, calib_data, num_samples=128,
          max_length=2048, seed=0, device=None):
    start = time.time()
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    model = AutoModelForCausalLM.from_pretrained(src, dtype="auto").to(device).eval()
    tokenizer = AutoTokenizer.from_pretrained(src)
    cfg = model.config
    assert num_layers <= cfg.num_hidden_layers
    assert intermediate_size <= cfg.intermediate_size
    params_before = model.num_parameters()
    shape_before = {"num_hidden_layers": cfg.num_hidden_layers, "intermediate_size": cfg.intermediate_size}

    texts = load_calibration(calib_data, num_samples, seed)
    layer_imp, mlp_imp, tokens = importance(model, tokenizer, texts, max_length, device)

    order = sorted(range(cfg.num_hidden_layers), key=lambda i: layer_imp[i])
    removed = sorted(order[: cfg.num_hidden_layers - num_layers])
    kept = [i for i in range(cfg.num_hidden_layers) if i not in removed]

    mlp_kept_mass = {}
    new_layers = []
    for new_idx, i in enumerate(kept):
        layer = model.model.layers[i]
        layer.self_attn.layer_idx = new_idx
        channels = torch.topk(mlp_imp[i], intermediate_size).indices.sort().values
        mlp_kept_mass[i] = float(mlp_imp[i][channels].sum() / mlp_imp[i].sum())
        idx = channels.to(layer.mlp.down_proj.weight.device)
        _slice_linear(layer.mlp.gate_proj, rows=idx)
        _slice_linear(layer.mlp.up_proj, rows=idx)
        _slice_linear(layer.mlp.down_proj, cols=idx)
        layer.mlp.intermediate_size = intermediate_size
        new_layers.append(layer)
    model.model.layers = torch.nn.ModuleList(new_layers)

    cfg.num_hidden_layers = num_layers
    cfg.intermediate_size = intermediate_size
    if getattr(cfg, "layer_types", None) is not None:
        cfg.layer_types = [cfg.layer_types[i] for i in kept]
    if getattr(cfg, "max_window_layers", None) is not None:
        cfg.max_window_layers = min(cfg.max_window_layers, num_layers)

    out = Path(out)
    model.save_pretrained(out)
    tokenizer.save_pretrained(out)
    if (Path(src) / "generation_config.json").exists() and not (out / "generation_config.json").exists():
        shutil.copy(Path(src) / "generation_config.json", out / "generation_config.json")

    report = {
        "src": str(src),
        "shape_before": shape_before,
        "shape_after": {"num_hidden_layers": num_layers, "intermediate_size": intermediate_size},
        "params_before": params_before,
        "params_after": model.num_parameters(),
        "layer_importance": {"metric": "mean_token(1 - cos(layer_in, layer_out))",
                             "values": layer_imp},
        "removed_layers": removed,
        "kept_layers": kept,
        "mlp_importance": {"metric": "mean_token(|act(gate(x)) * up(x)|) per channel",
                           "kept_mass_fraction": mlp_kept_mass},
        "calibration": {"data": str(calib_data), "num_samples": len(texts), "tokens": tokens,
                        "max_length": max_length, "seed": seed},
        "device": device,
        "runtime_sec": round(time.time() - start, 1),
    }
    (out / "prune_report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("src")
    p.add_argument("out")
    p.add_argument("--num-layers", type=int, required=True)
    p.add_argument("--intermediate-size", type=int, required=True)
    p.add_argument("--calib-data", required=True, help="jsonl rows with prompt + completion")
    p.add_argument("--num-samples", type=int, default=128)
    p.add_argument("--max-length", type=int, default=2048)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--device", default=None)
    a = p.parse_args(argv)
    report = prune(a.src, a.out, a.num_layers, a.intermediate_size, a.calib_data,
                   a.num_samples, a.max_length, a.seed, a.device)
    print(json.dumps({k: report[k] for k in ("params_before", "params_after", "removed_layers")}))


if __name__ == "__main__":
    main()
