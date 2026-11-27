"""Fake-quant (quantize-dequantize) that reproduces the LiteRT-LM converter's weight quantization.

`litert-torch export_hf --quantization_recipe=R` (litert-torch 0.10.0) quantizes the exported .tflite with
ai-edge-quantizer 0.10.1. For the two recipes we use, it does, per weight of every FULLY_CONNECTED and
EMBEDDING_LOOKUP op (all nn.Linear weights plus the token embedding, which the tied lm_head shares):

- dynamic_wi8_afp32:    int8, symmetric, per output channel (row), narrow range [-127, 127],
                        scale = max|w| / 127 in fp32.
- dynamic_wi4b32_afp32: int4, symmetric, blocks of 32 along the input dim, full range [-8, 7],
                        scale = max|w| / 7 rounded to bf16 then stored as fp16.

Both: max|w| is floored at 1e-9, q = round-half-to-even(w / scale), dequantized value = q * scale (fp32).
Norm weights are not quantized. Verified bit-exact against the converter in tests/test_fake_quant.py.

The math runs in fp32 and the result is cast back to the weight's dtype.
"""

from __future__ import annotations

import types

import torch
import torch.nn.functional as F
from torch import nn

# recipe name -> (num_bits, block_size along the input dim; 0 = per output channel)
RECIPES: dict[str, tuple[int, int]] = {
    "dynamic_wi8_afp32": (8, 0),
    "dynamic_wi4b32_afp32": (4, 32),
}


def quantize_dequantize(w: torch.Tensor, recipe: str) -> torch.Tensor:
    num_bits, block = RECIPES[recipe]
    x = w.detach().float()
    rows, cols = x.shape
    if block:
        x = x.reshape(rows, cols // block, block)
    qmax = 2 ** (num_bits - 1) - 1
    qmin = -qmax if num_bits >= 8 else -qmax - 1  # narrow range only for >= 8 bits
    bound = x.abs().amax(dim=-1, keepdim=True).clamp_min(1e-9)
    scale = bound / qmax
    if block:
        scale = scale.to(torch.bfloat16).to(torch.float16).to(torch.float32)
    q = torch.round(x / scale).clamp_(qmin, qmax)
    # A block with max|w| below ~4e-7 gets an fp16 scale of 0; the converter then dequantizes it to 0.
    out = torch.where(scale == 0, 0.0, q * scale)
    return out.reshape(rows, cols).to(w.dtype)


def _quantized_modules(model: nn.Module):
    return [m for m in model.modules() if isinstance(m, (nn.Linear, nn.Embedding))]


@torch.no_grad()
def fake_quantize_model(model: nn.Module, recipe: str) -> None:
    """Replace every converter-quantized weight by its quantize-dequantize, in place (for evaluation)."""
    done = set()
    for m in _quantized_modules(model):
        if id(m.weight) not in done:  # tied embedding / lm_head: once
            done.add(id(m.weight))
            m.weight.copy_(quantize_dequantize(m.weight, recipe))


def _ste(w: torch.Tensor, recipe: str) -> torch.Tensor:
    """Forward: quantize-dequantize. Backward: identity (straight-through estimator)."""
    return w + (quantize_dequantize(w, recipe) - w).detach()


def enable_qat(model: nn.Module, recipe: str) -> None:
    """QAT: from now on every forward uses fake-quantized weights (STE). The latent fp weights are trained
    and saved; the converter does the real rounding at export.

    Patches the forward of each Linear / Embedding instance, so it works with FSDP2 (weights are unsharded
    when the module runs) and leaves the state dict untouched.
    """
    for m in _quantized_modules(model):
        if isinstance(m, nn.Linear):
            m.forward = types.MethodType(lambda self, x: F.linear(x, _ste(self.weight, recipe), self.bias), m)
        else:
            m.forward = types.MethodType(
                lambda self, ids: F.embedding(ids, _ste(self.weight, recipe), self.padding_idx, self.max_norm,
                                              self.norm_type, self.scale_grad_by_freq, self.sparse), m)
