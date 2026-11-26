import json

import pytest
from toolcall_slm.prompt_contract import render_tool_calls

from toolcall_eval.eval_sets import EVAL_SETS, BfclExample, ExactExample, load_eval_set
from toolcall_eval.harness import run_eval


def bfcl_arguments(params: dict) -> dict:
    """First acceptable value per parameter. "" only marks a parameter that may be left out."""
    return {k: unwrap(next(o for o in v if o != "")) for k, v in params.items() if any(o != "" for o in v)}


def unwrap(value):
    if isinstance(value, dict):  # dict answers nest option lists per key
        return bfcl_arguments(value)
    if isinstance(value, list):
        return [unwrap(v) for v in value]
    return value


def gold_output(example) -> str:
    """What a perfect model would write for this example."""
    if isinstance(example, BfclExample):
        calls = []
        for answer in example.gold:
            ((name, params),) = answer.items()
            calls.append({"name": name, "arguments": bfcl_arguments(params)})
        return render_tool_calls(calls)
    if not example.gold:
        return "Done, the message was sent."
    return render_tool_calls(example.gold)


def gold_model(examples):
    by_prompt = {ex.prompt: gold_output(ex) for ex in examples}
    return lambda prompts: [by_prompt[p] for p in prompts]


@pytest.mark.parametrize("name", EVAL_SETS)
def test_gold_model_scores_100_percent(name):
    examples = load_eval_set(name)
    result, predictions = run_eval(examples, gold_model(examples), variant="gold", eval_set=name)

    assert result["n"] == len(examples) > 0
    assert result["accuracy"] == 1.0
    assert all(p["correct"] for p in predictions)


def test_bfcl_wrong_outputs_fail():
    example = next(ex for ex in load_eval_set("bfcl_simple") if ex.id == "simple_python_0")
    # Gold: calculate_triangle_area(base=10, height=5, unit="units" or omitted)
    good = render_tool_calls([{"name": "calculate_triangle_area", "arguments": {"base": 10, "height": 5}}])
    wrong_value = render_tool_calls([{"name": "calculate_triangle_area", "arguments": {"base": 11, "height": 5}}])
    wrong_type = render_tool_calls([{"name": "calculate_triangle_area", "arguments": {"base": "10", "height": 5}}])
    unknown = render_tool_calls([{"name": "triangle_area", "arguments": {"base": 10, "height": 5}}])
    two_calls = good + "\n" + good

    assert example.score(good).correct
    for output in [wrong_value, wrong_type, unknown, two_calls, "The area is 25.", '<tool_call>\n{"name": }\n</tool_call>']:
        assert not example.score(output).correct, output


def test_bfcl_multiple_wrong_function_fails():
    example = next(ex for ex in load_eval_set("bfcl_multiple") if ex.id == "multiple_0")
    # Gold calls triangle_properties.get; circle_properties.get is the distractor.
    good = render_tool_calls([{"name": "triangle_properties.get", "arguments": {"side1": 5, "side2": 4, "side3": 3}}])
    wrong = render_tool_calls([{"name": "circle_properties.get", "arguments": {"radius": 5.0}}])
    assert example.score(good).correct
    assert not example.score(wrong).correct


def test_bfcl_prompt_uses_bfcl_tools_in_the_qwen3_template():
    example = load_eval_set("bfcl_multiple")[0]
    assert '"name": "triangle_properties.get"' in example.prompt
    assert "Note that the provided function is in Python 3 syntax." in example.prompt
    assert '"name": "send_email"' not in example.prompt
    assert example.prompt.endswith("<|im_start|>assistant\n<think>\n\n</think>\n\n")


def call(name, **arguments):
    return {"name": name, "arguments": arguments}


def test_result_breaks_accuracy_down_by_function_call_count_and_kind():
    from toolcall_slm.prompt_contract import load_tools

    tools = load_tools()
    on, off = call("turn_on_flashlight"), call("turn_off_flashlight")
    wifi = call("open_wifi_settings")
    examples = [
        ExactExample("a", "p-a", [on], tools, kind="k1"),
        ExactExample("b", "p-b", [on, wifi], tools, kind="k1"),
        ExactExample("c", "p-c", [off], tools, kind="k2"),
        ExactExample("d", "p-d", [], tools, kind="k2"),
    ]
    outputs = {
        "p-a": render_tool_calls([on]),  # right
        "p-b": render_tool_calls([on]),  # missing a call
        "p-c": render_tool_calls([off]),  # right
        "p-d": render_tool_calls([off]),  # call instead of text
    }
    result, predictions = run_eval(examples, lambda ps: [outputs[p] for p in ps], variant="v", eval_set="s")

    assert (result["variant"], result["eval_set"]) == ("v", "s")
    assert (result["n"], result["correct"], result["accuracy"]) == (4, 2, 0.5)
    assert result["per_function"] == {
        "(no call)": {"n": 1, "correct": 0, "accuracy": 0.0},
        "open_wifi_settings": {"n": 1, "correct": 0, "accuracy": 0.0},
        "turn_off_flashlight": {"n": 1, "correct": 1, "accuracy": 1.0},
        "turn_on_flashlight": {"n": 2, "correct": 1, "accuracy": 0.5},
    }
    assert result["per_num_calls"] == {
        "0": {"n": 1, "correct": 0, "accuracy": 0.0},
        "1": {"n": 2, "correct": 2, "accuracy": 1.0},
        "2": {"n": 1, "correct": 0, "accuracy": 0.0},
    }
    assert result["per_kind"] == {
        "k1": {"n": 2, "correct": 1, "accuracy": 0.5},
        "k2": {"n": 2, "correct": 1, "accuracy": 0.5},
    }
    assert [p["id"] for p in predictions if not p["correct"]] == ["b", "d"]
    json.dumps(result)  # machine-readable
