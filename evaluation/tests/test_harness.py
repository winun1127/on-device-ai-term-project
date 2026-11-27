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


def test_mobile_actions_prompts_and_scores_with_the_rows_own_tools():
    example = next(ex for ex in load_eval_set("mobile_actions") if "show_map" in ex.functions)
    names = [t["function"]["name"] for t in example.tools]

    assert "show_map" in names and "list_tasks" not in names
    for name in names:
        assert f'"name": "{name}"' in example.prompt
    assert '"name": "list_tasks"' not in example.prompt
    assert example.score(render_tool_calls(example.gold)).correct
    # A demo function that is not in the row's tool list is an unknown function.
    assert example.score(render_tool_calls([{"name": "list_tasks", "arguments": {}}])).error.startswith("parse")


def call(name, **arguments):
    return {"name": name, "arguments": arguments}


def test_result_breaks_accuracy_down_by_function_call_count_and_kind():
    from toolcall_slm.prompt_contract import load_tools

    tools = load_tools()
    on, off = call("list_tasks"), call("delete_task", task_id="9d6f3a15")
    wifi = call("complete_task", task_id="5c2e9b70")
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
        "complete_task": {"n": 1, "correct": 0, "accuracy": 0.0},
        "delete_task": {"n": 1, "correct": 1, "accuracy": 1.0},
        "list_tasks": {"n": 2, "correct": 1, "accuracy": 0.5},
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


def test_result_breaks_accuracy_down_by_category_and_function_subset():
    from toolcall_slm.prompt_contract import load_tools

    tools = load_tools()
    listing, done = call("list_tasks"), call("complete_task", task_id="5c2e9b70")
    search = call("searchContacts", query="Alice", contactType="INDIVIDUAL")
    examples = [
        ExactExample("a", "p-a", [listing], tools, kind="complete_task", category="multi_turn"),
        ExactExample("b", "p-b", [done], tools, kind="complete_task", category="multi_turn"),
        ExactExample("c", "p-c", [listing, search], tools, kind="cross", category="cross_app"),
        ExactExample("d", "p-d", [search], tools, kind="search", category="single"),
        ExactExample("e", "p-e", [], tools, kind="search", category="single"),
    ]
    outputs = {"p-a": render_tool_calls([listing]), "p-b": "", "p-c": render_tool_calls([search]), "p-d": "", "p-e": "Hi."}
    subsets = {"new_functions": {"list_tasks", "complete_task"}}
    result, _ = run_eval(examples, lambda ps: [outputs[p] for p in ps], variant="v", eval_set="s", subsets=subsets)

    assert result["per_category"] == {
        "cross_app": {"n": 1, "correct": 0, "accuracy": 0.0},
        "multi_turn": {"n": 2, "correct": 1, "accuracy": 0.5},
        "single": {"n": 2, "correct": 1, "accuracy": 0.5},
    }
    # A row is in a subset when any of its gold functions is.
    assert result["per_subset"] == {"new_functions": {"n": 3, "correct": 1, "accuracy": 1 / 3}}


def test_demo_test_has_a_new_functions_subset_and_categories():
    from toolcall_slm.synthetic import NEW_FUNCTIONS

    from toolcall_eval.eval_sets import EVAL_SUBSETS

    assert EVAL_SUBSETS == {"demo_test": {"new_functions": NEW_FUNCTIONS}}
    examples = load_eval_set("demo_test")
    assert {ex.category for ex in examples} == {"single", "multi_turn", "cross_app"}
