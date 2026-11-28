"""Run the demo test set on the phone with a .litertlm, the way the app runs it, and compare it with a PC result.

    cd evaluation
    uv run python -m toolcall_eval.device --model ~/models/term-project/export-<variant>/model.litertlm \\
        --variant <variant> --pc-variant <variant> --stride 10

Each row's prompt (the same Python rendering as the PC eval) is run on the phone's GPU by the agent app's
instrumented test `DeviceEvalTest` (android/agent): one engine load, then a new LiteRT-LM session per row with the
raw prompt, greedy, streamed, the way the app's LiteRtLmModelRunner calls the model. So the timings are the ones a
user of the app waits for. The agent app and its test APK must be installed (see docs/demo.md).

The test runs detached on the phone and appends one line per row to the app's internal storage, so a dropped
wireless adb doesn't kill the run; rerunning the same command resumes. The phone is cooled before the run starts.
Scoring is the PC harness's (`run_eval`), so the result files have the PC format:

    results/<variant>-device-gpu/demo_test.json (+ .predictions.jsonl)

plus `device` (conditions), `perf` (summary over the rows, see summarize_perf) and, with --pc-variant,
`pc_comparison` (see compare_with_pc). Each prediction line also has the row's `perf` (see row_perf).
"""

import argparse
import hashlib
import json
import os
import statistics
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

APP = "com.example.appfunctions.agent"
RUNNER = f"{APP}.test/androidx.test.runner.AndroidJUnitRunner"
TEST_CLASS = f"{APP}.data.litertlm.DeviceEvalTest"
APP_FILES = f"/sdcard/Android/data/{APP}/files"  # the app's external files dir: models and prompts
BACKEND = "gpu"
EVAL_SET = "demo_test"
PERF_KEYS = [
    "latency_s", "cold_latency_s", "throughput_tok_s", "ttft_s", "prefill_tok_s", "decode_tok_s",
    "prefill_tokens", "decode_tokens", "rss_mb", "peak_rss_mb", "battery_c",
]


def row_perf(line: dict, prompt_tokens: int, output_tokens: int, load_s: float) -> dict | None:
    """Speed and memory of one row from its DeviceEvalTest line; None when the row failed or streamed nothing.

    - ttft_s: prompt in -> first streamed chunk; latency_s: prompt in -> end of the answer (no model load, the app
      loads the model once); cold_latency_s: model load + latency_s, the first answer after the app starts
    - prefill_tok_s = prompt tokens / ttft_s; decode_tok_s = (output tokens - 1) / (latency_s - ttft_s);
      throughput_tok_s = (prompt + output tokens) / latency_s. Token counts are the PC tokenizer's.
    - rss_mb / peak_rss_mb: the app process's VmRSS / VmHWM after the row (engine loaded; on GPU the weights in GPU
      memory are not all in it)
    """
    if line.get("error") or line["ttft_ms"] < 0:
        return None
    ttft_s, latency_s = line["ttft_ms"] / 1000, line["latency_ms"] / 1000
    decode_s = latency_s - ttft_s
    return {
        "latency_s": round(latency_s, 3),
        "cold_latency_s": round(load_s + latency_s, 3),
        "throughput_tok_s": round((prompt_tokens + output_tokens) / latency_s, 2),
        "ttft_s": round(ttft_s, 3),
        "prefill_tokens": prompt_tokens,
        "prefill_tok_s": round(prompt_tokens / ttft_s, 2),
        "decode_tokens": output_tokens,
        "decode_s": round(decode_s, 3),
        "decode_tok_s": round((output_tokens - 1) / decode_s, 2) if output_tokens > 1 and decode_s > 0 else None,
        "rss_mb": round(line["rss"]["vm_rss_mb"], 1),
        "peak_rss_mb": round(line["rss"]["vm_hwm_mb"], 1),
        "battery_c": line["before"]["battery_c"],
        "thermal_status": line["before"]["thermal_status"],
    }


def summarize_perf(perfs: list[dict | None]) -> dict:
    """Median, p90 and max of each PERF_KEYS metric over the rows that have a perf."""
    rows = [p for p in perfs if p]
    summary: dict = {"n": len(rows), "median": {}, "p90": {}, "max": {}}
    for key in PERF_KEYS:
        values = [p[key] for p in rows if p.get(key) is not None]
        if not values:
            continue
        summary["median"][key] = round(statistics.median(values), 3)
        p90 = statistics.quantiles(values, n=10, method="inclusive")[-1] if len(values) > 1 else values[0]
        summary["p90"][key] = round(p90, 3)
        summary["max"][key] = max(values)
    return summary


def compare_with_pc(device_predictions: list[dict], pc_predictions: list[dict]) -> dict:
    """Compare device and PC predictions (harness format) on the rows the device ran."""
    pc = {p["id"]: p for p in pc_predictions}
    rows = [(d, pc[d["id"]]) for d in device_predictions]
    n = len(rows)
    pc_correct = sum(p["correct"] for _, p in rows)
    device_correct = sum(d["correct"] for d, _ in rows)
    different = [(d, p) for d, p in rows if d["output"].strip() != p["output"].strip()]
    return {
        "n": n,
        "pc_correct": pc_correct,
        "pc_accuracy": pc_correct / n if n else 0.0,
        "device_correct": device_correct,
        "device_accuracy": device_correct / n if n else 0.0,
        "accuracy_diff_device_minus_pc": (device_correct - pc_correct) / n if n else 0.0,
        "identical_outputs": n - len(different),
        "only_pc_correct": [d["id"] for d, p in rows if p["correct"] and not d["correct"]],
        "only_device_correct": [d["id"] for d, p in rows if d["correct"] and not p["correct"]],
        "different_outputs": [
            {
                "id": d["id"],
                "pc_correct": p["correct"],
                "device_correct": d["correct"],
                "pc_error": p["error"],
                "device_error": d["error"],
                "pc_output": p["output"],
                "device_output": d["output"],
            }
            for d, p in different
        ],
    }


def adb(serial: str, *args: str, check: bool = True, timeout: float | None = 120) -> str:
    adb_bin = os.environ.get("ADB", "adb")
    try:
        out = subprocess.run([adb_bin, "-s", serial, *args], capture_output=True, text=True, check=check, timeout=timeout)
    except subprocess.TimeoutExpired:
        if check:
            raise
        return ""
    return out.stdout + out.stderr


def device_state(serial: str) -> dict:
    sh = lambda cmd: adb(serial, "shell", cmd, check=False, timeout=60).strip()  # noqa: E731
    return {
        "time": datetime.now().isoformat(timespec="seconds"),
        "model": sh("getprop ro.product.model"),
        "soc": sh("getprop ro.soc.model"),
        "build": sh("getprop ro.build.display.id"),
        # awk reads to the end: an early exit breaks dumpsys's pipe and it prints an error into the output.
        "battery_temp_c": int(sh("dumpsys battery | awk '/temperature:/ && !t {t=$2} END {print t}'") or 0) / 10,
        "thermal_status": sh("dumpsys thermalservice | grep -m1 'Thermal Status'"),
    }


def cool_down(serial: str, cool_to: float, max_min: float) -> dict:
    """Wait until the battery is at most `cool_to` C and the thermal status is 0, so every run starts from the same state."""
    start = time.monotonic()
    while True:
        state = device_state(serial)
        cool = state["battery_temp_c"] <= cool_to and state["thermal_status"].endswith(": 0")
        waited = (time.monotonic() - start) / 60
        if cool or waited >= max_min:
            return {"battery_c": state["battery_temp_c"], "thermal_status": state["thermal_status"],
                    "waited_min": round(waited, 1), "reached": cool}
        print(f"{datetime.now():%H:%M:%S} cooling: {state['battery_temp_c']} C, {state['thermal_status']}", flush=True)
        time.sleep(60)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 24), b""):
            h.update(chunk)
    return h.hexdigest()


def select_rows(rows: list, stride: int = 1, limit: int | None = None) -> list:
    """Every `stride`-th row from the first (the rows are grouped by kind, so a stride spreads over all kinds), then the first `limit`."""
    return rows[::stride][:limit]


def run_name(name: str, data_sha256: str, stride: int, limit: int | None, run_key: str) -> str:
    """The phone-side name of one run. The test resumes by row, so it is keyed by the data, the row selection
    and `run_key` (a hash of the model and engine settings: rows run with another model are not reused)."""
    return f"{name}-{data_sha256[:8]}-s{stride}" + (f"-l{limit}" if limit is not None else "") + f"-{run_key[:8]}"


def read_results(text: str) -> dict[str, dict]:
    """DeviceEvalTest's results.jsonl -> row name -> line (a half-written last line is ignored)."""
    lines = {}
    for raw in text.splitlines():
        try:
            line = json.loads(raw)
        except json.JSONDecodeError:
            continue
        lines[line["row"]] = line
    return lines


def app_generator(serial: str, run: str, model_file: str, max_num_tokens: int, poll_sec: float, lines: dict, meta: dict):
    """A harness `Generate` that runs every prompt with DeviceEvalTest on the phone.

    The rows' DeviceEvalTest lines go to `lines` (index -> line) and the engine load to `meta["load"]`.
    """
    sh = lambda cmd, **kw: adb(serial, "shell", cmd, check=False, **kw)  # noqa: E731
    out_dir = f"files/device-eval/{run}"
    read = lambda name: sh(f"run-as {APP} cat {out_dir}/{name}", timeout=120)  # noqa: E731

    def generate(prompts: list[str]) -> list[str]:
        names = [f"{i:04d}" for i in range(len(prompts))]
        prompt_dir = f"{APP_FILES}/device-eval/{run}/prompts"
        with tempfile.TemporaryDirectory() as tmp:
            for name, prompt in zip(names, prompts):
                (Path(tmp) / f"{name}.txt").write_text(prompt, encoding="utf-8")
            sh(f"mkdir -p {prompt_dir}")
            adb(serial, "push", f"{tmp}/.", f"{prompt_dir}/", timeout=600)
        # Dirs made by adb (owner shell) are not readable by the app unless opened up.
        sh(f"chmod -R 777 {APP_FILES}/device-eval")
        instrument = (
            f"am instrument -e class {TEST_CLASS} -e model {model_file} -e run {run}"
            f" -e max_num_tokens {max_num_tokens} {RUNNER}"
        )
        launches = 0
        while True:
            results = read_results(read("results.jsonl"))
            print(f"{datetime.now():%H:%M:%S} {len(results)}/{len(prompts)} done", flush=True)
            if len(results) >= len(prompts):
                break
            if not sh(f"pidof {APP}").strip():
                if launches >= 3:
                    raise SystemExit(f"DeviceEvalTest stopped {launches} times at {len(results)}/{len(prompts)} rows; "
                                     f"see `adb logcat -s DeviceEval TestRunner AndroidRuntime`")
                # Detached (no -w): the run survives a dropped adb. A rerun skips the rows already written.
                sh(f"nohup {instrument} >/dev/null 2>&1 &")
                launches += 1
            time.sleep(poll_sec)
        meta["load"] = json.loads(read("load.json") or "{}")
        outputs = []
        for i, name in enumerate(names):
            lines[i] = results[name]
            outputs.append(results[name]["output"])
        return outputs

    return generate


def main(argv=None) -> None:
    from transformers import AutoTokenizer

    from toolcall_eval.cli import DEFAULT_OUT_DIR
    from toolcall_eval.eval_sets import EXACT_SET_FILES, load_eval_set
    from toolcall_eval.harness import run_eval

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", type=Path, required=True, help="local .litertlm (pushed unless the phone's copy has the same sha256)")
    ap.add_argument("--variant", required=True, help="model variant, e.g. r2-kd-int4; results go to <variant>-device-gpu")
    ap.add_argument("--stride", type=int, default=1, help="every Nth row of the demo test set (rows are grouped by kind)")
    ap.add_argument("--limit", type=int, default=None, help="only the first N (selected) rows (default: all)")
    ap.add_argument("--pc-variant", default=None, help="PC result dir in evaluation/results/ to compare with on the same rows")
    ap.add_argument("--max-num-tokens", type=int, default=4096,
                    help="engine context length; the export's cache length (litert-torch default 4096)")
    ap.add_argument("--tokenizer", default="Qwen/Qwen3-4B", help="for the prompt/output token counts (all variants share it)")
    ap.add_argument("--serial", default=os.environ.get("SERIAL", "127.0.0.1:38721"))
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--poll-sec", type=float, default=30)
    ap.add_argument("--cool-to", type=float, default=33.0, help="before the run, wait for battery temp <= this (C) and thermal status 0")
    ap.add_argument("--cool-max-min", type=float, default=30.0, help="give up waiting after this many minutes")
    args = ap.parse_args(argv)

    s = args.serial
    if RUNNER not in adb(s, "shell", "pm list instrumentation", check=False):
        raise SystemExit("the agent app's test APK is not installed; see docs/demo.md (On-device eval)")
    name = f"{args.variant}-device-{BACKEND}"
    # Exports are all called model.litertlm: name the phone copy after the export dir (export-<name>/), as ticket 13 does.
    stem = args.model.parent.name.removeprefix("export-") if args.model.name == "model.litertlm" else args.model.stem
    model_file = f"{stem}.litertlm"
    dev_model = f"{APP_FILES}/models/{model_file}"
    data_sha256 = hashlib.sha256(EXACT_SET_FILES[EVAL_SET].read_bytes()).hexdigest()
    model_sha256 = _sha256(args.model)
    if adb(s, "shell", f"sha256sum {dev_model} 2>/dev/null", check=False, timeout=600).split()[:1] != [model_sha256]:
        print(f"pushing {args.model} -> {dev_model}", flush=True)
        adb(s, "shell", f"mkdir -p {APP_FILES}/models")
        adb(s, "push", str(args.model), dev_model, timeout=3600)
    adb(s, "shell", f"chmod 666 {dev_model}")
    run = run_name(name, data_sha256, args.stride, args.limit,
                   hashlib.sha256(f"{model_sha256} {args.max_num_tokens}".encode()).hexdigest())

    examples = select_rows(load_eval_set(EVAL_SET), args.stride, args.limit)
    lines: dict = {}
    meta: dict = {}
    adb(s, "shell", f"am force-stop {APP}")  # the agent app would hold a second engine
    cooled = cool_down(s, args.cool_to, args.cool_max_min)
    before = device_state(s)
    start = time.monotonic()
    generate = app_generator(s, run, model_file, args.max_num_tokens, args.poll_sec, lines, meta)
    result, predictions = run_eval(examples, generate, name, EVAL_SET)
    runtime = time.monotonic() - start

    tok = AutoTokenizer.from_pretrained(args.tokenizer)
    count = lambda text: len(tok(text, add_special_tokens=False)["input_ids"])  # noqa: E731
    load_s = meta["load"].get("load_ms", 0) / 1000
    for i, (ex, p) in enumerate(zip(examples, predictions)):
        p["perf"] = row_perf(lines[i], count(ex.prompt), count(p["output"]), load_s)
    failures = {examples[i].id: line["error"] for i, line in lines.items() if line.get("error")}
    result.update(
        {
            "data_sha256": data_sha256,
            "model": str(args.model),
            "model_sha256": model_sha256,
            "stride": args.stride,
            "limit": args.limit,
            "generation": {
                "greedy": True,
                "backend": "litert-lm kotlin (agent app path, DeviceEvalTest)",
                "device": BACKEND,
                "max_num_tokens": args.max_num_tokens,
                "streamed": True,
            },
            "device": {
                "serial": s,
                "run": run,
                "cool_down": cooled,
                "before": before,
                "after": device_state(s),
                "engine_load_s": load_s,
                "rss_after_load_mb": meta["load"].get("rss", {}).get("vm_rss_mb"),
                "failures": failures,
            },
            "perf": summarize_perf([p["perf"] for p in predictions]),
            "runtime_sec": round(runtime, 1),
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
    )
    if args.pc_variant:
        pc_path = DEFAULT_OUT_DIR / args.pc_variant / f"{EVAL_SET}.predictions.jsonl"
        pc = [json.loads(line) for line in pc_path.read_text(encoding="utf-8").splitlines()]
        result["pc_comparison"] = {"pc_variant": args.pc_variant, **compare_with_pc(predictions, pc)}

    out_dir = args.out_dir / name
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{EVAL_SET}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    with (out_dir / f"{EVAL_SET}.predictions.jsonl").open("w", encoding="utf-8") as f:
        for p in predictions:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    print(f"{name} {EVAL_SET}[::{args.stride}][:{args.limit}]: {result['correct']}/{result['n']} = {result['accuracy']:.4f} ({runtime:.0f}s)")
    m = result["perf"]["median"]
    if m:
        print(f"perf median over {result['perf']['n']} rows: latency {m['latency_s']:.2f}s, TTFT {m['ttft_s']:.2f}s, "
              f"throughput {m['throughput_tok_s']:.1f} tok/s, decode {m.get('decode_tok_s', 0):.1f} tok/s, "
              f"RSS {m['rss_mb']:.0f} MB; engine load {load_s:.1f}s")
    if "pc_comparison" in result:
        c = result["pc_comparison"]
        print(f"PC {args.pc_variant} same rows: {c['pc_correct']}/{c['n']}; diff {c['accuracy_diff_device_minus_pc']:+.3f}; "
              f"identical outputs {c['identical_outputs']}/{c['n']}")


if __name__ == "__main__":
    main()
