from pathlib import Path

import pytest

from toolcall_eval.device import (
    compare_with_pc,
    parse_cli_stdout,
    parse_row_condition,
    phone_run_dir,
    row_perf,
    select_rows,
    summarize_perf,
)

FIXTURES = Path(__file__).parent / "fixtures"

CALL = '<tool_call>\n{"name": "turn_on_flashlight", "arguments": {}}\n</tool_call>'


def test_cli_output_is_the_text_after_the_output_marker():
    # Real CLI stdout on the S24 GPU backend: delegate log lines come before the answer.
    stdout = "INFO: Loaded OpenCL library with dlopen.\nINFO: Created TensorFlow Lite delegate.\noutput: " + CALL + "\n"
    assert parse_cli_stdout(stdout) == CALL


def test_cli_output_keeps_multiline_model_text_and_is_empty_when_the_run_crashed():
    text = "Sure.\noutput: is a word the model may write"
    assert parse_cli_stdout("output: " + text + "\n") == text
    assert parse_cli_stdout("INFO: Loaded OpenCL library with dlopen.\n") == ""


def pred(id_, correct, output, error=None):
    return {"id": id_, "correct": correct, "error": error, "output": output}


def test_comparison_counts_both_sides_on_the_device_rows_only_and_lists_every_differing_output():
    pc = [
        pred("a", True, CALL),
        pred("b", True, CALL),
        pred("c", False, "Sorry.", "mismatch"),
        pred("d", True, CALL),  # not run on the device: ignored
    ]
    device = [
        pred("a", True, CALL + "\n"),  # trailing whitespace only: same output
        pred("b", False, "<tool_call>\n{", "parse: unbalanced"),
        pred("c", True, CALL),
    ]
    c = compare_with_pc(device, pc)
    assert c["n"] == 3
    assert (c["pc_correct"], c["device_correct"]) == (2, 2)
    assert c["accuracy_diff_device_minus_pc"] == 0.0
    assert c["identical_outputs"] == 1
    assert c["only_pc_correct"] == ["b"]
    assert c["only_device_correct"] == ["c"]
    assert [d["id"] for d in c["different_outputs"]] == ["b", "c"]
    assert c["different_outputs"][0] == {
        "id": "b",
        "pc_correct": True,
        "device_correct": False,
        "pc_error": None,
        "device_error": "parse: unbalanced",
        "pc_output": CALL,
        "device_output": "<tool_call>\n{",
    }


def test_stride_takes_every_kth_row_from_the_first_then_limit_cuts():
    rows = list(range(25))
    assert select_rows(rows, stride=10, limit=None) == [0, 10, 20]
    assert select_rows(rows, stride=1, limit=4) == [0, 1, 2, 3]
    assert select_rows(rows, stride=10, limit=2) == [0, 10]


def test_phone_run_dir_differs_by_data_row_selection_and_run_key():
    # The phone loop resumes by row index, so a run dir must never be shared by two row sets or two flag sets.
    a = phone_run_dir("r2-kd-int4-device-gpu", "f1bd49af98a3", stride=10, limit=None, run_key="0123456789ab")
    assert a == "/data/local/tmp/litertlm/eval/r2-kd-int4-device-gpu-f1bd49af-s10-01234567"
    assert phone_run_dir("r2-kd-int4-device-gpu", "f1bd49af98a3", stride=1, limit=None, run_key="0123456789ab") != a
    assert phone_run_dir("r2-kd-int4-device-gpu", "00000000", stride=10, limit=None, run_key="0123456789ab") != a
    assert phone_run_dir("r2-kd-int4-device-gpu", "f1bd49af98a3", stride=10, limit=None, run_key="ffffffff") != a
    assert phone_run_dir("r2-kd-int4-device-gpu", "f1bd49af98a3", stride=10, limit=5, run_key="0123456789ab").endswith(
        "-s10-l5-01234567"
    )


def test_row_perf_from_a_real_gpu_benchmark_log():
    # stderr of one demo_test row on the S24 GPU (r2-kd-int4, --benchmark --num_iterations=1).
    perf = row_perf((FIXTURES / "device_row_gpu.err").read_text())
    assert perf["ttft_s"] == 8.70
    assert (perf["prefill_tokens"], perf["prefill_s"], perf["prefill_tok_s"]) == (1573, 8.633, 182.20)
    assert (perf["decode_tokens"], perf["decode_s"], perf["decode_tok_s"]) == (50, 3.229, 15.48)
    assert perf["init_s"] == 4.614
    assert perf["peak_ram_mb"] == 1255.95
    # latency = TTFT + decode time; cold latency adds the model load; throughput = all tokens / (prefill + decode time)
    assert perf["latency_s"] == pytest.approx(8.70 + 3.229459478, abs=1e-3)
    assert perf["cold_latency_s"] == pytest.approx(4.61394 + 8.70 + 3.229459478, abs=1e-3)
    assert perf["throughput_tok_s"] == pytest.approx((1573 + 50) / (8.633201768 + 3.229459478), abs=0.01)


def test_row_perf_is_none_without_a_benchmark_block():
    assert row_perf("INFO: Loaded OpenCL library with dlopen.\nSegmentation fault\n") is None


def test_row_condition_reads_dumpsys_tenths_and_thermal_status():
    assert parse_row_condition("354\nThermal Status: 2\n") == {"battery_c": 35.4, "thermal_status": "Thermal Status: 2"}
    assert parse_row_condition("") == {"battery_c": None, "thermal_status": None}


def test_perf_summary_skips_rows_without_perf_and_gives_median_p90_max():
    perfs = [{"latency_s": float(v), "peak_ram_mb": 1000.0 + v} for v in range(1, 11)] + [None]
    s = summarize_perf(perfs)
    assert s["n"] == 10
    assert s["median"]["latency_s"] == 5.5
    assert s["p90"]["latency_s"] == pytest.approx(9.1)
    assert s["max"]["peak_ram_mb"] == 1010.0
    assert "ttft_s" not in s["median"]  # no row reported it
    assert summarize_perf([None]) == {"n": 0, "median": {}, "p90": {}, "max": {}}
