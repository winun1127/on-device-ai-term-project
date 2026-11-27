"""Run the demo test set on the phone with a .litertlm and compare it with a PC result.

    cd evaluation
    uv run python -m toolcall_eval.device --model ~/models/term-project/export-<variant>/model.litertlm \\
        --variant <variant> --pc-variant <variant>

Each row's prompt (the same Python rendering as the PC eval) is run on the phone's GPU with
`litert_lm_advanced_main --use_session=true` (raw prompt, no template added, greedy), the way the
agent's LiteRtLmModelRunner calls the model. The CLI also runs with `--benchmark`, so every row gets
its speed and memory (`perf`, see row_perf) besides the score. The phone is cooled before the run starts.
All rows run in one detached shell loop on the phone,
so a dropped wireless adb doesn't kill the run; rerunning the same command resumes (finished rows
are skipped). Scoring is the PC harness's (`run_eval`), so the result files have the PC format:

    results/<variant>-device-gpu/demo_test.json (+ .predictions.jsonl)

plus `device` (conditions), `perf` (summary over the rows, see summarize_perf) and, with --pc-variant,
`pc_comparison` (see compare_with_pc). Each prediction line also has the row's `perf`.
"""

import argparse
import hashlib
import json
import os
import re
import statistics
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from toolcall_slm import device_bench

OUTPUT_MARKER = "output: "
DEV_DIR = "/data/local/tmp/litertlm"
CLI = "litert_lm_advanced_main"
BACKEND = "gpu"
EVAL_SET = "demo_test"
_INIT_TOTAL = re.compile(r"Init Total: ([\d.]+) ms")
_PREFILL_DURATION = re.compile(r"Prefill Turn 1: Processed \d+ tokens in ([\d.]+)s duration")
_DECODE_DURATION = re.compile(r"Decode Turn 1: Processed \d+ tokens in ([\d.]+)s duration")
PERF_KEYS = [
    "latency_s", "cold_latency_s", "throughput_tok_s", "ttft_s", "prefill_tok_s", "decode_tok_s",
    "prefill_tokens", "decode_tokens", "init_s", "peak_ram_mb", "battery_c",
]


def parse_cli_stdout(stdout: str) -> str:
    """The model text from `litert_lm_advanced_main` stdout: everything after the first line that starts with `output: `.

    The CLI writes `output: <text>` followed by one newline; GPU delegate INFO lines may come before it.
    Empty string when the marker is missing (the run crashed before decoding).
    """
    _, sep, text = ("\n" + stdout).partition("\n" + OUTPUT_MARKER)
    return text.removesuffix("\n") if sep else ""


def row_perf(log: str) -> dict | None:
    """Speed and memory of one row from the CLI's `--benchmark` log (stderr); None when the log has no BenchmarkInfo.

    - latency_s: TTFT + decode time, i.e. from the prompt to the end of the answer, without the model load
      (the app loads the model once)
    - cold_latency_s: model load (Init Total) + latency_s, the first answer after the app starts
    - throughput_tok_s: (prefill + decode tokens) / (prefill + decode time)
    - peak_ram_mb: process peak RSS, model load included (on GPU the weights in GPU memory are not all in it)
    """
    runs = device_bench.parse_log(log)
    if len(runs) != 1:
        return None
    r = runs[0]
    init_s = float(_INIT_TOTAL.search(log).group(1)) / 1000
    prefill_s = float(_PREFILL_DURATION.search(log).group(1))
    decode_s = float(_DECODE_DURATION.search(log).group(1))
    latency_s = r["ttft_s"] + decode_s
    return {
        "latency_s": round(latency_s, 3),
        "cold_latency_s": round(init_s + latency_s, 3),
        "throughput_tok_s": round((r["prefill_tokens"] + r["decode_tokens"]) / (prefill_s + decode_s), 2),
        "ttft_s": r["ttft_s"],
        "prefill_tokens": r["prefill_tokens"],
        "prefill_s": round(prefill_s, 3),
        "prefill_tok_s": r["prefill_tok_s"],
        "decode_tokens": r["decode_tokens"],
        "decode_s": round(decode_s, 3),
        "decode_tok_s": r["decode_tok_s"],
        "init_s": round(init_s, 3),
        "peak_ram_mb": r["peak_ram_mb"],
    }


def parse_row_condition(text: str) -> dict:
    """The phone's state just before a row: battery temperature (dumpsys tenths of C) and thermal status, one per line."""
    temp, _, thermal = text.strip().partition("\n")
    return {"battery_c": int(temp) / 10 if temp.strip().isdigit() else None, "thermal_status": thermal.strip() or None}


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


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 24), b""):
            h.update(chunk)
    return h.hexdigest()


def select_rows(rows: list, stride: int = 1, limit: int | None = None) -> list:
    """Every `stride`-th row from the first (the rows are grouped by kind, so a stride spreads over all kinds), then the first `limit`."""
    return rows[::stride][:limit]


def phone_run_dir(name: str, data_sha256: str, stride: int, limit: int | None, run_key: str) -> str:
    """The phone directory of one run. The loop resumes by row index, so it is keyed by the data, the row selection
    and `run_key` (a hash of the model and CLI flags: rows run with other flags, e.g. without --benchmark, are not reused)."""
    tag = f"{data_sha256[:8]}-s{stride}" + (f"-l{limit}" if limit is not None else "") + f"-{run_key[:8]}"
    return f"{DEV_DIR}/eval/{name}-{tag}"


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


def phone_generator(serial: str, run_dir: str, flags: str, poll_sec: float, failures: dict, perfs: dict):
    """A harness `Generate` that runs every prompt on the phone (one CLI process per prompt).

    Rows whose CLI run exited non-zero are recorded in `failures` (index -> exit code, stderr tail).
    Every row's `row_perf` plus the battery temperature and thermal status just before it go to `perfs` (index -> dict or None).
    """

    def generate(prompts: list[str]) -> list[str]:
        busy = adb(serial, "shell", f"pidof {CLI} litert_lm_main", check=False).strip()
        if busy:
            raise SystemExit(f"a LiteRT-LM CLI is already running on the phone (pids {busy}); not starting")
        adb(serial, "shell", f"mkdir -p {run_dir}/prompts {run_dir}/out")
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp) / "prompts"
            pdir.mkdir()
            for i, prompt in enumerate(prompts):
                (pdir / f"{i:04d}.txt").write_text(prompt, encoding="utf-8")
            script = Path(tmp) / "run.sh"
            script.write_text(
                f"cd {DEV_DIR}\nexport LD_LIBRARY_PATH={DEV_DIR}\n"
                f"for i in $(seq -f %04g 0 {len(prompts) - 1}); do\n"
                f"  [ -e {run_dir}/out/$i.done ] && continue\n"
                # awk reads to the end: an early exit breaks dumpsys's pipe (see device_state).
                f"  dumpsys battery | awk '/temperature:/ && !t {{t=$2}} END {{print t}}' > {run_dir}/out/$i.cond\n"
                f"  dumpsys thermalservice | grep -m1 'Thermal Status' >> {run_dir}/out/$i.cond\n"
                f"  ./{CLI} {flags} --input_prompt_file={run_dir}/prompts/$i.txt"
                f" > {run_dir}/out/$i.out 2> {run_dir}/out/$i.err\n"
                f"  echo $? > {run_dir}/out/$i.done\n"
                f"done\ntouch {run_dir}/ALL_DONE\n"
            )
            adb(serial, "push", f"{pdir}/.", f"{run_dir}/prompts/", timeout=600)
            adb(serial, "push", str(script), f"{run_dir}/run.sh")
        # mkdir lock: a replayed adb command (seen over the forwarder) exits at once instead of starting a 2nd loop.
        lock = f"{run_dir}/lock"
        adb(serial, "shell", f"rm -rf {lock} {run_dir}/ALL_DONE")
        adb(serial, "shell", f"nohup sh -c 'mkdir {lock} 2>/dev/null || exit 0; sh {run_dir}/run.sh; rmdir {lock}' >/dev/null 2>&1 &")
        while True:
            done = adb(serial, "shell", f"ls {run_dir}/out | grep -c 'done$'; test -e {run_dir}/ALL_DONE && echo ALL_DONE",
                       check=False, timeout=60)
            print(f"{datetime.now():%H:%M:%S} {(done.split() or ['?'])[0]}/{len(prompts)} done", flush=True)
            if "ALL_DONE" in done:
                break
            time.sleep(poll_sec)
        outputs = []
        with tempfile.TemporaryDirectory() as raw:
            raw_dir = Path(raw)
            adb(serial, "pull", f"{run_dir}/out/.", str(raw_dir), timeout=600)
            for i in range(len(prompts)):
                out, done, err, cond = (raw_dir / f"{i:04d}.{ext}" for ext in ("out", "done", "err", "cond"))
                code = done.read_text().strip() if done.exists() else "missing"
                if code != "0":
                    failures[i] = {"exit": code, "stderr_tail": err.read_text()[-2000:] if err.exists() else ""}
                perf = row_perf(err.read_text(encoding="utf-8", errors="replace")) if err.exists() else None
                if perf is not None and cond.exists():
                    perf.update(parse_row_condition(cond.read_text()))
                perfs[i] = perf
                outputs.append(parse_cli_stdout(out.read_text(encoding="utf-8") if out.exists() else ""))
        return outputs

    return generate


def main(argv=None) -> None:
    from toolcall_eval.cli import DEFAULT_OUT_DIR
    from toolcall_eval.eval_sets import EXACT_SET_FILES, load_eval_set
    from toolcall_eval.harness import run_eval

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", type=Path, required=True, help="local .litertlm (pushed unless the phone's copy has the same sha256)")
    ap.add_argument("--variant", required=True, help="model variant, e.g. r2-kd-int4; results go to <variant>-device-gpu")
    ap.add_argument("--stride", type=int, default=1, help="every Nth row of the demo test set (rows are grouped by kind)")
    ap.add_argument("--limit", type=int, default=None, help="only the first N (selected) rows (default: all)")
    ap.add_argument("--pc-variant", default=None, help="PC result dir in evaluation/results/ to compare with on the same rows")
    ap.add_argument("--max-output-tokens", type=int, default=512, help="same as the PC eval's --max-new-tokens")
    ap.add_argument("--serial", default=os.environ.get("SERIAL", "127.0.0.1:38721"))
    ap.add_argument("--bin-dir", type=Path, default=Path.home() / "models/term-project/tools/litert_lm_android_arm64")
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--poll-sec", type=float, default=30)
    ap.add_argument("--cool-to", type=float, default=33.0, help="before the run, wait for battery temp <= this (C) and thermal status 0")
    ap.add_argument("--cool-max-min", type=float, default=30.0, help="give up waiting after this many minutes")
    args = ap.parse_args(argv)

    s = args.serial
    name = f"{args.variant}-device-{BACKEND}"
    # Exports are all called model.litertlm: name the phone copy after the export dir (export-<name>/), as ticket 13 does.
    stem = args.model.parent.name.removeprefix("export-") if args.model.name == "model.litertlm" else args.model.stem
    dev_model = f"{DEV_DIR}/{stem}.litertlm"
    data_sha256 = hashlib.sha256(EXACT_SET_FILES[EVAL_SET].read_bytes()).hexdigest()
    adb(s, "shell", f"mkdir -p {DEV_DIR}")
    adb(s, "push", "--sync", f"{args.bin_dir}/.", f"{DEV_DIR}/", timeout=600)
    adb(s, "shell", f"chmod +x {DEV_DIR}/{CLI}")
    # Same-shape exports have the same size (e.g. an old tuned-base-int4 left on the phone), so check the sha256 too.
    model_sha256 = _sha256(args.model)
    same_size = adb(s, "shell", f"stat -c %s {dev_model} 2>/dev/null", check=False).strip() == str(args.model.stat().st_size)
    if not same_size or adb(s, "shell", f"sha256sum {dev_model}", check=False, timeout=600).split()[:1] != [model_sha256]:
        print(f"pushing {args.model} -> {dev_model}", flush=True)
        adb(s, "push", str(args.model), dev_model, timeout=3600)
    flags = (
        f"--backend={BACKEND} --model_path={dev_model} --use_session=true --async=false"
        f" --sampler_top_k=1 --max_output_tokens={args.max_output_tokens}"
        " --benchmark=true --num_iterations=1 --report_peak_memory_footprint=true"
    )
    run_key = hashlib.sha256(f"{model_sha256} {flags}".encode()).hexdigest()
    run_dir = phone_run_dir(name, data_sha256, args.stride, args.limit, run_key)

    examples = select_rows(load_eval_set(EVAL_SET), args.stride, args.limit)
    failures: dict = {}
    perfs: dict = {}
    cooled = cool_down(s, args.cool_to, args.cool_max_min)
    before = device_state(s)
    start = time.monotonic()
    result, predictions = run_eval(examples, phone_generator(s, run_dir, flags, args.poll_sec, failures, perfs), name, EVAL_SET)
    runtime = time.monotonic() - start
    for i, p in enumerate(predictions):
        p["perf"] = perfs.get(i)
    result.update(
        {
            "data_sha256": data_sha256,
            "model": str(args.model),
            "model_sha256": model_sha256,
            "stride": args.stride,
            "limit": args.limit,
            "generation": {
                "greedy": True,
                "max_new_tokens": args.max_output_tokens,
                "backend": "litert-lm-cli",
                "device": BACKEND,
                "command": f"{CLI} {flags} --input_prompt_file=<row>.txt",
            },
            "device": {
                "serial": s,
                "cool_down": cooled,
                "before": before,
                "after": device_state(s),
                "cli_failures": {examples[i].id: f for i, f in failures.items()},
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
        print(f"perf median over {result['perf']['n']} rows: latency {m['latency_s']:.2f}s, throughput {m['throughput_tok_s']:.1f} tok/s, "
              f"TTFT {m['ttft_s']:.2f}s, decode {m['decode_tok_s']:.1f} tok/s, peak RAM {m['peak_ram_mb']:.0f} MB")
    if "pc_comparison" in result:
        c = result["pc_comparison"]
        print(f"PC {args.pc_variant} same rows: {c['pc_correct']}/{c['n']}; diff {c['accuracy_diff_device_minus_pc']:+.3f}; "
              f"identical outputs {c['identical_outputs']}/{c['n']}")


if __name__ == "__main__":
    main()
