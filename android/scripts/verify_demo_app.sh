#!/bin/bash
# Verify the DemoApp (ticket 11) on a device: build+install, check that the 7 exposed AppFunctions
# match contract/prompt_contract.json, run each one with `cmd app_function execute-app-function`,
# check its effect, then reset the records.
#
# Usage: android/scripts/verify_demo_app.sh [-s SERIAL] [--no-build] [--no-launch]
#   --no-launch  don't send the returned PendingIntents (no screens are opened on the device)
#
# Env: JAVA_HOME (JDK 21), ANDROID_HOME.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CONTRACT="$ROOT/../contract/prompt_contract.json"
SERIAL="${ANDROID_SERIAL:-}"
BUILD=true
LAUNCH=true
while [[ $# -gt 0 ]]; do
    case $1 in
        -s) SERIAL="$2"; shift ;;
        --no-build) BUILD=false ;;
        --no-launch) LAUNCH=false ;;
        *) echo "Unknown option: $1"; exit 1 ;;
    esac
    shift
done
[[ -n "$SERIAL" ]] || { echo "Set -s SERIAL or ANDROID_SERIAL"; exit 1; }

export PATH="${ANDROID_HOME:-$HOME/opt/android-sdk}/platform-tools:$PATH"
ADB="adb -s $SERIAL"
PKG=com.example.demoapp
FN=com.example.demoapp.appfunctions.MobileActionsFunctions
FAILS=0

pass() { echo "PASS  $*"; }
fail() { echo "FAIL  $*"; FAILS=$((FAILS + 1)); }

if $BUILD; then
    (cd "$ROOT/DemoApp" && ./gradlew -q assembleDebug) || exit 1
fi
$ADB install -r "$ROOT/DemoApp/app/build/outputs/apk/debug/app-debug.apk" >/dev/null || exit 1

records() { $ADB shell run-as $PKG cat shared_prefs/records.xml 2>/dev/null | sed 's/&quot;/"/g'; }
top_activity() { $ADB shell dumpsys activity activities | grep -m1 topResumedActivity; }
last_torch() { $ADB shell dumpsys media.camera | grep -m1 "Torch for camera"; }
reset() { $ADB shell am start -W -a $PKG.action.RESET -n $PKG/.MainActivity >/dev/null; }

# exec_fn NAME PARAMS_JSON -> prints the result JSON; sends the returned PendingIntent if LAUNCH.
exec_fn() {
    local extra=""
    $LAUNCH && extra="--pending-intent-path property/androidAppfunctionsReturnValue"
    $ADB shell "cmd app_function execute-app-function --package $PKG --function '$FN#$1' --parameters '$2' $extra"
}

# Bring back whatever was in front before we opened screens (the device is shared).
START_TOP="$(top_activity | grep -o '[a-zA-Z0-9_.]*/[a-zA-Z0-9_.$]*' | head -1)"

# 1. Exposed schemas == golden Mobile Actions tools (names, arg names, types, required, descriptions).
sleep 2  # give AppSearch a moment to index the freshly installed package
LISTING="$($ADB shell cmd app_function list-app-functions --package $PKG)"
if python3 -I - "$CONTRACT" "$LISTING" <<'PY'
import json, sys
golden = json.load(open(sys.argv[1]))["tools"][:7]
TYPES = {"string": 8}  # AppFunctionDataTypeMetadata.TYPE_STRING
want = {t["function"]["name"]: (
    t["function"]["description"],
    [(k, TYPES[v["type"]], k in t["function"]["parameters"].get("required", []), v["description"])
     for k, v in t["function"]["parameters"]["properties"].items()])
    for t in golden}
got = {}
for entry in json.loads(sys.argv[2])["com.example.demoapp"]:
    meta = entry["AppFunctionStaticMetadata-com.example.demoapp"]
    name = meta["functionId"][0].split("#", 1)[1]
    got[name] = (meta["description"][0],
                 [(p["name"][0], p["dataTypeMetadata"][0]["type"][0], p["isRequired"][0], p["description"][0])
                  for p in meta.get("parameters", [])])
bad = [n for n in sorted(set(want) | set(got)) if want.get(n) != got.get(n)]
for n in bad:
    print(f"  mismatch {n}:\n    golden {want.get(n)}\n    device {got.get(n)}")
print(f"  {len(got)} functions on device: {', '.join(sorted(got))}")
sys.exit(1 if bad else 0)
PY
then pass "list-app-functions: 7 functions match contract/prompt_contract.json"
else fail "list-app-functions does not match the golden tools"; fi

reset
[[ "$(records)" != *'"kind"'* ]] && pass "reset: no records" || fail "reset: records left: $(records)"

check_record() {  # NAME PARAMS EXPECTED_SUBSTRING SECTION
    exec_fn "$1" "$2" >/dev/null
    if [[ "$(records)" == *"$3"* ]]; then pass "$1: record saved ($3)"; else fail "$1: no record $3"; fi
    if $LAUNCH; then
        sleep 2
        local top; top="$(top_activity)"
        [[ "$top" == *"$PKG/.MainActivity"* ]] && pass "$1: PendingIntent opened the $4 results screen" \
            || fail "$1: top activity is $top"
    fi
}
check_record create_calendar_event '{"title":"Verify meeting","datetime":"2025-06-05T10:00:00"}' \
    '"title":"Verify meeting","datetime":"2025-06-05T10:00:00"' calendar
check_record send_email '{"to":"jane@example.com","subject":"Verify","body":"Hello"}' \
    '"to":"jane@example.com","subject":"Verify","body":"Hello"' email
check_record create_contact '{"first_name":"Jane","last_name":"Doe","phone_number":"010-1234-5678"}' \
    '"first_name":"Jane","last_name":"Doe","phone_number":"010-1234-5678"' contact

OUT="$(exec_fn show_map '{"query":"Seoul Station"}')"
if $LAUNCH; then
    sleep 3
    TOP="$(top_activity)"
    [[ "$TOP" == *maps* ]] && pass "show_map: map app opened ($TOP)" || fail "show_map: top activity is $TOP"
else
    [[ "$OUT" != *rror* ]] && pass "show_map: returned without error" || fail "show_map: $OUT"
fi

OUT="$(exec_fn turn_on_flashlight '{}')"
sleep 1
[[ "$OUT" == *"turned on"* && "$(last_torch)" == *"turned on"* ]] \
    && pass "turn_on_flashlight: torch on" || fail "turn_on_flashlight: $OUT / $(last_torch)"
OUT="$(exec_fn turn_off_flashlight '{}')"
sleep 1
[[ "$OUT" == *"turned off"* && "$(last_torch)" == *"turned off"* ]] \
    && pass "turn_off_flashlight: torch off" || fail "turn_off_flashlight: $OUT / $(last_torch)"

OUT="$(exec_fn open_wifi_settings '{}')"
if $LAUNCH; then
    sleep 2
    TOP="$(top_activity)"
    [[ "$TOP" == *WifiSettings* ]] && pass "open_wifi_settings: Wi-Fi settings opened" \
        || fail "open_wifi_settings: top activity is $TOP"
else
    [[ "$OUT" != *rror* ]] && pass "open_wifi_settings: returned without error" || fail "open_wifi_settings: $OUT"
fi

reset
[[ "$(records)" != *'"kind"'* ]] && pass "reset: all records cleared" || fail "reset: records left"
if $LAUNCH && [[ -n "$START_TOP" ]]; then $ADB shell am start -n "'$START_TOP'" >/dev/null; fi

echo "$FAILS failure(s)"
exit $((FAILS > 0))
