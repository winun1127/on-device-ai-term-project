#!/bin/bash
# Verify the CalendarApp (ticket 16) on a device: build+install, check that the 4 exposed
# AppFunctions match contract/prompt_contract.json, run each one with
# `cmd app_function execute-app-function`, check its effect through list_calendar_events
# (byte-equal to the golden tool result), check that an unknown event_id fails without killing
# the app, then reset to the sample events.
#
# Usage: android/scripts/verify_calendar_app.sh [-s SERIAL] [--no-build] [--no-launch]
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
PKG=com.example.calendarapp
FN=com.example.calendarapp.appfunctions.CalendarFunctions
FAILS=0

pass() { echo "PASS  $*"; }
fail() { echo -e "FAIL  $*"; FAILS=$((FAILS + 1)); }

if $BUILD; then
    (cd "$ROOT/CalendarApp" && ./gradlew -q assembleDebug) || exit 1
fi
$ADB install -r "$ROOT/CalendarApp/app/build/outputs/apk/debug/app-debug.apk" >/dev/null || exit 1

top_activity() { $ADB shell dumpsys activity activities | grep -m1 topResumedActivity; }
reset() { $ADB shell am start -W -a $PKG.action.RESET -n $PKG/.MainActivity >/dev/null; }

# exec_fn NAME PARAMS_JSON [launch] -> prints the result JSON (or the error); sends the returned
# PendingIntent if "launch" is given and LAUNCH.
exec_fn() {
    local extra=""
    if [[ "${3:-}" == launch ]] && $LAUNCH; then
        # Leave the event list first, so check_opened sees the screen the PendingIntent opened.
        $ADB shell input keyevent KEYCODE_HOME
        sleep 1
        extra="--pending-intent-path property/androidAppfunctionsReturnValue"
    fi
    $ADB shell "cmd app_function execute-app-function --package $PKG --function '$FN#$1' --parameters '$2' $extra" 2>&1
}

# list DATE -> prints the raw string list_calendar_events returned.
list() {
    exec_fn list_calendar_events "{\"date\":\"$1\"}" \
        | python3 -I -c 'import json,sys; sys.stdout.write(json.load(sys.stdin)["androidAppfunctionsReturnValue"][0])'
}

check_opened() {  # NAME
    $LAUNCH || return 0
    sleep 2
    local top; top="$(top_activity)"
    [[ "$top" == *"$PKG/.MainActivity"* ]] && pass "$1: PendingIntent opened the event list" \
        || fail "$1: top activity is $top"
}

# Bring back whatever was in front before we opened screens (the device is shared).
START_TOP="$(top_activity | grep -o '[a-zA-Z0-9_.]*/[a-zA-Z0-9_.$]*' | head -1)"

# 1. Exposed schemas == golden CalendarApp tools (names, arg names, types, required, descriptions).
sleep 2  # give AppSearch a moment to index the freshly installed package
LISTING="$($ADB shell cmd app_function list-app-functions --package $PKG)"
if python3 -I - "$CONTRACT" "$LISTING" "$FN" <<'PY'
import json, sys
NAMES = ["create_calendar_event", "list_calendar_events", "update_calendar_event", "delete_calendar_event"]
TYPES = {"string": 8}  # AppFunctionDataTypeMetadata.TYPE_STRING
golden = [t["function"] for t in json.load(open(sys.argv[1]))["tools"] if t["function"]["name"] in NAMES]
want = {f["name"]: (
    f"{sys.argv[3]}#{f['name']}", f["description"],
    [(k, TYPES[v["type"]], k in f["parameters"].get("required", []), v["description"])
     for k, v in f["parameters"]["properties"].items()])
    for f in golden}
got = {}
for entry in json.loads(sys.argv[2])["com.example.calendarapp"]:
    meta = entry["AppFunctionStaticMetadata-com.example.calendarapp"]
    fid = meta["functionId"][0]
    got[fid.split("#", 1)[1]] = (fid, meta["description"][0],
        [(p["name"][0], p["dataTypeMetadata"][0]["type"][0], p["isRequired"][0], p["description"][0])
         for p in meta.get("parameters", [])])
bad = [n for n in sorted(set(want) | set(got)) if want.get(n) != got.get(n)]
for n in bad:
    print(f"  mismatch {n}:\n    golden {want.get(n)}\n    device {got.get(n)}")
print(f"  {len(got)} functions on device: {', '.join(sorted(got))}")
sys.exit(1 if bad or len(want) != 4 else 0)
PY
then pass "list-app-functions: 4 functions match contract/prompt_contract.json"
else fail "list-app-functions does not match the golden tools"; fi

# 2. After a reset, tomorrow's sample events are the golden tool result of ticket 15 byte for
#    byte (the golden case is dated 2026-12-02 = "tomorrow" of its 2026-12-01 "now").
reset
TODAY="$($ADB shell date +%F | tr -d '\r')"
TOMORROW="$(date -d "$TODAY +1 day" +%F)"
GOLDEN="$(python3 -I - "$CONTRACT" <<'PY'
import json, sys
case = next(c for c in json.load(open(sys.argv[1]))["cases"] if c["id"] == "update_calendar_event_after_list")
sys.stdout.write(next(m["content"] for m in case["messages"] if m["role"] == "tool"))
PY
)"
WANT="${GOLDEN//2026-12-02/$TOMORROW}"
GOT="$(list "$TOMORROW")"
[[ "$GOT" == "$WANT" ]] && pass "list_calendar_events($TOMORROW): byte-equal to the golden tool result" \
    || fail "list_calendar_events($TOMORROW):\n    want $WANT\n    got  $GOT"
GOT="$(list "$TODAY")"
[[ "$GOT" == *'"title": "Team standup"'*'"title": "Lunch with Jisoo"'* ]] \
    && pass "list_calendar_events($TODAY): today's sample events" || fail "list_calendar_events($TODAY): $GOT"

# 3. create / update / delete, each checked through list_calendar_events.
exec_fn create_calendar_event "{\"title\":\"Verify meeting\",\"datetime\":\"${TOMORROW}T10:00:00\"}" launch >/dev/null
GOT="$(list "$TOMORROW")"
[[ "$GOT" =~ ^\[\{\"event_id\":\ \"[0-9a-f]{8}\",\ \"title\":\ \"Verify\ meeting\",\ \"datetime\":\ \"${TOMORROW}T10:00:00\"\},\ \{\"event_id\":\ \"3f9a1c2e\" ]] \
    && pass "create_calendar_event: new event listed first with an 8-hex ID" || fail "create_calendar_event: $GOT"
check_opened create_calendar_event

exec_fn update_calendar_event "{\"event_id\":\"3f9a1c2e\",\"datetime\":\"${TOMORROW}T16:00:00\"}" launch >/dev/null
GOT="$(list "$TOMORROW")"
[[ "$GOT" == *"{\"event_id\": \"3f9a1c2e\", \"title\": \"Meeting with Mina\", \"datetime\": \"${TOMORROW}T16:00:00\"}"* \
    && "$GOT" != *"${TOMORROW}T14:00:00"* ]] \
    && pass "update_calendar_event: only the datetime changed" || fail "update_calendar_event: $GOT"
check_opened update_calendar_event

exec_fn delete_calendar_event '{"event_id":"b07d4e81"}' launch >/dev/null
GOT="$(list "$TOMORROW")"
[[ "$GOT" != *b07d4e81* && "$GOT" == *3f9a1c2e* ]] \
    && pass "delete_calendar_event: Dentist removed" || fail "delete_calendar_event: $GOT"
check_opened delete_calendar_event

# 4. Unknown event_id: AppFunction error, the app keeps running and nothing changes.
PID="$($ADB shell pidof $PKG | tr -d '\r')"
BEFORE="$(list "$TOMORROW")"
OUT_U="$(exec_fn update_calendar_event '{"event_id":"deadbeef","title":"X"}')"
OUT_D="$(exec_fn delete_calendar_event '{"event_id":"deadbeef"}')"
[[ "$OUT_U" == *AppFunctionException*deadbeef* && "$OUT_D" == *AppFunctionException*deadbeef* ]] \
    && pass "unknown event_id: update/delete fail with an AppFunction error" || fail "unknown event_id: $OUT_U / $OUT_D"
[[ -n "$PID" && "$($ADB shell pidof $PKG | tr -d '\r')" == "$PID" && "$(list "$TOMORROW")" == "$BEFORE" ]] \
    && pass "unknown event_id: app still running (pid $PID), events unchanged" || fail "unknown event_id: app died or events changed"

# 5. Reset back to the sample events.
reset
[[ "$(list "$TOMORROW")" == "$WANT" ]] && pass "reset: sample events restored" || fail "reset: $(list "$TOMORROW")"
if $LAUNCH && [[ -n "$START_TOP" ]]; then $ADB shell am start -n "'$START_TOP'" >/dev/null; fi

echo "$FAILS failure(s)"
exit $((FAILS > 0))
