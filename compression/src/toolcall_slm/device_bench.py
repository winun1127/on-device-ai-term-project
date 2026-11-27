"""Parse `litert_lm_advanced_main --benchmark --num_iterations=N` logs into per-run metrics and medians."""

import re
import statistics

_ITERATION = re.compile(r"\] BenchmarkInfo:\n")
_AGGREGATED = "Aggregated BenchmarkInfo"
_TTFT = re.compile(r"Time to first token: ([\d.]+) s")
_PREFILL = re.compile(r"Prefill Turn 1: Processed (\d+) tokens.*?\n\s*Prefill Speed: ([\d.]+) tokens/sec")
_DECODE = re.compile(r"Decode Turn 1: Processed (\d+) tokens.*?\n\s*Decode Speed: ([\d.]+) tokens/sec")
_PEAK_RAM = re.compile(r"Peak system ram usage: ([\d.]+)MB")
_PEAK_ACCEL = re.compile(r"Peak accelerator memory usage: ([\d.]+) ?MB")

METRICS = ["ttft_s", "prefill_tokens", "prefill_tok_s", "decode_tokens", "decode_tok_s", "peak_ram_mb", "peak_accelerator_mb"]


def _float(pattern: re.Pattern, text: str) -> float | None:
    m = pattern.search(text)
    return float(m.group(1)) if m else None


def parse_log(text: str) -> list[dict]:
    """One dict per benchmark iteration (the CLI's own aggregated block is ignored)."""
    text = text.split(_AGGREGATED)[0]
    runs = []
    for chunk in _ITERATION.split(text)[1:]:
        prefill = _PREFILL.search(chunk)
        decode = _DECODE.search(chunk)
        runs.append(
            {
                "ttft_s": _float(_TTFT, chunk),
                "prefill_tokens": int(prefill.group(1)),
                "prefill_tok_s": float(prefill.group(2)),
                "decode_tokens": int(decode.group(1)),
                "decode_tok_s": float(decode.group(2)),
                "peak_ram_mb": _float(_PEAK_RAM, chunk),
                "peak_accelerator_mb": _float(_PEAK_ACCEL, chunk),
            }
        )
    return runs


def summarize(runs: list[dict]) -> dict:
    """Median of each metric over the runs (None when no run reported it)."""
    summary = {"num_runs": len(runs)}
    for key in METRICS:
        values = [r[key] for r in runs if r[key] is not None]
        summary[key] = statistics.median(values) if values else None
    return summary


def app_state(pidof_output: str) -> str:
    """Turn `pidof <package>` output into a recorded condition: "stopped" or "running (pids ...)"."""
    pids = pidof_output.split()
    return f"running (pids {' '.join(pids)})" if pids else "stopped"
