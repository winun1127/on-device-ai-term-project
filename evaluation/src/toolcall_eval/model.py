"""HF transformers backend: load a variant checkpoint and turn it into a `Generate` function."""

from collections.abc import Callable
from functools import partial

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, GenerationConfig

from toolcall_eval.harness import Generate
from toolcall_slm.fake_quant import RECIPES, fake_quantize_model

# Fake-quant schemes for evaluating quantized variants on PC (spec: "양자화 변형은 fake-quant로 평가").
# name -> function that rewrites the loaded model's weights in place (quantize-dequantize).
# Scheme names are the converter recipe names (`litert-torch export_hf --quantization_recipe=...`).
FAKE_QUANT: dict[str, Callable[[torch.nn.Module], None]] = {
    recipe: partial(fake_quantize_model, recipe=recipe) for recipe in RECIPES
}

STOP_STRINGS = ("<|im_end|>", "<|endoftext|>")


def load_generator(
    model_path: str,
    revision: str | None = None,
    fake_quant: str | None = None,
    batch_size: int = 32,
    max_new_tokens: int = 512,
    device: str = "cuda",
) -> Generate:
    tokenizer = AutoTokenizer.from_pretrained(model_path, revision=revision)
    tokenizer.padding_side = "left"
    dtype = torch.bfloat16 if device != "cpu" else torch.float32
    model = AutoModelForCausalLM.from_pretrained(model_path, revision=revision, dtype=dtype).to(device).eval()
    if fake_quant is not None:
        FAKE_QUANT[fake_quant](model)

    stop_ids = [tokenizer.convert_tokens_to_ids(s) for s in STOP_STRINGS]
    config = GenerationConfig(
        do_sample=False,
        max_new_tokens=max_new_tokens,
        eos_token_id=stop_ids,
        pad_token_id=tokenizer.pad_token_id,
    )

    @torch.inference_mode()
    def generate(prompts: list[str]) -> list[str]:
        # Longest first, so batches hold similar lengths and an OOM shows up at the start.
        order = sorted(range(len(prompts)), key=lambda i: -len(prompts[i]))
        outputs = [""] * len(prompts)
        for start in range(0, len(order), batch_size):
            idx = order[start : start + batch_size]
            batch = tokenizer([prompts[i] for i in idx], return_tensors="pt", padding=True, add_special_tokens=False)
            batch = batch.to(device)
            generated = model.generate(**batch, generation_config=config)
            new_tokens = generated[:, batch["input_ids"].shape[1] :]
            for i, text in zip(idx, tokenizer.batch_decode(new_tokens, skip_special_tokens=False)):
                for stop in STOP_STRINGS:
                    text = text.split(stop)[0]
                outputs[i] = text
        return outputs

    return generate
