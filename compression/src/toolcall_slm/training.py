"""Shared training loop for the pipeline stages (SFT now, KD later): HF checkpoint dir in -> HF checkpoint dir out.

Rows are `{prompt, completion}` (the prompt contract format). Loss is only ever taken on completion tokens.
Batches are left-padded so every completion ends at the last position; the model is then asked for logits on the
last `max_completion_len + 1` positions only (`logits_to_keep`), which keeps the 152k-vocab logits small.

Runs single-process (CPU or one GPU) or under `torchrun` with FSDP2 (bf16 compute, fp32 master weights,
fp32 gradient reduction).
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

import torch
import torch.distributed as dist
import torch.nn.functional as F
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer

IGNORE = -100


@dataclass
class TrainConfig:
    epochs: float = 2.0
    batch_size: int = 32  # rows per optimizer step, summed over all ranks
    micro_batch_size: int = 0  # rows per forward per rank; 0 = batch_size // world_size (no accumulation)
    lr: float = 1e-5
    warmup_ratio: float = 0.03
    weight_decay: float = 0.0
    max_grad_norm: float = 1.0
    max_seq_len: int = 2048
    seed: int = 0
    gradient_checkpointing: bool = False


@dataclass
class Batch:
    input_ids: torch.Tensor  # [B, T], left-padded
    attention_mask: torch.Tensor  # [B, T]
    position_ids: torch.Tensor  # [B, T]
    targets: torch.Tensor  # [B, K]: next tokens for the last K logit positions, IGNORE outside the completion

    @property
    def logits_to_keep(self) -> int:
        return self.targets.shape[1] + 1

    def to(self, device) -> "Batch":
        return Batch(*(t.to(device) for t in (self.input_ids, self.attention_mask, self.position_ids, self.targets)))


def response_logits(model, batch: Batch) -> torch.Tensor:
    """Logits [B, K, V] aligned with `batch.targets` (position t predicts token t+1)."""
    out = model(
        input_ids=batch.input_ids,
        attention_mask=batch.attention_mask,
        position_ids=batch.position_ids,
        logits_to_keep=batch.logits_to_keep,
        use_cache=False,
    )
    return out.logits[:, :-1]


def ce_loss_sum(logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
    """Summed cross-entropy over response tokens (fp32)."""
    return F.cross_entropy(logits.float().flatten(0, 1), targets.flatten(), ignore_index=IGNORE, reduction="sum")


def load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def tokenize_rows(rows: list[dict], tokenizer, max_seq_len: int) -> list[tuple[list[int], int]]:
    """(token ids of prompt+completion, completion length) per row. Too long rows are an error, not truncated."""
    out = []
    for row in rows:
        prompt = tokenizer(row["prompt"], add_special_tokens=False).input_ids
        completion = tokenizer(row["completion"], add_special_tokens=False).input_ids
        ids = prompt + completion
        if len(ids) > max_seq_len:
            raise ValueError(f"row {row.get('id')} has {len(ids)} tokens > max_seq_len {max_seq_len}")
        out.append((ids, len(completion)))
    return out


def collate(examples: list[tuple[list[int], int]], pad_id: int) -> Batch:
    T = max(len(ids) for ids, _ in examples)
    K = max(c for _, c in examples)
    B = len(examples)
    input_ids = torch.full((B, T), pad_id, dtype=torch.long)
    attention_mask = torch.zeros((B, T), dtype=torch.long)
    labels = torch.full((B, T), IGNORE, dtype=torch.long)
    for i, (ids, c) in enumerate(examples):
        input_ids[i, T - len(ids) :] = torch.tensor(ids)
        attention_mask[i, T - len(ids) :] = 1
        labels[i, T - c :] = input_ids[i, T - c :]
    position_ids = (attention_mask.cumsum(-1) - 1).clamp(min=0)
    return Batch(input_ids, attention_mask, position_ids, labels[:, T - K :])


class Dist:
    """Process group info; world_size 1 when not launched by torchrun."""

    def __init__(self, device: str | None):
        self.world_size = int(os.environ.get("WORLD_SIZE", "1"))
        self.rank = int(os.environ.get("RANK", "0"))
        if self.world_size > 1:
            local_rank = int(os.environ["LOCAL_RANK"])
            torch.cuda.set_device(local_rank)
            dist.init_process_group("nccl", device_id=torch.device("cuda", local_rank))
            self.device = torch.device("cuda", local_rank)
        else:
            self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))

    @property
    def is_main(self) -> bool:
        return self.rank == 0

    def all_sum(self, value: float) -> float:
        if self.world_size == 1:
            return value
        t = torch.tensor([value], dtype=torch.float64, device=self.device)
        dist.all_reduce(t)
        return t.item()

    def all_gather_obj(self, obj) -> list:
        if self.world_size == 1:
            return [obj]
        out = [None] * self.world_size
        dist.all_gather_object(out, obj)
        return out

    def close(self):
        if self.world_size > 1:
            dist.destroy_process_group()


def load_model(path: str, revision: str | None, ctx: Dist, gradient_checkpointing: bool,
               prepare_model: Callable[[torch.nn.Module], None] | None = None):
    """fp32 master weights; under torchrun wrapped with FSDP2 (bf16 params for compute, fp32 grad reduce).

    `prepare_model` runs on the loaded model before wrapping (e.g. QAT patches its linears).
    """
    model = AutoModelForCausalLM.from_pretrained(path, revision=revision, dtype=torch.float32)
    model.config.use_cache = False
    if prepare_model is not None:
        prepare_model(model)
    if gradient_checkpointing:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    if ctx.world_size > 1:
        from torch.distributed.fsdp import MixedPrecisionPolicy, fully_shard

        mp = MixedPrecisionPolicy(param_dtype=torch.bfloat16, reduce_dtype=torch.float32)
        model.to(ctx.device)
        for layer in model.model.layers:
            fully_shard(layer, mp_policy=mp)
        fully_shard(model, mp_policy=mp)
    else:
        model.to(ctx.device)
    model.train()
    return model


def autocast(ctx: Dist):
    # FSDP2 already computes in bf16; single-GPU runs use autocast. CPU (tests) stays fp32.
    enabled = ctx.world_size == 1 and ctx.device.type == "cuda"
    return torch.autocast("cuda", dtype=torch.bfloat16, enabled=enabled)


def save_model(model, tokenizer, out: Path, ctx: Dist) -> None:
    """Full bf16 HF checkpoint (+ tokenizer) written by rank 0."""
    if ctx.world_size > 1:
        from torch.distributed.checkpoint.state_dict import StateDictOptions, get_model_state_dict

        state = get_model_state_dict(model, options=StateDictOptions(full_state_dict=True, cpu_offload=True))
    else:
        state = model.state_dict()
    if ctx.is_main:
        state = {k: v.detach().to("cpu", torch.bfloat16) for k, v in state.items()}
        config = copy.deepcopy(model.config)
        config.use_cache = True
        # A fresh bf16 module so save_pretrained records dtype bfloat16 in config.json.
        with torch.device("meta"):
            fresh = AutoModelForCausalLM.from_config(config, dtype=torch.bfloat16)
        fresh.load_state_dict(state, assign=True, strict=False)
        fresh.tie_weights()
        out.mkdir(parents=True, exist_ok=True)
        fresh.save_pretrained(out)
        tokenizer.save_pretrained(out)
    if ctx.world_size > 1:
        dist.barrier()


def lr_lambda(total_steps: int, warmup_steps: int) -> Callable[[int], float]:
    def f(step: int) -> float:
        if step < warmup_steps:
            return (step + 1) / warmup_steps
        progress = (step - warmup_steps) / max(1, total_steps - warmup_steps)
        return 0.5 * (1 + math.cos(math.pi * progress))

    return f


# loss_fn(model, batch) -> (summed loss over response tokens, dict of extra summed metrics)
LossFn = Callable[[torch.nn.Module, Batch], tuple[torch.Tensor, dict[str, torch.Tensor]]]


def evaluate(model, examples: list[tuple[list[int], int]], loss_fn: LossFn, ctx: Dist, micro: int, pad_id: int) -> dict:
    """Per-response-token loss (and loss_fn's extra metrics) over `examples`, without gradients.

    Micro-batches go round-robin over ranks. FSDP needs every rank in every forward, so a rank that is
    short of a micro-batch runs the first one again and gives it zero weight.
    """
    chunks = [examples[i : i + micro] for i in range(0, len(examples), micro)]
    mine = chunks[ctx.rank :: ctx.world_size]
    sums: dict[str, float] = {"loss": 0.0}
    tokens = 0
    model.eval()
    with torch.no_grad():
        for j in range(math.ceil(len(chunks) / ctx.world_size)):
            real = j < len(mine)
            b = collate(mine[j] if real else chunks[0], pad_id).to(ctx.device)
            with autocast(ctx):
                loss_sum, metrics = loss_fn(model, b)
            tokens += int((b.targets != IGNORE).sum()) * real
            for k, v in {"loss": loss_sum, **metrics}.items():
                sums[k] = sums.get(k, 0.0) + float(v) * real
    model.train()
    total = ctx.all_sum(tokens)
    return {k: ctx.all_sum(v) / total for k, v in sums.items()} | {"tokens": int(total)}


def train(
    *,
    stage: str,
    model_path: str,
    revision: str | None,
    data_path: Path,
    out: Path,
    cfg: TrainConfig,
    loss_fn: LossFn,
    device: str | None = None,
    extra_record: dict | None = None,
    prepare_model: Callable[[torch.nn.Module], None] | None = None,
    valid_path: Path | None = None,
    eval_every: int = 0,
) -> dict:
    """Train `model_path` on `data_path` with `loss_fn`, save to `out`, return (and write) the run record.

    The loss is normalised by the number of response tokens in the whole global batch (all ranks and
    micro-batches), so the logged loss is the per-token mean.

    With `valid_path`, the same `loss_fn` is taken over those rows (no gradients) before the first step,
    every `eval_every` steps (0 = only before and after) and after the last step, into `valid_log`.
    """
    ctx = Dist(device)
    t0 = time.time()
    torch.manual_seed(cfg.seed)
    if ctx.device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(ctx.device)

    tokenizer = AutoTokenizer.from_pretrained(model_path, revision=revision)
    rows = load_rows(data_path)
    examples = tokenize_rows(rows, tokenizer, cfg.max_seq_len)
    # Sorted by length so the valid micro-batches carry little padding.
    valid_examples = sorted(tokenize_rows(load_rows(valid_path), tokenizer, cfg.max_seq_len), key=lambda e: len(e[0])) if valid_path else []
    model = load_model(model_path, revision, ctx, cfg.gradient_checkpointing, prepare_model)

    if cfg.batch_size % ctx.world_size:
        raise ValueError(f"batch_size {cfg.batch_size} not divisible by world size {ctx.world_size}")
    per_rank = cfg.batch_size // ctx.world_size
    micro = cfg.micro_batch_size or per_rank
    if per_rank % micro:
        raise ValueError(f"per-rank batch {per_rank} not divisible by micro_batch_size {micro}")

    steps_per_epoch = len(examples) // cfg.batch_size  # drop_last: every rank gets the same number of micro-batches
    total_steps = int(steps_per_epoch * cfg.epochs)
    warmup_steps = max(1, int(total_steps * cfg.warmup_ratio)) if cfg.warmup_ratio > 0 else 0
    optimizer = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay, fused=ctx.device.type == "cuda")
    scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, lr_lambda(total_steps, warmup_steps))

    valid_log = []
    valid_time = 0.0

    def run_valid(step: int, epoch: float) -> None:
        nonlocal valid_time
        t = time.time()
        entry = {"step": step, "epoch": round(epoch, 4)} | evaluate(model, valid_examples, loss_fn, ctx, micro, tokenizer.pad_token_id)
        valid_time += time.time() - t
        valid_log.append(entry)
        if ctx.is_main:
            print(json.dumps({"valid": entry}), flush=True)

    if valid_examples:
        run_valid(0, 0.0)

    log = []
    step = 0
    epoch = 0
    while step < total_steps:
        perm = torch.randperm(len(examples), generator=torch.Generator().manual_seed(cfg.seed + epoch)).tolist()
        for s in range(steps_per_epoch):
            if step >= total_steps:
                break
            global_idx = perm[s * cfg.batch_size : (s + 1) * cfg.batch_size]
            mine = global_idx[ctx.rank :: ctx.world_size]
            micro_batches = [collate([examples[i] for i in mine[j : j + micro]], tokenizer.pad_token_id) for j in range(0, per_rank, micro)]
            local_tokens = sum(int((b.targets != IGNORE).sum()) for b in micro_batches)
            global_tokens = ctx.all_sum(local_tokens)
            # FSDP averages gradients over ranks, so scale by world_size to get a sum / global_tokens.
            scale = ctx.world_size / global_tokens
            loss_total = 0.0
            metrics_total: dict[str, float] = {}
            for b in micro_batches:
                b = b.to(ctx.device)
                with autocast(ctx):
                    loss_sum, metrics = loss_fn(model, b)
                (loss_sum * scale).backward()
                loss_total += loss_sum.item()
                for k, v in metrics.items():
                    metrics_total[k] = metrics_total.get(k, 0.0) + float(v)
            grad_norm = torch.nn.utils.clip_grad_norm_(model.parameters(), cfg.max_grad_norm)
            if hasattr(grad_norm, "full_tensor"):
                grad_norm = grad_norm.full_tensor()
            optimizer.step()
            optimizer.zero_grad(set_to_none=True)
            lr = scheduler.get_last_lr()[0]
            scheduler.step()
            entry = {
                "step": step + 1,
                "epoch": round(epoch + (s + 1) / steps_per_epoch, 4),
                "loss": ctx.all_sum(loss_total) / global_tokens,
                "grad_norm": float(grad_norm),
                "lr": lr,
                "tokens": int(global_tokens),
            }
            for k, v in metrics_total.items():
                entry[k] = ctx.all_sum(v) / global_tokens
            log.append(entry)
            if ctx.is_main and (step % 10 == 0 or step + 1 == total_steps):
                print(json.dumps(entry), flush=True)
            step += 1
            if valid_examples and ((eval_every and step % eval_every == 0) or step == total_steps):
                run_valid(step, entry["epoch"])
        epoch += 1

    train_time = time.time() - t0
    save_model(model, tokenizer, out, ctx)
    peak = torch.cuda.max_memory_allocated(ctx.device) if ctx.device.type == "cuda" else 0
    peak_reserved = torch.cuda.max_memory_reserved(ctx.device) if ctx.device.type == "cuda" else 0
    mem = ctx.all_gather_obj({"rank": ctx.rank, "max_allocated_gib": peak / 2**30, "max_reserved_gib": peak_reserved / 2**30})
    record = {
        "stage": stage,
        "model": model_path,
        "revision": revision,
        "data": str(data_path),
        "data_sha256": hashlib.sha256(Path(data_path).read_bytes()).hexdigest(),
        "num_train_rows": len(examples),
        "out": str(out),
        "hyperparams": asdict(cfg) | {"world_size": ctx.world_size, "micro_batch_size": micro},
        "steps": total_steps,
        "steps_per_epoch": steps_per_epoch,
        "warmup_steps": warmup_steps,
        "precision": "bf16 compute, fp32 master weights/optimizer"
        + (", FSDP2 full shard" if ctx.world_size > 1 else "")
        + (" (fp32 on CPU)" if ctx.device.type == "cpu" else ""),
        "loss": "summed over response (completion) tokens / response tokens in the global batch",
        "wall_time_sec": round(train_time, 1),
        "wall_time_incl_save_sec": round(time.time() - t0, 1),
        "gpu": torch.cuda.get_device_name(ctx.device) if ctx.device.type == "cuda" else None,
        "gpu_memory": mem,
        "versions": {"torch": torch.__version__, "transformers": transformers.__version__},
        "final_loss": log[-1]["loss"] if log else None,
        "log": log,
    } | (
        {
            "valid": {
                "data": str(valid_path),
                "data_sha256": hashlib.sha256(Path(valid_path).read_bytes()).hexdigest(),
                "num_rows": len(valid_examples),
                "eval_every": eval_every,
                "time_sec": round(valid_time, 1),
            },
            "valid_log": valid_log,
        }
        if valid_path
        else {}
    ) | (extra_record or {})
    if ctx.is_main:
        (out / "train_record.json").write_text(json.dumps(record, indent=1) + "\n")
    ctx.close()
    return record
