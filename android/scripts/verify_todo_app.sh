#!/bin/bash
# Verify the TodoApp (ticket 17) on a device: build+install, check that the 5 exposed AppFunctions
# match contract/prompt_contract.json, run each one with `cmd app_function execute-app-function`,
# check its effect through list_tasks (byte-exact against the golden tool result), then reset to the
# sample tasks.
#
# Usage: android/scripts/verify_todo_app.sh [-s SERIAL] [--no-build] [--no-launch]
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
PKG=com.example.todoapp
FN=com.example.todoapp.appfunctions.TodoFunctions
FAILS=0

pass() { echo "PASS  $*"; }
fail() { echo "FAIL  $*"; FAILS=$((FAILS + 1)); }

if $BUILD; then
    (cd "$ROOT/TodoApp" && ./gradlew -q assembleDebug) || exit 1
fi
$ADB install -r "$ROOT/TodoApp/app/build/outputs/apk/debug/app-debug.apk" >/dev/null || exit 1

top_activity() { $ADB shell dumpsys activity activities | grep -m1 topResumedActivity; }
reset() { $ADB shell am start -W -a $PKG.action.RESET -n $PKG/.MainActivity >/dev/null; }

# exec_fn NAME PARAMS_JSON [launch] -> prints the raw command output; sends the PendingIntent if asked.
exec_fn() {
    local extra=""
    [[ "${3:-}" == launch ]] && $LAUNCH && extra="--pending-intent-path property/androidAppfunctionsReturnValue"
    $ADB shell "cmd app_function execute-app-function --package $PKG --function '$FN#$1' --parameters '$2' $extra" 2>&1
}

# list_tasks -> prints the returned string exactly (no trailing newline).
list_tasks() {
    exec_fn list_tasks '{}' | python3 -I -c 'import json,sys; sys.stdout.write(json.load(sys.stdin)["androidAppfunctionsReturnValue"][0])'
}

# python_json PY_LIST_LITERAL -> json.dumps(list, ensure_ascii=False), the golden tool result format.
python_json() { python3 -I -c 'import json,sys; sys.stdout.write(json.dumps(eval(sys.argv[1]), ensure_ascii=False))' "$1"; }

check_screen() {  # NAME
    if $LAUNCH; then
        sleep 2
        local top; top="$(top_activity)"
        [[ "$top" == *"$PKG/.MainActivity"* ]] && pass "$1: PendingIntent opened the task screen" \
            || fail "$1: top activity is $top"
    fi
}

# Bring back whatever was in front before we opened screens (the device is shared).
START_TOP="$(top_activity | grep -o '[a-zA-Z0-9_.]*/[a-zA-Z0-9_.$]*' | head -1)"

# 1. Exposed schemas == golden TodoApp tools (names, arg names, types, required, descriptions).
sleep 2  # give AppSearch a moment to index the freshly installed package
LISTING="$($ADB shell cmd app_function list-app-functions --package $PKG)"
if python3 -I - "$CONTRACT" "$LISTING" <<'PY'
import json, sys
NAMES = {"create_task", "list_tasks", "update_task", "complete_task", "delete_task"}
TYPES = {"string": 8}  # AppFunctionDataTypeMetadata.TYPE_STRING
golden = [t for t in json.load(open(sys.argv[1]))["tools"] if t["function"]["name"] in NAMES]
want = {t["function"]["name"]: (
    "com.example.todoapp.appfunctions.TodoFunctions#" + t["function"]["name"],
    t["function"]["description"],
    [(k, TYPES[v["type"]], k in t["function"]["parameters"].get("required", []), v["description"])
     for k, v in t["function"]["parameters"]["properties"].items()])
    for t in golden}
got = {}
for entry in json.loads(sys.argv[2])["com.example.todoapp"]:
    meta = entry["AppFunctionStaticMetadata-com.example.todoapp"]
    fid = meta["functionId"][0]
    got[fid.split("#", 1)[1]] = (fid, meta["description"][0],
                 [(p["name"][0], p["dataTypeMetadata"][0]["type"][0], p["isRequired"][0], p["description"][0])
                  for p in meta.get("parameters", [])])
bad = [n for n in sorted(set(want) | set(got)) if want.get(n) != got.get(n)]
for n in bad:
    print(f"  mismatch {n}:\n    golden {want.get(n)}\n    device {got.get(n)}")
print(f"  {len(got)} functions on device: {', '.join(sorted(got))}")
sys.exit(1 if bad or len(want) != 5 else 0)
PY
then pass "list-app-functions: 5 functions match contract/prompt_contract.json"
else fail "list-app-functions does not match the golden tools"; fi

# 2. Reset -> the 5 sample tasks.
SAMPLE='[{"task_id": "5c2e9b70", "title": "Buy milk", "due_date": "2026-12-01"},
 {"task_id": "e41a07d3", "title": "Pay rent", "due_date": "2026-12-03"},
 {"task_id": "9d6f3a15", "title": "Call the plumber", "due_date": None},
 {"task_id": "b83d4c21", "title": "Return the library books", "due_date": "2026-12-05"},
 {"task_id": "07fa62e8", "title": "Renew passport", "due_date": None}]'
reset
[[ "$(list_tasks)" == "$(python_json "$SAMPLE")" ]] && pass "reset + list_tasks: the 5 sample tasks" \
    || fail "reset + list_tasks: $(list_tasks)"

# 3. complete_task + delete_task on the two extra samples -> list_tasks == golden tool result, byte-exact.
GOLDEN="$(python3 -I -c '
import json, sys
case = next(c for c in json.load(open(sys.argv[1]))["cases"] if c["id"] == "complete_task_after_list")
sys.stdout.write(next(m["content"] for m in case["messages"] if m["role"] == "tool"))' "$CONTRACT")"
exec_fn complete_task '{"task_id":"b83d4c21"}' launch >/dev/null
check_screen complete_task
exec_fn delete_task '{"task_id":"07fa62e8"}' launch >/dev/null
check_screen delete_task
[[ "$(list_tasks)" == "$GOLDEN" ]] && pass "complete_task + delete_task: list_tasks == golden tool result (byte-exact)" \
    || fail "list_tasks != golden: got $(list_tasks) / golden $GOLDEN"

# 4. create_task (with and without due date).
exec_fn create_task '{"title":"Verify task","due_date":"2026-12-10"}' launch >/dev/null
check_screen create_task
exec_fn create_task '{"title":"Verify undated"}' >/dev/null
OUT="$(list_tasks)"
python3 -I - "$OUT" <<'PY' && pass "create_task: new tasks listed with 8-hex IDs" || fail "create_task: $OUT"
import json, re, sys
tasks = json.loads(sys.argv[1])
new = [(t["title"], t["due_date"]) for t in tasks[3:]]
ok = new == [("Verify task", "2026-12-10"), ("Verify undated", None)] and all(re.fullmatch("[0-9a-f]{8}", t["task_id"]) for t in tasks)
sys.exit(0 if ok else 1)
PY

# 5. update_task changes only the passed field.
exec_fn update_task '{"task_id":"e41a07d3","due_date":"2026-12-04"}' launch >/dev/null
check_screen update_task
[[ "$(list_tasks)" == *'{"task_id": "e41a07d3", "title": "Pay rent", "due_date": "2026-12-04"}'* ]] \
    && pass "update_task: due date changed, title kept" || fail "update_task: $(list_tasks)"

# 6. complete_task / delete_task drop the task from list_tasks.
exec_fn complete_task '{"task_id":"5c2e9b70"}' >/dev/null
[[ "$(list_tasks)" != *5c2e9b70* ]] && pass "complete_task: completed task left out of list_tasks" \
    || fail "complete_task: $(list_tasks)"
exec_fn delete_task '{"task_id":"9d6f3a15"}' >/dev/null
[[ "$(list_tasks)" != *9d6f3a15* ]] && pass "delete_task: deleted task gone" || fail "delete_task: $(list_tasks)"

# 7. Unknown task_id -> AppFunction error (ERROR_ELEMENT_NOT_FOUND = 1500), nothing changed.
BEFORE="$(list_tasks)"
OUT="$(exec_fn complete_task '{"task_id":"deadbeef"}')"
[[ "$OUT" == *"code 1500"* && "$(list_tasks)" == "$BEFORE" ]] \
    && pass "unknown task_id: element-not-found error" || fail "unknown task_id: $OUT"

# 8. Reset back to the sample tasks.
reset
[[ "$(list_tasks)" == "$(python_json "$SAMPLE")" ]] && pass "reset: back to the 5 sample tasks" || fail "reset: $(list_tasks)"
if $LAUNCH && [[ -n "$START_TOP" ]]; then $ADB shell am start -n "'$START_TOP'" >/dev/null; fi

echo "$FAILS failure(s)"
exit $((FAILS > 0))
