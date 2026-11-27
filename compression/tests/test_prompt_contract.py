from datetime import datetime

import pytest

from toolcall_slm import prompt_contract as pc

CASES = pc.load_contract()["cases"]


def test_demo_function_tools_are_the_twelve_demo_functions_in_fixed_order():
    names = [t["function"]["name"] for t in pc.load_tools()]
    assert names == [
        "create_calendar_event",
        "list_calendar_events",
        "update_calendar_event",
        "delete_calendar_event",
        "create_task",
        "list_tasks",
        "update_task",
        "complete_task",
        "delete_task",
        "searchContacts",
        "sendMessage",
        "makeCall",
    ]


def test_golden_cases_cover_every_demo_function():
    called = {c["name"] for case in CASES for msg in case["messages"] for c in msg.get("tool_calls") or []}
    called |= {c["name"] for case in CASES for c in case["tool_calls"]}
    assert called == {t["function"]["name"] for t in pc.load_tools()}


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_renderer_matches_golden_prompt_byte_for_byte(case):
    prompt = pc.render_prompt(case["messages"], now=datetime.fromisoformat(case["now"]))
    assert prompt.encode("utf-8") == case["prompt"].encode("utf-8")


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_parser_reads_golden_model_output_as_expected_tool_calls(case):
    assert pc.parse_tool_calls(case["model_output"]) == case["tool_calls"]


@pytest.mark.parametrize("case", [c for c in CASES if c["tool_calls"]], ids=lambda c: c["id"])
def test_tool_calls_render_as_golden_model_output(case):
    assert pc.render_tool_calls(case["tool_calls"]) == case["model_output"]


def test_parser_ignores_a_leading_think_block():
    text = '<think>\n\n</think>\n\n<tool_call>\n{"name": "list_tasks", "arguments": {}}\n</tool_call>'
    assert pc.parse_tool_calls(text) == [{"name": "list_tasks", "arguments": {}}]


@pytest.mark.parametrize(
    "text",
    [
        '<tool_call>\n{"name": "show_map", "arguments": {"query": "Seoul"}\n</tool_call>',  # missing brace
        '<tool_call>\n{"name": "show_map", "arguments": {"query": "Seoul"}}',  # never closed
        '<tool_call>\n{"name": "show_map"}\n</tool_call>',  # no arguments
        '<tool_call>\n{"name": "show_map", "arguments": "Seoul"}\n</tool_call>',  # arguments not an object
        '<tool_call>\n["show_map", {}]\n</tool_call>',  # not an object
    ],
)
def test_parser_rejects_malformed_tool_calls(text):
    with pytest.raises(pc.ToolCallParseError):
        pc.parse_tool_calls(text)


def test_parser_rejects_unknown_function():
    text = '<tool_call>\n{"name": "launch_rocket", "arguments": {}}\n</tool_call>'
    with pytest.raises(pc.UnknownFunctionError, match="launch_rocket"):
        pc.parse_tool_calls(text)
