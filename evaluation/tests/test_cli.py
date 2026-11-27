"""End to end through the CLI with a tiny random Qwen3 on CPU (real Qwen3-4B tokenizer)."""

import json

import pytest
import torch
from transformers import AutoTokenizer, Qwen3Config, Qwen3ForCausalLM

from toolcall_eval import model as model_module
from toolcall_eval.cli import main

BASE = "Qwen/Qwen3-4B"
BASE_REVISION = "1cfa9a7208912126459214e8b04321603b3df60c"


@pytest.fixture(scope="module")
def tiny_model(tmp_path_factory):
    path = tmp_path_factory.mktemp("tiny-qwen3")
    tokenizer = AutoTokenizer.from_pretrained(BASE, revision=BASE_REVISION)
    config = Qwen3Config(
        vocab_size=len(tokenizer),
        hidden_size=32,
        intermediate_size=64,
        num_hidden_layers=2,
        num_attention_heads=4,
        num_key_value_heads=2,
        head_dim=8,
        tie_word_embeddings=True,
    )
    torch.manual_seed(0)
    Qwen3ForCausalLM(config).save_pretrained(path)
    tokenizer.save_pretrained(path)
    return path


def run_cli(tiny_model, out_dir, *extra):
    main(
        [
            "--variant", "tiny",
            "--model", str(tiny_model),
            "--set", "demo_test",
            "--set", "bfcl_multiple",
            "--limit", "3",
            "--max-new-tokens", "4",
            "--batch-size", "2",
            "--device", "cpu",
            "--out-dir", str(out_dir),
            *extra,
        ]
    )  # fmt: skip


def test_cli_writes_one_result_file_per_eval_set(tiny_model, tmp_path):
    run_cli(tiny_model, tmp_path)

    for eval_set in ["demo_test", "bfcl_multiple"]:
        result = json.loads((tmp_path / "tiny" / f"{eval_set}.json").read_text())
        assert result["variant"] == "tiny"
        assert result["eval_set"] == eval_set
        assert result["n"] == 3
        assert 0.0 <= result["accuracy"] <= 1.0
        assert {"per_function", "per_num_calls", "model", "generation", "versions", "runtime_sec"} <= result.keys()
        assert result["generation"]["greedy"] is True
        assert result["fake_quant"] is None
        predictions = (tmp_path / "tiny" / f"{eval_set}.predictions.jsonl").read_text().splitlines()
        assert len(predictions) == 3
    bfcl = json.loads((tmp_path / "tiny" / "bfcl_multiple.json").read_text())
    assert bfcl["versions"]["bfcl_eval"] == "2026.3.23"


def test_cli_applies_a_registered_fake_quant_scheme(tiny_model, tmp_path, monkeypatch):
    applied = []
    monkeypatch.setitem(model_module.FAKE_QUANT, "test-scheme", lambda m: applied.append(type(m).__name__))

    run_cli(tiny_model, tmp_path, "--fake-quant", "test-scheme")

    assert applied == ["Qwen3ForCausalLM"]
    result = json.loads((tmp_path / "tiny" / "demo_test.json").read_text())
    assert result["fake_quant"] == "test-scheme"


@pytest.mark.parametrize("recipe", ["dynamic_wi8_afp32", "dynamic_wi4b32_afp32"])
def test_converter_recipes_are_registered_as_fake_quant_schemes(recipe):
    from toolcall_slm.fake_quant import quantize_dequantize

    torch.manual_seed(0)
    model = Qwen3ForCausalLM(Qwen3Config(
        vocab_size=1000, hidden_size=64, intermediate_size=128, num_hidden_layers=1,
        num_attention_heads=4, num_key_value_heads=2, head_dim=16, tie_word_embeddings=True))
    w = model.model.layers[0].mlp.down_proj.weight.detach().clone()
    model_module.FAKE_QUANT[recipe](model)
    assert torch.equal(model.model.layers[0].mlp.down_proj.weight, quantize_dequantize(w, recipe))


def test_cli_rejects_an_unknown_fake_quant_scheme(tiny_model, tmp_path):
    with pytest.raises(SystemExit):
        run_cli(tiny_model, tmp_path, "--fake-quant", "int4-not-implemented")
