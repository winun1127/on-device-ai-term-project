#!/usr/bin/env bash
# Retrain tuned-base -> r1..r2 (prune + KD) with a held-out valid split, recording the valid loss.
#
# Same hyperparameters as the reported runs (issues 22, 23), except: trained on
# data/synthetic-valid/train.jsonl (data/synthetic/train.jsonl minus the valid scenarios, see
# scripts/make_valid_split.py), and the GPU count / micro batch follow the free GPUs.
# Everything goes to separate places so the reported models and records stay untouched:
#   checkpoints + console logs: $MODELS (default ~/models/term-project/valid-loss/)
#   records:                    runs/valid-loss/{name}.train_record.json, {name}.prune_report.json
# A stage whose record already exists is skipped, so the script can be re-run to resume.
#
# Usage (from compression/): GPUS=2,3 scripts/run_valid_loss_retrain.sh
set -euo pipefail
cd "$(dirname "$0")/.."

GPUS=${GPUS:-2,3}
NPROC=$(tr ',' '\n' <<<"$GPUS" | wc -l)
MODELS=${MODELS:-$HOME/models/term-project/valid-loss}
RUNS=runs/valid-loss
DATA=data/synthetic-valid
EVAL_EVERY=${EVAL_EVERY:-25}
# SFT batch 36 and KD batch 32 both split evenly over 2 or 4 ranks (18/9 and 16/8 rows per rank).
[[ $NPROC == 2 || $NPROC == 4 ]] || { echo "need 2 or 4 GPUs, got GPUS=$GPUS" >&2; exit 1; }
MICRO_SFT=${MICRO_SFT:-9}
MICRO_KD=${MICRO_KD:-8}
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
BASE=Qwen/Qwen3-4B
BASE_REVISION=1cfa9a7208912126459214e8b04321603b3df60c

mkdir -p "$MODELS" "$RUNS"
export CUDA_VISIBLE_DEVICES=$GPUS

train_args=(--data "$DATA/train.jsonl" --valid-data "$DATA/valid.jsonl" --eval-every "$EVAL_EVERY"
            --warmup-ratio 0.03 --weight-decay 0 --max-grad-norm 1.0 --max-seq-len 2048 --seed 0
            --gradient-checkpointing)

sft() {
  [[ -f $RUNS/tuned-base.train_record.json ]] && return
  uv run torchrun --nproc-per-node "$NPROC" -m toolcall_slm.sft \
    --model "$BASE" --revision "$BASE_REVISION" --out "$MODELS/tuned-base" "${train_args[@]}" \
    --epochs 2 --batch-size 36 --micro-batch-size "$MICRO_SFT" --lr 1e-5 \
    2>&1 | tee "$MODELS/tuned-base.log"
  cp "$MODELS/tuned-base/train_record.json" "$RUNS/tuned-base.train_record.json"
}

prune() {  # round src layers intermediate
  [[ -f $RUNS/r$1-pruned.prune_report.json ]] && return
  CUDA_VISIBLE_DEVICES=${GPUS%%,*} uv run python -m toolcall_slm.prune "$MODELS/$2" "$MODELS/r$1-pruned" \
    --num-layers "$3" --intermediate-size "$4" --calib-data "$DATA/train.jsonl" --num-samples 128 --seed 0 \
    2>&1 | tee "$MODELS/r$1-pruned.log"
  cp "$MODELS/r$1-pruned/prune_report.json" "$RUNS/r$1-pruned.prune_report.json"
}

kd() {  # round epochs
  [[ -f $RUNS/r$1-kd.train_record.json ]] && return
  uv run torchrun --nproc-per-node "$NPROC" -m toolcall_slm.kd \
    --model "$MODELS/r$1-pruned" --teacher "$MODELS/tuned-base" --out "$MODELS/r$1-kd" "${train_args[@]}" \
    --epochs "$2" --batch-size 32 --micro-batch-size "$MICRO_KD" --lr 2e-5 \
    --kl-weight 0.5 --ce-weight 0.5 --temperature 1.0 \
    2>&1 | tee "$MODELS/r$1-kd.log"
  cp "$MODELS/r$1-kd/train_record.json" "$RUNS/r$1-kd.train_record.json"
}

sft
prune 1 tuned-base 30 7168
kd 1 1
prune 2 r1-kd 25 4864
kd 2 1
echo "done: $RUNS"
