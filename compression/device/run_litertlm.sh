#!/usr/bin/env bash
# Push a .litertlm and the LiteRT-LM CLI to the phone, then run it on CPU and GPU.
#
#   compression/device/run_litertlm.sh MODEL.litertlm BIN_DIR [OUT_DIR]
#
# BIN_DIR holds the android_arm64 build of litert_lm_main (and
# litert_lm_advanced_main) plus the prebuilt GPU .so files.
# See notes/01-litertlm-conversion.md in the shared notes dir for how to build it.
# Env: ADB (default ~/.local/bin/adb), SERIAL (default 127.0.0.1:38721),
#      PROMPT, BACKENDS (default "cpu gpu").
set -euo pipefail

MODEL=$1
BIN_DIR=$2
OUT_DIR=${3:-.}
ADB=${ADB:-$HOME/.local/bin/adb}
SERIAL=${SERIAL:-127.0.0.1:38721}
PROMPT=${PROMPT:-"What is the capital of France? Answer in one sentence."}
BACKENDS=${BACKENDS:-"cpu gpu"}
DEV_DIR=/data/local/tmp/litertlm
adb_() { "$ADB" -s "$SERIAL" "$@"; }

mkdir -p "$OUT_DIR"
name=$(basename "$MODEL" .litertlm)

{
  echo "model: $(adb_ shell getprop ro.product.model)"
  echo "android: $(adb_ shell getprop ro.build.version.release)"
  echo "api_level: $(adb_ shell getprop ro.build.version.sdk)"
  echo "build: $(adb_ shell getprop ro.build.display.id)"
  echo "soc: $(adb_ shell getprop ro.soc.model)"
} | tee "$OUT_DIR/device.txt"

adb_ shell mkdir -p "$DEV_DIR"
adb_ push "$BIN_DIR"/. "$DEV_DIR"/ >/dev/null
adb_ shell chmod +x "$DEV_DIR/litert_lm_main" "$DEV_DIR/litert_lm_advanced_main" 2>/dev/null || true
adb_ push "$MODEL" "$DEV_DIR/$name.litertlm"

for backend in $BACKENDS; do
  log="$OUT_DIR/$name.$backend.log"
  echo "== $backend -> $log"
  adb_ shell "cd $DEV_DIR && LD_LIBRARY_PATH=$DEV_DIR ./litert_lm_advanced_main \
    --backend=$backend --model_path=$DEV_DIR/$name.litertlm \
    --input_prompt='$PROMPT' --max_output_tokens=64 \
    --report_peak_memory_footprint=true" 2>&1 | tee "$log" || true
done
