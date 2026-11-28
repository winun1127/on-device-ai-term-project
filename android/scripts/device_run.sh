#!/bin/bash
# Build and install the agent + ChatApp + DemoApp, push a .litertlm model, launch the agent privileged.
#
# Usage: android/scripts/device_run.sh [-s SERIAL] [-m MODEL_FILE] [--no-build]
#   SERIAL      adb serial (default: $ANDROID_SERIAL; the Tailscale-forwarded S24 Ultra is 127.0.0.1:38721)
#   MODEL_FILE  local .litertlm (default: the final model ~/models/term-project/export-r2-kd-int4-p1024-c2048/model.litertlm,
#               pushed as r2-kd-int4-p1024-c2048.litertlm; ticket 24)
#
# Env: JAVA_HOME (JDK 21; 17 builds but Robolectric tests need 21), ANDROID_HOME.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SERIAL="${ANDROID_SERIAL:-}"
MODEL="$HOME/models/term-project/export-r2-kd-int4-p1024-c2048/model.litertlm"
BUILD=true
while [[ $# -gt 0 ]]; do
    case $1 in
        -s) SERIAL="$2"; shift ;;
        -m) MODEL="$2"; shift ;;
        --no-build) BUILD=false ;;
        *) echo "Unknown option: $1"; exit 1 ;;
    esac
    shift
done
[[ -n "$SERIAL" ]] || { echo "Set -s SERIAL or ANDROID_SERIAL"; exit 1; }

export PATH="${ANDROID_HOME:-$HOME/opt/android-sdk}/platform-tools:$PATH"
ADB="adb -s $SERIAL"
PKG=com.example.appfunctions.agent
MODEL_DIR=/sdcard/Android/data/$PKG/files/models

# Wireless adb drops: reconnect.
if ! $ADB get-state >/dev/null 2>&1; then
    adb connect "$SERIAL"
fi
echo "Device API level: $($ADB shell getprop ro.build.version.sdk)"

if $BUILD; then
    (cd "$ROOT/ChatApp" && ./gradlew -q :app:assembleDebug)
    (cd "$ROOT/DemoApp" && ./gradlew -q :app:assembleDebug)
    (cd "$ROOT/agent" && ./gradlew -q assembleStandardDebug)
fi
$ADB install -r "$ROOT/ChatApp/app/build/outputs/apk/debug/app-debug.apk"
$ADB install -r "$ROOT/DemoApp/app/build/outputs/apk/debug/app-debug.apk"
$ADB install -r "$ROOT/agent/app/build/outputs/apk/standard/debug/app-standard-debug.apk"

# The models dir must be created by the app (the app cannot list a dir that adb created), so
# launch the agent once before pushing. The pushed file must be world-readable.
# Every export is called model.litertlm, so name the phone copy after its directory (export-<name>/).
NAME="$(basename "$MODEL")"
[[ "$NAME" == model.litertlm ]] && NAME="$(basename "$(dirname "$MODEL")" | sed 's/^export-//').litertlm"
if ! $ADB shell ls "$MODEL_DIR/$NAME" >/dev/null 2>&1; then
    $ADB shell am start -W -n "$PKG/.MainActivity" >/dev/null
    for _ in $(seq 20); do $ADB shell ls -d "$MODEL_DIR" >/dev/null 2>&1 && break; sleep 1; done
    $ADB shell ls -d "$MODEL_DIR" >/dev/null 2>&1 || { echo "Open the Agent Demo tab once so the app creates $MODEL_DIR"; exit 1; }
    $ADB push "$MODEL" "$MODEL_DIR/$NAME"
fi
$ADB shell chmod 666 "$MODEL_DIR/$NAME"

# Privileged launch; leaves `adb shell am instrument -w` running in the background.
(cd "$ROOT/agent" && ./startAppFunctionTestingAgent -s "$SERIAL")

cat <<MSG
Next: Agent Demo tab -> pick "$NAME [CPU]" or "[GPU]" in the model dropdown -> send e.g.
  "Search ChatApp contacts for Alice, then message her that I am running late."
Turn off Settings > Progressive tool disclosure, and don't prefix @App (it passes only that app's functions).
Logs: $ADB logcat -s LiteRtLmModelRunner AgentOrchestrator
Do NOT run 'uiautomator dump' while the agent runs: it takes over UiAutomation and the agent
loses its shell permission identity. Use screencap instead.
MSG
