"""SFT pipeline stage: `toolcall-sft --model IN_DIR --data train.jsonl --out OUT_DIR`.

Full-parameter SFT with cross-entropy on completion tokens only. Multi-GPU:
`torchrun --nproc-per-node 3 -m toolcall_slm.sft ...` (FSDP2).
"""

from __future__ import annotations

import argparse
from pathlib import Path

from toolcall_slm.training import TrainConfig, ce_loss_sum, response_logits, train


def sft_loss(model, batch):
    logits = response_logits(model, batch)
    return ce_loss_sum(logits, batch.targets), {}


def add_train_args(p: argparse.ArgumentParser) -> None:
    d = TrainConfig()
    p.add_argument("--model", required=True, help="input HF checkpoint dir (or hub id with --revision)")
    p.add_argument("--revision", default=None)
    p.add_argument("--data", required=True, type=Path, help="jsonl rows with prompt/completion")
    p.add_argument("--valid-data", type=Path, default=None, help="jsonl rows for the valid loss (not trained on)")
    p.add_argument("--eval-every", type=int, default=0, help="valid loss every N steps (always before and after)")
    p.add_argument("--out", required=True, type=Path, help="output HF checkpoint dir")
    p.add_argument("--epochs", type=float, default=d.epochs)
    p.add_argument("--batch-size", type=int, default=d.batch_size, help="rows per optimizer step over all ranks")
    p.add_argument("--micro-batch-size", type=int, default=d.micro_batch_size, help="rows per forward per rank")
    p.add_argument("--lr", type=float, default=d.lr)
    p.add_argument("--warmup-ratio", type=float, default=d.warmup_ratio)
    p.add_argument("--weight-decay", type=float, default=d.weight_decay)
    p.add_argument("--max-grad-norm", type=float, default=d.max_grad_norm)
    p.add_argument("--max-seq-len", type=int, default=d.max_seq_len)
    p.add_argument("--seed", type=int, default=d.seed)
    p.add_argument("--gradient-checkpointing", action="store_true")
    p.add_argument("--device", default=None, help="single-process device (ignored under torchrun)")


def config_from_args(args) -> TrainConfig:
    return TrainConfig(
        epochs=args.epochs,
        batch_size=args.batch_size,
        micro_batch_size=args.micro_batch_size,
        lr=args.lr,
        warmup_ratio=args.warmup_ratio,
        weight_decay=args.weight_decay,
        max_grad_norm=args.max_grad_norm,
        max_seq_len=args.max_seq_len,
        seed=args.seed,
        gradient_checkpointing=args.gradient_checkpointing,
    )


def main(argv: list[str] | None = None) -> dict:
    p = argparse.ArgumentParser(description=__doc__)
    add_train_args(p)
    args = p.parse_args(argv)
    return train(
        stage="sft",
        model_path=args.model,
        revision=args.revision,
        data_path=args.data,
        out=args.out,
        cfg=config_from_args(args),
        loss_fn=sft_loss,
        device=args.device,
        valid_path=args.valid_data,
        eval_every=args.eval_every,
    )


if __name__ == "__main__":
    main()
