"""KD pipeline stage: `toolcall-kd --model STUDENT_DIR --teacher TUNED_BASE_DIR --data train.jsonl --out OUT_DIR`.

Full-parameter training of the student on response (completion) tokens with
  loss = kl_weight * KL(teacher || student, T) * T^2 + ce_weight * CE(student, gold).
The teacher runs on the fly (no stored soft targets), frozen, in bf16 on GPU (fp32 on CPU).
Same loop, batching and multi-GPU (torchrun, FSDP2) as the SFT stage; each rank holds a full teacher copy.
`--qat RECIPE` turns the run into QAT: the student forwards with converter-matching fake-quant (see fake_quant.py).
"""

from __future__ import annotations

import argparse

import torch
import torch.nn.functional as F
from transformers import AutoModelForCausalLM

from toolcall_slm.fake_quant import RECIPES, enable_qat
from toolcall_slm.sft import add_train_args, config_from_args
from toolcall_slm.training import IGNORE, ce_loss_sum, response_logits, train


class KDLoss:
    def __init__(self, teacher_path: str, kl_weight: float, ce_weight: float, temperature: float):
        self.teacher_path = teacher_path
        self.kl_weight = kl_weight
        self.ce_weight = ce_weight
        self.temperature = temperature
        self.teacher = None

    def _teacher(self, device: torch.device):
        if self.teacher is None:
            dtype = torch.bfloat16 if device.type == "cuda" else torch.float32
            self.teacher = AutoModelForCausalLM.from_pretrained(self.teacher_path, dtype=dtype).to(device).eval()
            self.teacher.requires_grad_(False)
        return self.teacher

    def __call__(self, model, batch):
        logits = response_logits(model, batch)
        with torch.no_grad():
            t_logits = response_logits(self._teacher(batch.input_ids.device), batch)
        mask = batch.targets != IGNORE
        T = self.temperature
        t_logp = F.log_softmax(t_logits.float()[mask] / T, dim=-1)
        s_logp = F.log_softmax(logits.float()[mask] / T, dim=-1)
        kl = (t_logp.exp() * (t_logp - s_logp)).sum() * T * T
        ce = ce_loss_sum(logits, batch.targets)
        loss = self.kl_weight * kl + self.ce_weight * ce
        return loss, {"kl": kl.detach(), "ce": ce.detach()}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__)
    add_train_args(p)
    p.add_argument("--teacher", required=True, help="teacher HF checkpoint dir (the tuned base)")
    p.add_argument("--kl-weight", type=float, default=0.5)
    p.add_argument("--ce-weight", type=float, default=0.5)
    p.add_argument("--temperature", type=float, default=1.0)
    p.add_argument("--qat", choices=sorted(RECIPES), default=None,
                   help="QAT: the student forwards with weights fake-quantized like this converter recipe "
                        "(straight-through estimator); the saved checkpoint keeps the latent bf16 weights")
    p.set_defaults(epochs=1.0)
    args = p.parse_args(argv)
    loss_fn = KDLoss(args.teacher, args.kl_weight, args.ce_weight, args.temperature)
    qat = {"qat": {"recipe": args.qat, "estimator": "straight-through"}} if args.qat else {}
    # The run record goes to OUT/train_record.json; returning it would make the console script exit 1.
    train(
        stage="kd",
        model_path=args.model,
        revision=args.revision,
        data_path=args.data,
        out=args.out,
        cfg=config_from_args(args),
        loss_fn=loss_fn,
        device=args.device,
        extra_record={"kd": {"teacher": args.teacher, "kl_weight": args.kl_weight,
                             "ce_weight": args.ce_weight, "temperature": args.temperature,
                             "teacher_dtype": "bf16 on GPU, fp32 on CPU"}} | qat,
        prepare_model=(lambda model: enable_qat(model, args.qat)) if args.qat else None,
        valid_path=args.valid_data,
        eval_every=args.eval_every,
    )


if __name__ == "__main__":
    main()
