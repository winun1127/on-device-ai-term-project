"""Fake-quant seam: our quantize-dequantize must give the converter's weights exactly.

Reference = ai-edge-quantizer, the library `litert-torch export_hf --quantization_recipe=...` calls.
Fast tests feed single tensors through its min-max algorithm; the slow test exports a tiny Qwen3 with
both recipes and compares every quantized constant in the .tflite with our fake-quant of the HF weights.
"""

import copy
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest
import torch
from transformers import AutoTokenizer, Qwen3Config, Qwen3ForCausalLM

from toolcall_slm.fake_quant import RECIPES, enable_qat, fake_quantize_model, quantize_dequantize

aeq = pytest.importorskip("ai_edge_quantizer")
from ai_edge_quantizer import qtyping, recipe  # noqa: E402
from ai_edge_quantizer.algorithms.uniform_quantize import naive_min_max_quantize, uniform_quantize_tensor  # noqa: E402

BIN = sys.executable.rsplit("/", 1)[0]
OPS = [qtyping.TFLOperationName.FULLY_CONNECTED, qtyping.TFLOperationName.EMBEDDING_LOOKUP]


def _reference(w: np.ndarray, recipe_name: str, op) -> np.ndarray:
    [entry] = getattr(recipe, recipe_name)()
    cfg = qtyping.OpQuantizationConfig.from_dict(entry["op_config"])
    params = naive_min_max_quantize.get_tensor_quant_params(
        SimpleNamespace(op_name=op, op_quant_config=cfg), cfg.weight_tensor_config, tensor_content=w)
    return uniform_quantize_tensor.uniform_dequantize(params.quantized_data, params).astype(np.float32)


def _awkward_weight() -> torch.Tensor:
    g = torch.Generator().manual_seed(0)
    w = torch.randn(48, 128, generator=g) * 0.02
    w[3] = 0.0                          # all-zero row / blocks
    w[5, 7] = 1.5                       # outlier inside one block
    w[9, 32:64] = torch.linspace(-1, 1, 32)
    # exact rounding ties for int4 block 0 of row 11: absmax 7 -> scale 1, values k + 0.5
    w[11, :32] = torch.tensor([7.0, -7.0] + [((i % 13) - 6) + 0.5 for i in range(30)])
    w[12] *= 1e-6                       # tiny scales
    return w


@pytest.mark.parametrize("recipe_name", sorted(RECIPES))
@pytest.mark.parametrize("op", OPS, ids=lambda o: o.name)
def test_quantize_dequantize_matches_the_converter_quantizer(recipe_name, op):
    w = _awkward_weight()
    ours = quantize_dequantize(w, recipe_name)
    expected = torch.from_numpy(_reference(w.numpy(), recipe_name, op))
    assert ours.dtype == torch.float32
    assert torch.equal(ours, expected)


@pytest.mark.parametrize("recipe_name", sorted(RECIPES))
def test_quantize_dequantize_of_bf16_weights_matches_the_converter_on_their_fp32_values(recipe_name):
    w = _awkward_weight().to(torch.bfloat16)
    expected = torch.from_numpy(_reference(w.float().numpy(), recipe_name, OPS[0]))
    assert torch.equal(quantize_dequantize(w, recipe_name).float(), expected.to(torch.bfloat16).float())


def test_int4_block32_uses_at_most_16_levels_per_block_of_32_inputs():
    w = torch.randn(4, 64)
    q = quantize_dequantize(w, "dynamic_wi4b32_afp32")
    for block in q.reshape(4, 2, 32).flatten(0, 1):
        assert block.unique().numel() <= 16


TINY = dict(vocab_size=151936, hidden_size=64, intermediate_size=128, num_hidden_layers=2,
            num_attention_heads=4, num_key_value_heads=2, head_dim=16, tie_word_embeddings=True)


def _tiny(seed=0):
    torch.manual_seed(seed)
    return Qwen3ForCausalLM(Qwen3Config(**{**TINY, "vocab_size": 1000}))


def test_fake_quantize_model_rounds_every_linear_and_the_embedding_and_nothing_else():
    model = _tiny()
    before = {k: v.clone() for k, v in model.state_dict().items()}
    fake_quantize_model(model, "dynamic_wi4b32_afp32")
    after = model.state_dict()
    for name, w in before.items():
        if name.endswith("proj.weight") or name == "model.embed_tokens.weight" or name == "lm_head.weight":
            assert torch.equal(after[name], quantize_dequantize(w, "dynamic_wi4b32_afp32")), name
        else:
            assert torch.equal(after[name], w), name  # norms stay float
    assert model.lm_head.weight is model.model.embed_tokens.weight


def test_enable_qat_forwards_with_fake_quantized_weights_and_trains_the_latent_ones():
    model = _tiny()
    reference = copy.deepcopy(model)
    fake_quantize_model(reference, "dynamic_wi4b32_afp32")
    enable_qat(model, "dynamic_wi4b32_afp32")
    ids = torch.tensor([[1, 2, 3, 4, 5]])
    logits = model(ids).logits
    assert torch.allclose(logits, reference(ids).logits, atol=1e-5)
    name = "model.layers.0.mlp.up_proj.weight"
    assert not torch.equal(model.state_dict()[name], reference.state_dict()[name])  # state dict stays latent
    logits.sum().backward()
    assert model.model.layers[0].mlp.up_proj.weight.grad.abs().sum() > 0
    assert model.model.embed_tokens.weight.grad.abs().sum() > 0  # STE: gradient reaches the latent weights


# ---------- slow: against the real converter output ----------

def _int4_unpack(raw: np.ndarray, shape) -> np.ndarray:
    b = raw.astype(np.uint8)
    nib = np.stack([b & 0x0F, b >> 4], axis=-1).reshape(-1)[: int(np.prod(shape))].astype(np.int8)
    return np.where(nib > 7, nib - 16, nib).reshape(shape)


def _dequantized_constants(tflite_path) -> list[np.ndarray]:
    """Every distinct quantized weight constant in the model, dequantized with its stored scales."""
    from ai_edge_litert import schema_py_generated as s
    from ai_edge_quantizer.utils import tfl_flatbuffer_utils as fu

    model = fu.read_model(tflite_path)
    out, seen = [], set()
    for g in model.subgraphs:
        for t in g.tensors:
            if t.type not in (s.TensorType.INT4, s.TensorType.INT8) or t.buffer in seen:
                continue
            raw = model.buffers[t.buffer].data
            if raw is None:
                continue
            seen.add(t.buffer)
            shape = tuple(t.shape)
            q = t.quantization
            if t.type == s.TensorType.INT4:
                vals = _int4_unpack(np.asarray(raw), shape).astype(np.float32)
                details = q.details
                scale_t = g.tensors[details.scales]
                scales = np.frombuffer(bytes(model.buffers[scale_t.buffer].data), np.float16).reshape(scale_t.shape)
                out.append(vals * np.repeat(scales.astype(np.float32), details.blockSize, axis=1))
            else:
                vals = np.frombuffer(bytes(raw), np.int8).reshape(shape).astype(np.float32)
                assert q.quantizedDimension == 0 and not np.any(q.zeroPoint)
                out.append(vals * np.asarray(q.scale, np.float32)[:, None])
    return out


@pytest.fixture(scope="module")
def tiny_export_dir(tmp_path_factory):
    root = tmp_path_factory.mktemp("fq")
    torch.manual_seed(0)
    model = Qwen3ForCausalLM(Qwen3Config(**TINY)).to(torch.bfloat16)  # bf16 like our checkpoints
    model.save_pretrained(root / "src")
    AutoTokenizer.from_pretrained("Qwen/Qwen3-4B").save_pretrained(root / "src")
    return root


@pytest.mark.slow
@pytest.mark.parametrize("recipe_name", sorted(RECIPES))
def test_fake_quant_reproduces_every_weight_of_the_exported_tflite(tiny_export_dir, recipe_name):
    out = tiny_export_dir / recipe_name
    subprocess.run(
        [f"{BIN}/litert-torch", "export_hf", str(tiny_export_dir / "src"), str(out),
         f"--quantization_recipe={recipe_name}", "--prefill_lengths=32", "--cache_length=128",
         "--keep_temporary_files=True"],
        check=True,
    )
    exported = _dequantized_constants(out / "model_quantized.tflite")

    model = Qwen3ForCausalLM.from_pretrained(tiny_export_dir / "src", dtype=torch.float32)
    weights = {k: v for k, v in model.state_dict().items() if v.ndim == 2}
    expected = {k: quantize_dequantize(v, recipe_name).numpy() for k, v in weights.items()}
    unmatched = [i for i, e in enumerate(exported)
                 if not any(x.shape == e.shape and np.array_equal(x, e) for x in expected.values())]
    missing = [k for k, x in expected.items()
               if not any(x.shape == e.shape and np.array_equal(x, e) for e in exported)]
    assert not unmatched, f"{len(unmatched)} exported tensors differ from our fake-quant"
    assert not missing, f"weights not quantized like ours by the converter: {missing}"
    # 2 layers x 7 linears + the tied embedding/lm_head table
    assert len(exported) >= 2 * 7 + 1
