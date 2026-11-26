"""Naively shrink a Qwen3 checkpoint (no importance scores).

Keeps the first `intermediate_size` MLP channels in every layer and drops a
contiguous block of layers just before the last one. The output is a standard
Qwen3 checkpoint: only scalar `intermediate_size` and `num_hidden_layers` change.
Used to check that a pruned Qwen3 shape converts to `.litertlm` (ticket 01).

  python truncate_qwen3.py SRC_DIR OUT_DIR --num-layers 27 --intermediate-size 4864
"""

import argparse
import shutil
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM

COPY_FILES = (
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.json",
    "merges.txt",
    "special_tokens_map.json",
    "added_tokens.json",
    "chat_template.jinja",
    "generation_config.json",
)


def kept_layers(total: int, keep: int) -> list[int]:
    return list(range(keep - 1)) + [total - 1]


@torch.no_grad()
def truncate(src: str, out: str, num_layers: int, intermediate_size: int) -> None:
    model = AutoModelForCausalLM.from_pretrained(src, dtype="auto")
    cfg = model.config
    assert num_layers <= cfg.num_hidden_layers
    assert intermediate_size <= cfg.intermediate_size

    layers = model.model.layers
    model.model.layers = torch.nn.ModuleList(
        layers[i] for i in kept_layers(cfg.num_hidden_layers, num_layers)
    )
    for idx, layer in enumerate(model.model.layers):
        layer.self_attn.layer_idx = idx
        mlp = layer.mlp
        for name in ("gate_proj", "up_proj"):
            lin = getattr(mlp, name)
            lin.weight = torch.nn.Parameter(lin.weight[:intermediate_size].clone())
            lin.out_features = intermediate_size
        mlp.down_proj.weight = torch.nn.Parameter(
            mlp.down_proj.weight[:, :intermediate_size].clone()
        )
        mlp.down_proj.in_features = intermediate_size
        mlp.intermediate_size = intermediate_size

    cfg.num_hidden_layers = num_layers
    cfg.intermediate_size = intermediate_size
    if getattr(cfg, "layer_types", None) is not None:
        cfg.layer_types = cfg.layer_types[:num_layers]
    if getattr(cfg, "max_window_layers", None) is not None:
        cfg.max_window_layers = min(cfg.max_window_layers, num_layers)

    model.save_pretrained(out)
    for name in COPY_FILES:
        if (Path(src) / name).exists():
            shutil.copy(Path(src) / name, Path(out) / name)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("src")
    p.add_argument("out")
    p.add_argument("--num-layers", type=int, required=True)
    p.add_argument("--intermediate-size", type=int, required=True)
    a = p.parse_args(argv)
    truncate(a.src, a.out, a.num_layers, a.intermediate_size)


if __name__ == "__main__":
    main()
