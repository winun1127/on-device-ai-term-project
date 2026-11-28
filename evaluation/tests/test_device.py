import pytest

from toolcall_eval.device import compare_with_pc, read_results, row_perf, run_name, select_rows, summarize_perf

CALL = '<tool_call>\n{"name": "turn_on_flashlight", "arguments": {}}\n</tool_call>'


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


def test_run_name_differs_by_data_row_selection_and_run_key():
    # The phone test resumes by row, so a run must never be shared by two row sets or two models.
    a = run_name("r2-kd-int4-device-gpu", "f1bd49af98a3", stride=10, limit=None, run_key="0123456789ab")
    assert a == "r2-kd-int4-device-gpu-f1bd49af-s10-01234567"
    assert run_name("r2-kd-int4-device-gpu", "f1bd49af98a3", stride=1, limit=None, run_key="0123456789ab") != a
    assert run_name("r2-kd-int4-device-gpu", "00000000", stride=10, limit=None, run_key="0123456789ab") != a
    assert run_name("r2-kd-int4-device-gpu", "f1bd49af98a3", stride=10, limit=None, run_key="ffffffff") != a
    assert run_name("r2-kd-int4-device-gpu", "f1bd49af98a3", stride=10, limit=5, run_key="0123456789ab").endswith("-s10-l5-01234567")


def app_line(**kw):
    line = {
        "row": "0000",
        "output": CALL,
        "ttft_ms": 3700,
        "latency_ms": 5000,
        "error": None,
        "before": {"battery_c": 35.4, "thermal_status": 1},
        "rss": {"vm_rss_mb": 900.25, "vm_hwm_mb": 950.5},
    }
    return {**line, **kw}


def test_row_perf_from_a_device_eval_line():
    perf = row_perf(app_line(), prompt_tokens=1570, output_tokens=27, load_s=6.6)
    assert perf["ttft_s"] == 3.7
    assert perf["latency_s"] == 5.0
    assert perf["cold_latency_s"] == 11.6
    assert perf["decode_s"] == 1.3
    assert perf["prefill_tok_s"] == pytest.approx(1570 / 3.7, abs=0.01)
    assert perf["decode_tok_s"] == pytest.approx(26 / 1.3, abs=0.01)  # the first token is in the TTFT
    assert perf["throughput_tok_s"] == pytest.approx((1570 + 27) / 5.0, abs=0.01)
    assert (perf["rss_mb"], perf["peak_rss_mb"]) == (900.2, 950.5)
    assert (perf["battery_c"], perf["thermal_status"]) == (35.4, 1)


def test_row_perf_is_none_for_a_failed_or_silent_row():
    assert row_perf(app_line(error="timeout"), 1570, 0, 6.6) is None
    assert row_perf(app_line(ttft_ms=-1), 1570, 0, 6.6) is None
    assert row_perf(app_line(), 1570, 1, 6.6)["decode_tok_s"] is None  # one token: no decode step to time


def test_read_results_keys_by_row_and_skips_a_half_written_line():
    text = '{"row": "0000", "output": "a"}\n{"row": "0001", "output": "b"}\n{"row": "00'
    assert {k: v["output"] for k, v in read_results(text).items()} == {"0000": "a", "0001": "b"}
    assert read_results("") == {}


def test_perf_summary_skips_rows_without_perf_and_gives_median_p90_max():
    perfs = [{"latency_s": float(v), "rss_mb": 1000.0 + v} for v in range(1, 11)] + [None]
    s = summarize_perf(perfs)
    assert s["n"] == 10
    assert s["median"]["latency_s"] == 5.5
    assert s["p90"]["latency_s"] == pytest.approx(9.1)
    assert s["max"]["rss_mb"] == 1010.0
    assert "ttft_s" not in s["median"]  # no row reported it
    assert summarize_perf([None]) == {"n": 0, "median": {}, "p90": {}, "max": {}}
