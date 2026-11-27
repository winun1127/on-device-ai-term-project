"""Measure a .litertlm on the phone over (wireless) adb with the real demo prompt.

    cd compression
    uv run python device/measure.py MODEL.litertlm --name tuned-base-int4 [--backends cpu gpu] [--runs 10]

Renders the golden 10-tool system prompt + one user turn with the Python renderer, pushes the
LiteRT-LM CLI, the model and the prompt to /data/local/tmp/litertlm, runs
`litert_lm_advanced_main --benchmark --num_iterations=RUNS` once per backend (one engine load,
RUNS fresh sessions, like the app), and writes to OUT (default runs/device/):
  logs/<name>.<backend>.log   raw CLI log
  <name>.<backend>.json       conditions, per-run metrics, medians
  summary.md                  table over every <name>.<backend>.json in OUT
"""

import argparse
import json
import os
import subprocess
import time
from datetime import datetime
from pathlib import Path

from transformers import AutoTokenizer

from toolcall_slm import device_bench
from toolcall_slm.prompt_contract import render_prompt

HERE = Path(__file__).resolve().parent
AGENT_APP = "com.example.appfunctions.agent"  # demo agent app; holds memory if left running
DEV_DIR = "/data/local/tmp/litertlm"
USER_TURN = "Search ChatApp contacts for Alice, then message her that I am running late."
NOW = "2026-11-27T10:00:00"


def adb(serial: str, *args: str, check: bool = True, timeout: float | None = None) -> str:
    adb_bin = os.environ.get("ADB", str(Path.home() / ".local/bin/adb"))
    try:
        out = subprocess.run([adb_bin, "-s", serial, *args], capture_output=True, text=True, check=check, timeout=timeout)
    except subprocess.TimeoutExpired:
        if check:
            raise
        return ""
    return out.stdout + out.stderr


def device_state(serial: str) -> dict:
    sh = lambda cmd: adb(serial, "shell", cmd, check=False, timeout=60).strip()  # noqa: E731
    battery = {}
    for line in sh("dumpsys battery").splitlines():
        key, _, value = line.strip().partition(": ")
        if key in ("AC powered", "USB powered", "Wireless powered", "level", "temperature", "status"):
            battery[key] = value
    return {
        "time": datetime.now().isoformat(timespec="seconds"),
        "model": sh("getprop ro.product.model"),
        "soc": sh("getprop ro.soc.model"),
        "android": sh("getprop ro.build.version.release"),
        "build": sh("getprop ro.build.display.id"),
        "battery": battery,
        "thermal_status": sh("dumpsys thermalservice | grep -m1 'Thermal Status'"),
        "screen": sh("dumpsys power | grep 'mWakefulness='"),
        "mem_available": sh("grep MemAvailable /proc/meminfo"),
        "agent_app": device_bench.app_state(sh(f"pidof {AGENT_APP}")),
    }


def cool_down(serial: str, cool_to: float, max_min: float) -> dict:
    """Wait until the phone is cool, so every configuration starts from the same thermal state."""
    start = time.time()
    while True:
        state = device_state(serial)
        temp = int(state["battery"].get("temperature", "999")) / 10
        cool = temp <= cool_to and state["thermal_status"].endswith(": 0")
        waited = (time.time() - start) / 60
        if cool or waited >= max_min:
            return {"battery_c": temp, "thermal_status": state["thermal_status"], "waited_min": round(waited, 1), "reached": cool}
        time.sleep(60)


def write_summary_table(out: Path) -> None:
    rows = [json.loads(p.read_text()) for p in sorted(out.glob("*.json"))]
    lines = [
        "| model | backend | file MB | TTFT s | prefill tok/s | decode tok/s | peak RAM MB | prompt tok | output tok | runs |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        m = r["median"]
        lines.append(
            f"| {r['name']} | {r['backend']} | {r['file_bytes'] / 1e6:.0f} | {m['ttft_s']:.2f} | "
            f"{m['prefill_tok_s']:.1f} | {m['decode_tok_s']:.2f} | {m['peak_ram_mb']:.0f} | "
            f"{m['prefill_tokens']:.0f} | {m['decode_tokens']:.0f} | {m['num_runs']} |"
        )
    (out / "summary.md").write_text("Medians; see each <name>.<backend>.json for conditions.\n\n" + "\n".join(lines) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("model", type=Path)
    ap.add_argument("--name", required=True)
    ap.add_argument("--backends", nargs="+", default=["cpu", "gpu"])
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--max-output-tokens", type=int, default=128)
    ap.add_argument("--serial", default=os.environ.get("SERIAL", "127.0.0.1:38721"))
    ap.add_argument("--bin-dir", type=Path, default=Path.home() / "models/term-project/tools/litert_lm_android_arm64")
    ap.add_argument("--tokenizer", default=str(Path.home() / "models/term-project/tuned-base"))
    ap.add_argument("--out", type=Path, default=HERE.parent / "runs" / "device")
    ap.add_argument("--cool-to", type=float, default=33.0, help="wait for battery temp <= this (C) and thermal status 0")
    ap.add_argument("--cool-max-min", type=float, default=30.0, help="give up waiting after this many minutes")
    args = ap.parse_args()

    (args.out / "logs").mkdir(parents=True, exist_ok=True)
    messages = [{"role": "user", "content": USER_TURN}]
    prompt = render_prompt(messages, datetime.fromisoformat(NOW))
    prompt_tokens = len(AutoTokenizer.from_pretrained(args.tokenizer)(prompt)["input_ids"])
    prompt_file = args.out / "logs" / "bench_prompt.txt"
    prompt_file.write_text(prompt)

    dev_model = f"{DEV_DIR}/{args.name}.litertlm"
    adb(args.serial, "shell", f"mkdir -p {DEV_DIR}")
    adb(args.serial, "push", "--sync", f"{args.bin_dir}/.", f"{DEV_DIR}/")
    adb(args.serial, "shell", f"chmod +x {DEV_DIR}/litert_lm_advanced_main")
    print(adb(args.serial, "push", "--sync", str(args.model), dev_model).strip().splitlines()[-1])
    adb(args.serial, "push", str(prompt_file), f"{DEV_DIR}/bench_prompt.txt")

    for backend in args.backends:
        flags = [
            f"--backend={backend}",
            f"--model_path={dev_model}",
            f"--input_prompt_file={DEV_DIR}/bench_prompt.txt",
            "--use_session=true",  # raw prompt, no template added (as LiteRtLmModelRunner does)
            "--async=false",
            "--benchmark=true",
            f"--num_iterations={args.runs}",
            f"--max_output_tokens={args.max_output_tokens}",
            "--sampler_top_k=1",  # greedy, as in the app
            "--report_peak_memory_footprint=true",
        ]
        cmd = f"cd {DEV_DIR} && LD_LIBRARY_PATH={DEV_DIR} ./litert_lm_advanced_main " + " ".join(flags)
        cooled = cool_down(args.serial, args.cool_to, args.cool_max_min)
        before = device_state(args.serial)
        print(f"== {args.name} {backend}: {args.runs} runs", flush=True)
        # Run detached with the log on the device, so a dropped wireless adb neither kills nor loses the run.
        dev_log = f"{DEV_DIR}/{args.name}.{backend}.log"
        busy = adb(args.serial, "shell", "pidof litert_lm_advanced_main litert_lm_main", check=False).strip()
        if busy:
            raise SystemExit(f"another LiteRT-LM CLI is running on the device (pids {busy}); timings would be off")
        # Idempotent launch: the run holds a mkdir lock, so a replayed adb command (seen over the forwarder) exits.
        lock = f"{DEV_DIR}/bench.lock"
        adb(args.serial, "shell", f"rm -rf {lock} {dev_log}.done")
        run = f"mkdir {lock} 2>/dev/null || exit 0; ({cmd}) > {dev_log} 2>&1; touch {dev_log}.done; rmdir {lock}"
        adb(args.serial, "shell", f"nohup sh -c '{run}' >/dev/null 2>&1 &")
        while "BENCH_FINISHED" not in adb(args.serial, "shell", f"test -e {dev_log}.done && echo BENCH_FINISHED", check=False, timeout=60):
            time.sleep(30)
        after = device_state(args.serial)
        pc_log = args.out / "logs" / f"{args.name}.{backend}.log"
        adb(args.serial, "pull", dev_log, str(pc_log))
        log = pc_log.read_text()

        runs = device_bench.parse_log(log)
        if len(runs) != args.runs:
            raise SystemExit(f"expected {args.runs} runs in the log, got {len(runs)}: see logs/{args.name}.{backend}.log")
        output = log.split("output: ")[-1].split("\nI0000")[0].strip() if "output: " in log else None
        result = {
            "name": args.name,
            "backend": backend,
            "model_file": str(args.model),
            "file_bytes": args.model.stat().st_size,
            "conditions": {
                "user_turn": USER_TURN,
                "now": NOW,
                "prompt_tokens_pc_tokenizer": prompt_tokens,
                "max_output_tokens": args.max_output_tokens,
                "sampling": "greedy (top_k=1; temperature has no effect)",
                "runs": "one engine load, then N fresh sessions (prefill + decode each); medians over N",
                "peak_ram": "process peak RSS (getrusage), includes the model load",
                "command": cmd,
                "cool_down": cooled,
                "device_before": before,
                "device_after": after,
            },
            "last_output": output,
            "median": device_bench.summarize(runs),
            "runs": runs,
        }
        (args.out / f"{args.name}.{backend}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
        print(json.dumps(result["median"]), flush=True)

    write_summary_table(args.out)


if __name__ == "__main__":
    main()
