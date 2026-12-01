"""KD pipeline-stage CLI: pruned student dir + tuned-base teacher dir in -> HF checkpoint dir out."""

import json
from datetime import datetime

import pytest
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, Qwen3Config, Qwen3ForCausalLM

from safetensors.torch import load_file

from toolcall_slm import prompt_contract as pc
from toolcall_slm.fake_quant import quantize_dequantize
from toolcall_slm.kd import main

BASE = "Qwen/Qwen3-4B"
BASE_REVISION = "1cfa9a7208912126459214e8b04321603b3df60c"


def _tiny(path, tokenizer, seed, sharpen=1.0, **overrides):
    config = Qwen3Config(**{
        "vocab_size": len(tokenizer), "hidden_size": 64, "intermediate_size": 128,
        "num_hidden_layers": 4, "num_attention_heads": 4, "num_key_value_heads": 2,
        "head_dim": 16, "tie_word_embeddings": True, **overrides,
    })
    torch.manual_seed(seed)
    model = Qwen3ForCausalLM(config)
    with torch.no_grad():  # a random model is near-uniform; a sharper teacher gives a KL worth learning
        model.model.norm.weight.mul_(sharpen)
    model.save_pretrained(path)
    tokenizer.save_pretrained(path)
    return path


@pytest.fixture(scope="module")
def kd_run(tmp_path_factory):
    root = tmp_path_factory.mktemp("kd")
    tokenizer = AutoTokenizer.from_pretrained(BASE, revision=BASE_REVISION)
    teacher = _tiny(root / "teacher", tokenizer, seed=1, sharpen=30.0)
    student = _tiny(root / "student", tokenizer, seed=0, num_hidden_layers=3, intermediate_size=96)
    now = datetime(2025, 6, 4, 15, 29, 23)
    rows = [
        {"id": f"t-{i}",
         "prompt": pc.render_prompt([{"role": "user", "content": user}], now=now),
         "completion": pc.render_tool_calls([{"name": name, "arguments": {}}]) + pc.END_OF_TURN}
        for i, (user, name) in enumerate([
            ("Turn on the flashlight.", "turn_on_flashlight"),
            ("Open the wifi settings.", "open_wifi_settings"),
            ("Turn off the flashlight.", "turn_off_flashlight"),
            ("Wifi settings please.", "open_wifi_settings"),
        ])
    ]
    data = root / "train.jsonl"
    data.write_text("".join(json.dumps(r) + "\n" for r in rows))
    out = root / "out"
    main([
        "--model", str(student), "--teacher", str(teacher), "--data", str(data), "--out", str(out),
        "--epochs", "8", "--batch-size", "2", "--lr", "3e-3", "--warmup-ratio", "0",
        "--seed", "0", "--device", "cpu",
    ])
    return out, student


def test_kd_reduces_the_combined_kl_and_ce_loss(kd_run):
    out, _ = kd_run
    record = json.loads((out / "train_record.json").read_text())
    losses = [step["loss"] for step in record["log"]]
    kls = [step["kl"] for step in record["log"]]
    assert len(losses) == 16  # 4 rows / batch 2 * 8 epochs
    assert sum(losses[-4:]) / 4 < 0.85 * sum(losses[:4]) / 4
    assert sum(kls[-4:]) / 4 < sum(kls[:4]) / 4
    assert record["stage"] == "kd"
    assert record["kd"]["teacher"].endswith("teacher")
    assert (record["kd"]["kl_weight"], record["kd"]["ce_weight"], record["kd"]["temperature"]) == (0.5, 0.5, 1.0)


def test_kd_output_keeps_the_student_shape_and_reloads(kd_run):
    out, student = kd_run
    model = AutoModelForCausalLM.from_pretrained(out)
    assert (model.config.num_hidden_layers, model.config.intermediate_size) == (3, 96)
    base = AutoModelForCausalLM.from_pretrained(student)
    assert model.num_parameters() == base.num_parameters()
    logits = model(torch.tensor([[1, 2, 3]])).logits
    assert torch.isfinite(logits).all()


@pytest.fixture(scope="module")
def qat_run(kd_run, tmp_path_factory):
    out, student = kd_run
    root = out.parent
    qat_out = tmp_path_factory.mktemp("qat") / "out"
    main([
        "--model", str(student), "--teacher", str(root / "teacher"), "--data", str(root / "train.jsonl"),
        "--out", str(qat_out), "--epochs", "8", "--batch-size", "2", "--lr", "3e-3", "--warmup-ratio", "0",
        "--seed", "0", "--device", "cpu", "--qat", "dynamic_wi4b32_afp32",
    ])
    return qat_out, out


def test_qat_kd_trains_through_the_fake_quantized_student(qat_run):
    qat_out, plain_out = qat_run
    record = json.loads((qat_out / "train_record.json").read_text())
    plain = json.loads((plain_out / "train_record.json").read_text())
    assert record["qat"] == {"recipe": "dynamic_wi4b32_afp32", "estimator": "straight-through"}
    losses = [step["loss"] for step in record["log"]]
    assert len(losses) == 16
    assert sum(losses[-4:]) / 4 < 0.85 * sum(losses[:4]) / 4
    assert losses[0] != plain["log"][0]["loss"]  # same data and init, so only the fake-quant differs


def test_qat_kd_saves_latent_floating_point_weights(qat_run):
    qat_out, _ = qat_run
    state = load_file(qat_out / "model.safetensors")
    assert {v.dtype for v in state.values()} == {torch.bfloat16}
    w = state["model.layers.0.mlp.up_proj.weight"]
    assert not torch.equal(w, quantize_dequantize(w, "dynamic_wi4b32_afp32"))  # not pre-rounded
    model = AutoModelForCausalLM.from_pretrained(qat_out)
    assert torch.isfinite(model(torch.tensor([[1, 2, 3]])).logits).all()


def test_kd_valid_log_has_the_kl_and_ce_terms(kd_run, tmp_path):
    out, student = kd_run
    root = out.parent
    valid_out = tmp_path / "out"
    main([
        "--model", str(student), "--teacher", str(root / "teacher"), "--data", str(root / "train.jsonl"),
        "--valid-data", str(root / "train.jsonl"), "--eval-every", "8",
        "--out", str(valid_out), "--epochs", "8", "--batch-size", "2", "--lr", "3e-3", "--warmup-ratio", "0",
        "--seed", "0", "--device", "cpu",
    ])
    record = json.loads((valid_out / "train_record.json").read_text())
    valid = record["valid_log"]
    assert [v["step"] for v in valid] == [0, 8, 16]
    for v in valid:
        assert v["loss"] == pytest.approx(0.5 * v["kl"] + 0.5 * v["ce"], rel=1e-5)
    assert valid[-1]["kl"] < valid[0]["kl"]
