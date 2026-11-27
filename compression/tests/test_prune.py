"""Pipeline-stage seam: pruning CLI (HF checkpoint dir in -> HF checkpoint dir out)."""

import json

import pytest
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, Qwen3Config, Qwen3ForCausalLM

from toolcall_slm import prune

QWEN3_TOKENIZER = "Qwen/Qwen3-4B"
TINY = dict(
    vocab_size=151936,  # real Qwen3 tokenizer, so calibration text tokenizes as in the real run
    hidden_size=64,
    intermediate_size=128,
    num_hidden_layers=4,
    num_attention_heads=4,
    num_key_value_heads=2,
    head_dim=16,
    tie_word_embeddings=True,
)


@pytest.fixture(scope="module")
def tokenizer():
    return AutoTokenizer.from_pretrained(QWEN3_TOKENIZER)


def _calib(path, n=8):
    rows = [
        {"prompt": f"<|im_start|>user\nTurn on the flashlight {i}<|im_end|>\n<|im_start|>assistant\n",
         "completion": '<tool_call>\n{"name": "turn_on_flashlight", "arguments": {}}\n</tool_call><|im_end|>'}
        for i in range(n)
    ]
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return path


def _save(model, tokenizer, path):
    model.save_pretrained(path)
    tokenizer.save_pretrained(path)
    return path


def _run(src, out, calib, layers, width):
    prune.main([str(src), str(out), "--num-layers", str(layers),
                "--intermediate-size", str(width), "--calib-data", str(calib),
                "--num-samples", "8", "--device", "cpu"])


def test_pruned_checkpoint_has_target_shape_and_loads_as_standard_qwen3(tmp_path, tokenizer):
    torch.manual_seed(0)
    src = _save(Qwen3ForCausalLM(Qwen3Config(**TINY)), tokenizer, tmp_path / "src")
    out = tmp_path / "out"

    _run(src, out, _calib(tmp_path / "calib.jsonl"), layers=3, width=96)

    model = AutoModelForCausalLM.from_pretrained(out)
    assert type(model) is Qwen3ForCausalLM
    assert model.config.num_hidden_layers == 3
    assert model.config.intermediate_size == 96
    assert (model.config.hidden_size, model.config.num_attention_heads,
            model.config.num_key_value_heads, model.config.vocab_size) == (64, 4, 2, 151936)
    expected = Qwen3ForCausalLM(Qwen3Config(**{**TINY, "num_hidden_layers": 3, "intermediate_size": 96}))
    assert model.num_parameters() == expected.num_parameters()
    logits = model(torch.tensor([[1, 2, 3, 4]])).logits
    assert logits.shape == (1, 4, 151936)
    assert torch.isfinite(logits).all()
    AutoTokenizer.from_pretrained(out)  # tokenizer travels with the checkpoint


def test_pruning_drops_the_no_op_layer_and_dead_channels_without_changing_outputs(tmp_path, tokenizer):
    torch.manual_seed(0)
    model = Qwen3ForCausalLM(Qwen3Config(**TINY))
    with torch.no_grad():
        noop = model.model.layers[1]  # residual-only layer: output == input, so 1 - cos == 0
        noop.self_attn.o_proj.weight.zero_()
        noop.mlp.down_proj.weight.zero_()
        for layer in model.model.layers:  # 32 of 128 channels (0, 4, 8, ...) never activate
            layer.mlp.up_proj.weight[0::4].zero_()
    src = _save(model, tokenizer, tmp_path / "src")
    out = tmp_path / "out"

    _run(src, out, _calib(tmp_path / "calib.jsonl"), layers=3, width=96)

    report = json.loads((out / "prune_report.json").read_text())
    assert report["removed_layers"] == [1]
    assert len(report["layer_importance"]["values"]) == 4
    ids = tokenizer("Turn off the flashlight please", return_tensors="pt").input_ids
    pruned = AutoModelForCausalLM.from_pretrained(out)
    torch.testing.assert_close(pruned(ids).logits, model(ids).logits, rtol=1e-4, atol=1e-4)
