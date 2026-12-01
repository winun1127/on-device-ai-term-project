"""SFT pipeline-stage CLI: HF checkpoint dir in -> HF checkpoint dir out, with a tiny random Qwen3 on CPU."""

import json
from datetime import datetime

import pytest
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, Qwen3Config, Qwen3ForCausalLM

from toolcall_slm import prompt_contract as pc
from toolcall_slm.sft import main

BASE = "Qwen/Qwen3-4B"
BASE_REVISION = "1cfa9a7208912126459214e8b04321603b3df60c"


@pytest.fixture(scope="module")
def tiny_model(tmp_path_factory):
    path = tmp_path_factory.mktemp("tiny-qwen3")
    tokenizer = AutoTokenizer.from_pretrained(BASE, revision=BASE_REVISION)
    config = Qwen3Config(
        vocab_size=len(tokenizer),
        hidden_size=64,
        intermediate_size=128,
        num_hidden_layers=4,
        num_attention_heads=4,
        num_key_value_heads=2,
        head_dim=16,
        tie_word_embeddings=True,
    )
    torch.manual_seed(0)
    Qwen3ForCausalLM(config).save_pretrained(path)
    tokenizer.save_pretrained(path)
    return path


@pytest.fixture(scope="module")
def train_data(tmp_path_factory):
    now = datetime(2025, 6, 4, 15, 29, 23)
    rows = []
    for i, (user, calls) in enumerate(
        [
            ("Turn on the flashlight.", [{"name": "turn_on_flashlight", "arguments": {}}]),
            ("Open the wifi settings.", [{"name": "open_wifi_settings", "arguments": {}}]),
            ("Show me Seoul on the map.", [{"name": "show_map", "arguments": {"query": "Seoul"}}]),
            ("Turn off the flashlight.", [{"name": "turn_off_flashlight", "arguments": {}}]),
        ]
    ):
        messages = [{"role": "user", "content": user}]
        rows.append(
            {
                "id": f"t-{i}",
                "prompt": pc.render_prompt(messages, now=now),
                "completion": pc.render_tool_calls(calls) + pc.END_OF_TURN,
            }
        )
    path = tmp_path_factory.mktemp("data") / "train.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return path


@pytest.fixture(scope="module")
def sft_run(tiny_model, train_data, tmp_path_factory):
    out = tmp_path_factory.mktemp("sft-out") / "tuned"
    main(
        [
            "--model", str(tiny_model),
            "--data", str(train_data),
            "--out", str(out),
            "--epochs", "8",
            "--batch-size", "2",
            "--lr", "3e-3",
            "--warmup-ratio", "0",
            "--seed", "0",
            "--device", "cpu",
        ]
    )  # fmt: skip
    return out


def test_sft_reduces_the_response_token_loss(sft_run):
    record = json.loads((sft_run / "train_record.json").read_text())
    losses = [step["loss"] for step in record["log"]]
    assert len(losses) == 16  # 4 rows / batch 2 * 8 epochs
    assert sum(losses[-4:]) / 4 < 0.85 * sum(losses[:4]) / 4


def test_sft_output_reloads_with_transformers_and_runs_forward(sft_run, tiny_model):
    model = AutoModelForCausalLM.from_pretrained(sft_run, dtype="auto")
    tokenizer = AutoTokenizer.from_pretrained(sft_run)
    base = AutoModelForCausalLM.from_pretrained(tiny_model)

    assert model.config.model_type == "qwen3"
    assert model.config.num_hidden_layers == 4
    assert model.config.intermediate_size == 128
    assert sum(p.numel() for p in model.parameters()) == sum(p.numel() for p in base.parameters())
    assert model.dtype == torch.bfloat16
    ids = tokenizer("<|im_start|>user\nhi<|im_end|>", return_tensors="pt").input_ids
    logits = model(ids).logits
    assert logits.shape == (1, ids.shape[1], len(tokenizer))
    assert torch.isfinite(logits).all()
    # The weights actually changed.
    assert not torch.equal(model.model.layers[0].mlp.up_proj.weight.float(), base.model.layers[0].mlp.up_proj.weight.float())


def test_sft_records_its_hyperparameters(sft_run):
    record = json.loads((sft_run / "train_record.json").read_text())
    assert record["hyperparams"]["epochs"] == 8
    assert record["hyperparams"]["seed"] == 0
    assert record["hyperparams"]["lr"] == 3e-3
    assert record["num_train_rows"] == 4
    assert record["wall_time_sec"] > 0


@pytest.fixture(scope="module")
def sft_valid_run(tiny_model, train_data, tmp_path_factory):
    out = tmp_path_factory.mktemp("sft-valid-out") / "tuned"
    main(
        [
            "--model", str(tiny_model),
            "--data", str(train_data),
            "--valid-data", str(train_data),
            "--eval-every", "6",
            "--out", str(out),
            "--epochs", "8",
            "--batch-size", "2",
            "--lr", "3e-3",
            "--warmup-ratio", "0",
            "--seed", "0",
            "--device", "cpu",
        ]
    )  # fmt: skip
    return out


def test_sft_without_valid_data_records_no_valid_log(sft_run):
    record = json.loads((sft_run / "train_record.json").read_text())
    assert "valid_log" not in record


def test_sft_records_valid_loss_before_training_every_n_steps_and_at_the_end(sft_valid_run):
    record = json.loads((sft_valid_run / "train_record.json").read_text())
    valid = record["valid_log"]
    assert [v["step"] for v in valid] == [0, 6, 12, 16]
    assert all(v["tokens"] > 0 for v in valid)
    # The valid rows are the training rows here, so the valid loss falls like the train loss.
    assert valid[-1]["loss"] < 0.85 * valid[0]["loss"]
    assert record["valid"]["num_rows"] == 4
    assert record["valid"]["eval_every"] == 6
    assert record["hyperparams"]["epochs"] == 8
