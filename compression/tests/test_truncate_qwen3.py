"""Pipeline-stage seam: HF checkpoint dir in -> HF checkpoint dir out."""

import subprocess
import sys
from pathlib import Path

import pytest
import torch
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    Qwen3Config,
    Qwen3ForCausalLM,
)

import truncate_qwen3

TINY = dict(
    vocab_size=1000,
    hidden_size=64,
    intermediate_size=128,
    num_hidden_layers=4,
    num_attention_heads=4,
    num_key_value_heads=2,
    head_dim=16,
    tie_word_embeddings=True,
)
QWEN3_TOKENIZER = "Qwen/Qwen3-4B"
BIN = Path(sys.executable).parent


def _tiny_qwen3(path, **overrides):
    torch.manual_seed(0)
    Qwen3ForCausalLM(Qwen3Config(**{**TINY, **overrides})).save_pretrained(path)
    return path


def test_truncated_checkpoint_loads_with_standard_qwen3_config_and_runs(tmp_path):
    src = _tiny_qwen3(tmp_path / "src")
    out = tmp_path / "out"

    truncate_qwen3.main(
        [str(src), str(out), "--num-layers", "3", "--intermediate-size", "96"]
    )

    model = AutoModelForCausalLM.from_pretrained(out)
    assert type(model) is Qwen3ForCausalLM
    assert model.config.num_hidden_layers == 3
    assert model.config.intermediate_size == 96
    assert model.config.hidden_size == 64
    assert model.config.num_attention_heads == 4
    assert model.config.num_key_value_heads == 2
    expected = Qwen3ForCausalLM(Qwen3Config(**{**TINY, "num_hidden_layers": 3,
                                               "intermediate_size": 96}))
    assert model.num_parameters() == expected.num_parameters()

    logits = model(torch.tensor([[1, 2, 3, 4]])).logits
    assert logits.shape == (1, 4, 1000)
    assert torch.isfinite(logits).all()


@pytest.mark.slow
def test_truncated_checkpoint_exports_to_int4_litertlm_with_qwen3_handler(tmp_path):
    src = _tiny_qwen3(tmp_path / "src", vocab_size=151936)
    AutoTokenizer.from_pretrained(QWEN3_TOKENIZER).save_pretrained(src)
    pruned = tmp_path / "pruned"
    truncate_qwen3.main(
        [str(src), str(pruned), "--num-layers", "3", "--intermediate-size", "96"]
    )

    out = tmp_path / "export"
    subprocess.run(
        [str(BIN / "litert-torch"), "export_hf", str(pruned), str(out),
         "--quantization_recipe=dynamic_wi4b32_afp32",
         "--prefill_lengths=32", "--cache_length=128"],
        check=True,
    )

    [litertlm] = out.glob("*.litertlm")
    peek = subprocess.run(
        [str(BIN / "litert-lm-peek"), "--litertlm_file", str(litertlm)],
        check=True, capture_output=True, text=True,
    ).stdout
    assert "qwen3" in peek
    assert "<tool_call>" in peek
