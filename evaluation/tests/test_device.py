from toolcall_eval.device import compare_with_pc, parse_cli_stdout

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
