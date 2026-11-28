# Demo procedure (S24 Ultra, on-device agent)

How to run the demo from a clean PC shell: connect the phone over wireless adb, install the three apps,
put the final model on the phone, launch the agent with `run_privileged.sh`, run the scenarios, and reset
between runs. Final model: `~/models/term-project/export-r2-kd-int4-p1024-c2048/model.litertlm` (ticket 24, 25 layers,
int4, 1.12 GB, prefill 128/512/1024, cache 2048), on the phone as `r2-kd-int4-p1024-c2048.litertlm`. The first attempt's model is
`~/models/term-project/archive/adr-0003/export-r3-qat-int4/model.litertlm` (ticket 10).

All commands run from the repo root on the PC.

```bash
export JAVA_HOME=~/opt/jdk21 ANDROID_HOME=~/opt/android-sdk   # JDK 21 (Robolectric tests need it)
S=127.0.0.1:38721                                             # fixed local adb serial (step 1)
A="adb -s $S"
```

## 1. Wireless adb (over a personal Tailscale)

The PC reaches the phone through a second, user-space `tailscaled` on the phone's tailnet and a TCP
forwarder `ts-fwd.py LOCAL_PORT HOST REMOTE_PORT`, both in `~/.local/share/tailscale-personal/`.
Direct TCP from the host to the phone's Tailscale IP does not work.

1. Phone: on the charger, Tailscale on, Settings > Developer options > **Wireless debugging** on. That
   screen shows the connect `IP:port`; "Pair device with pairing code" shows a pairing port and code.
2. PC: user-space tailscaled running?
   ```bash
   D=~/.local/share/tailscale-personal
   tailscale --socket=$D/tailscaled.sock status | head -3
   # if not: setsid nohup /usr/sbin/tailscaled --tun=userspace-networking --statedir=$D \
   #           --socket=$D/tailscaled.sock --port=0 >> $D/tailscaled.log 2>&1 < /dev/null &
   ```
3. First time only (or after the phone forgot the PC): pair through a forwarder on the pairing port.
   ```bash
   (cd $D && setsid nohup python3 ts-fwd.py <pairport> <phone-ts-ip> <pairport> >> fwd-pair.log 2>&1 < /dev/null &)
   adb pair 127.0.0.1:<pairport> <code>
   ```
4. Forward the fixed local port 38721 to the phone's current connect port and connect:
   ```bash
   (cd $D && setsid nohup python3 ts-fwd.py 38721 <phone-ts-ip> <connport> >> fwd-conn.log 2>&1 < /dev/null &)
   adb connect $S && adb devices -l          # 127.0.0.1:38721  device  model:SM_S928N
   ```
   `offline` -> `adb disconnect $S; adb connect $S`. When the phone's connect port changes (Wi-Fi change,
   reboot), kill the old 38721 forwarder by PID (`ps aux | grep 'ts-fwd.py 38721'`) and start a new one.

The privileged agent lives on this connection: if adb drops, run step 4 and then step 4 below again.

## 2. Build and install the apps, push the model

`android/scripts/device_run.sh` does steps 2-4 in one go (build + install agent, ChatApp, DemoApp; push the
model into the agent's model dir; privileged launch):

```bash
android/scripts/device_run.sh -s $S                 # default -m = the final model
android/scripts/device_run.sh -s $S --no-build      # reinstall existing APKs only
```

By hand:

```bash
(cd android/ChatApp && ./gradlew -q :app:assembleDebug)
(cd android/DemoApp && ./gradlew -q :app:assembleDebug)
$A install -r android/ChatApp/app/build/outputs/apk/debug/app-debug.apk
$A install -r android/DemoApp/app/build/outputs/apk/debug/app-debug.apk
android/scripts/verify_demo_app.sh -s $S --no-build   # optional: the 7 DemoApp functions without a model (14 PASS)
```

Model: the agent lists `*.litertlm` in its own external files dir. The dir must be created by the app (a
dir made by adb is invisible to it) and the file must be world-readable.

```bash
M=~/models/term-project/export-r2-kd-int4-p1024-c2048/model.litertlm
F=r2-kd-int4-p1024-c2048.litertlm
DIR=/sdcard/Android/data/com.example.appfunctions.agent/files/models
$A shell ls -d $DIR || $A shell am start -W -n com.example.appfunctions.agent/.MainActivity   # creates it
# A copy on the phone is much faster than a 1.1 GB push over Tailscale, if the CLI dir already has it:
$A shell cp /data/local/tmp/litertlm/$F $DIR/ || $A push $M $DIR/$F
$A shell chmod 666 $DIR/$F
$A shell sha256sum $DIR/$F; sha256sum $M      # must match (8f982795af63...)
```

**Google Maps**: on this phone Google Maps had never been opened, so `show_map` first lands on its first-run
terms screen. Open Google Maps once by hand and accept the terms before the demo.

## 3. Launch the agent with `run_privileged.sh`

Runs from `android/agent/` (relative APK paths). Builds the APK if missing (`-b` forces a rebuild), installs
it, and starts it through `ShellIdentityInstrumentation`; the `am instrument` process keeps running.

```bash
(cd android/agent && ./run_privileged.sh -s $S)
```

On the phone, once per install (settings persist):
- **Settings** tab: **Progressive tool disclosure OFF**. With it on, the orchestrator passes only discovery
  tools, no demo function maps, and every call fails.
- **Agent Demo** tab: model dropdown -> `r2-kd-int4-p1024-c2048.litertlm [GPU]` (`[CPU]` works too, but slower).
  The model list is read when Agent Demo loads: restart the agent after pushing a model.

## 4. Run the scenarios

- Each scenario in a **new thread** (`+` top right), so earlier turns are not in the prompt. The model's
  cache is 2048 tokens and the system message alone is ~1.5k, so a thread holds about 3 short tool round
  trips; past that the turn fails with "Maximum kv-cache size reached" or "Input token ids are too long".
- **No `@App` prefix**: a prefix passes only that app's functions, so cross-app calls fail.
- Functions that return a PendingIntent (calendar, email, contact, map, Wi-Fi, ChatApp `makeCall`) end the
  turn with "I can perform this action for you..." and a **"Yes, go ahead"** button; tap it to open the
  screen. Calendar/email/contact records are saved when the function runs, before the tap.
- **Never run `uiautomator dump`** while the agent runs: it takes over UiAutomation and the agent shows
  "Missing Privileged Access" on its next launch. Look with `screencap`, drive with `input tap/text`.
  Coordinates (1080x2340): new thread (965,220), input (400,1855), send with keyboard open (954,1173).
- Logs (prompt turn, raw output, parsed calls, tool results):
  `$A logcat -s LiteRtLmProvider LiteRtLmModelRunner AgentOrchestrator`
- Recording: `$A shell screenrecord --time-limit 180 /sdcard/demo-NN.mp4` (max 180 s per file), then
  `$A pull /sdcard/demo-NN.mp4 ~/models/term-project/demo-recordings/` (kept out of git).

Instructions used in ticket 12 (one per demo function, then cross-app; same phrasing style as the
synthetic data; names from ChatApp's static contact list: Alice Smith, Bob Johnson (x2), Charlie Brown,
David Wilson, Eve Davis, Frank Miller):

| # | function(s) | instruction |
|---|---|---|
| 1 | create_calendar_event | Add a calendar event Team Sync tomorrow at 3 PM |
| 2 | send_email | Send an email to jane.doe@example.com with the subject "Lunch" saying "See you at noon." |
| 3 | create_contact | Create a contact for Minji Kim with phone number 010-1234-5678 |
| 4 | show_map | Show Seoul Station on the map |
| 5 | turn_on_flashlight | Turn on the flashlight |
| 6 | turn_off_flashlight | Turn off the flashlight |
| 7 | open_wifi_settings | Open the Wi-Fi settings |
| 8 | searchContacts | Look up Alice Smith on ChatApp |
| 9 | searchContacts -> sendMessage | Text Alice Smith "I am running late" |
| 10 | searchContacts -> makeCall | Call Charlie Brown |
| X1 | searchContacts -> send_email | Look up Alice Smith on ChatApp and send them an email with the subject "Trip itinerary" saying "Let me know what you think." |
| X2 | searchContacts -> create_contact | Save Eve Davis from ChatApp to my phone contacts |
| X3 | turn_on_flashlight + searchContacts -> makeCall | Turn on the flashlight and call David Wilson on ChatApp |
| X4 | searchContacts -> sendMessage + create_calendar_event | Please text Frank Miller on ChatApp saying "I'll bring the snacks", and put Project Review on my calendar today at 7:30 PM |

## 5. Reset between runs

```bash
$A shell am start -a com.example.demoapp.action.RESET -n com.example.demoapp/.MainActivity   # DemoApp records
$A shell run-as com.example.demoapp cat shared_prefs/records.xml                            # check: empty
$A shell dumpsys media.camera | grep -m1 "Torch for camera"                                  # flashlight off?
$A shell am force-stop com.example.chatapp      # ChatApp: sent messages are in memory only
```
Agent: start a new thread. If it got stuck, force-stop it and run step 3 again.

## On-device eval (demo test set)

Runs each eval prompt on the phone's GPU the way the agent app runs the model (the instrumented test
`DeviceEvalTest`: one engine load, a new LiteRT-LM session per row, raw prompt, greedy, streamed) and compares
with the PC fake-quant result on the same rows. The same run records each row's TTFT (time to the first streamed
chunk), latency (to the end of the answer), throughput, decode speed and the app process RSS, plus the engine
load time. It stops the agent app and first waits until the phone is cool (battery <= 33 C, thermal status 0).

The agent app and its test APK must be installed (once, and after changing the test):

```bash
cd android/agent
JAVA_HOME=~/opt/jdk21 ./gradlew assembleStandardDebug assembleStandardDebugAndroidTest
adb install -r app/build/outputs/apk/standard/debug/app-standard-debug.apk
adb install -r app/build/outputs/apk/androidTest/standard/debug/app-standard-debug-androidTest.apk
```

```bash
cd evaluation
uv run python -m toolcall_eval.device --model ~/models/term-project/export-r2-kd-int4-p1024-c2048/model.litertlm \
    --variant r2-kd-int4-p1024-c2048 --stride 10 --pc-variant r2-kd-int4 --max-num-tokens 2048
# -> results/r2-kd-int4-p1024-c2048-device-gpu/demo_test.json (+ .predictions.jsonl), with perf and pc_comparison blocks
# --stride 10 runs every 10th row (102 rows, all kinds, ~7 s/row); without it all 1015 rows.
# --max-num-tokens: the engine's token limit (default 4096); the export's cache length caps it anyway.
```
The model and prompts go to the app's external files dir; the test runs detached and writes its results to the
app's internal storage (read with `run-as`), so a dropped adb doesn't stop it and rerunning the command resumes.

Before 2026-11-28 the on-device eval ran the LiteRT-LM CLI (`litert_lm_advanced_main`) per row. Its outputs are
the same, but its TTFT was about twice the app's on the same prompts, so CLI timings are not reported.
