import json

import pytest
from toolcall_slm.prompt_contract import render_tool_calls

from toolcall_eval.eval_sets import EVAL_SETS, ExactExample, load_eval_set
from toolcall_eval.harness import run_eval


def gold_output(example) -> str:
    """What a perfect model would write for this example."""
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


def test_demo_test_is_the_only_eval_set():
    assert EVAL_SETS == ["demo_test"]
