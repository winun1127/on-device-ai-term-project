#!/usr/bin/env bash
# Wait until 2 (or 4) GPUs are idle, then run run_valid_loss_retrain.sh on them. If a stage fails
# (e.g. another user's job takes the memory), wait again and resume; at most $TRIES attempts.
# Usage (from compression/): scripts/wait_and_run_valid_loss_retrain.sh
set -uo pipefail
cd "$(dirname "$0")/.."
TRIES=${TRIES:-6}

idle_gpus() {  # GPUs with < 1 GiB used and no compute process
  local busy
  busy=$(nvidia-smi --query-compute-apps=gpu_bus_id --format=csv,noheader | sort -u)
  nvidia-smi --query-gpu=index,pci.bus_id,memory.used --format=csv,noheader,nounits |
    while IFS=', ' read -r idx bus mem; do
      [[ $mem -lt 1024 ]] && ! grep -qi "$bus" <<<"$busy" && echo "$idx"
    done
}

for attempt in $(seq "$TRIES"); do
  while :; do
    mapfile -t free < <(idle_gpus)
    if (( ${#free[@]} >= 4 )); then gpus=$(IFS=,; echo "${free[*]:0:4}"); break; fi
    if (( ${#free[@]} >= 2 )); then gpus=$(IFS=,; echo "${free[*]:0:2}"); break; fi
    sleep 60
  done
  echo "[$(date '+%F %T')] attempt $attempt on GPUs $gpus"
  if GPUS=$gpus scripts/run_valid_loss_retrain.sh; then
    echo "[$(date '+%F %T')] pipeline finished"; exit 0
  fi
  echo "[$(date '+%F %T')] attempt $attempt failed; waiting for idle GPUs again"
  sleep 120
done
echo "[$(date '+%F %T')] gave up after $TRIES attempts"; exit 1
