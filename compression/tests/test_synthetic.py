import json
import re
from datetime import datetime

import pytest

from toolcall_slm import prompt_contract as pc
from toolcall_slm import synthetic as syn

APPS = {
    "CalendarApp": {"create_calendar_event", "list_calendar_events", "update_calendar_event", "delete_calendar_event"},
    "TodoApp": {"create_task", "list_tasks", "update_task", "complete_task", "delete_task"},
    "ChatApp": {"searchContacts", "sendMessage", "makeCall"},
}
# Functions that return a PendingIntent: the orchestrator ends the agent turn after them.
PENDING_INTENT = APPS["CalendarApp"] - {"list_calendar_events"} | APPS["TodoApp"] - {"list_tasks"} | {"makeCall"}
ID_ARGUMENTS = {"event_id": "event_id", "task_id": "task_id", "endpointValue": "endpointValue"}


@pytest.fixture(scope="module")
def rows():
    return syn.generate(seed=0)


def _scenarios(rows):
    out = {}
    for r in rows:
        out.setdefault(r["scenario"], []).append(r)
    return out


def test_same_seed_gives_same_data(rows):
    assert syn.generate(seed=0) == rows
    assert syn.generate(seed=1) != rows


def test_every_row_round_trips_through_the_contract_renderer_and_parser(rows):
    for row in rows:
        now = datetime.fromisoformat(row["now"])
        assert row["prompt"] == pc.render_prompt(row["messages"], now=now)
        assert row["completion"].endswith(pc.END_OF_TURN)
        assert pc.parse_tool_calls(row["completion"].removesuffix(pc.END_OF_TURN)) == row["tool_calls"]


def test_demo_test_set_is_about_100_rows_with_unique_instructions(rows):
    assert 90 <= len(rows) <= 120
    assert {r["split"] for r in rows} == {"demo_test"}
    first = [s[0]["messages"][0]["content"] for s in _scenarios(rows).values()]
    assert len(first) == len(set(first))


def test_uses_all_12_functions_in_each_category(rows):
    counts = syn.call_counts(rows)
    assert set(counts) == set().union(*APPS.values())
    assert {r["category"] for r in rows} == {"single", "multi_turn", "cross_app"}
    # Every function is used at least 4 times.
    assert min(counts.values()) >= 4, counts


def test_single_call_scenarios_need_one_call(rows):
    for scenario in _scenarios(rows).values():
        if scenario[0]["category"] == "single":
            calls = [c for r in scenario for c in r["tool_calls"]]
            assert len(calls) == 1, scenario[0]["messages"][0]


def test_cross_app_scenarios_touch_at_least_two_apps(rows):
    cross = [s for s in _scenarios(rows).values() if s[0]["category"] == "cross_app"]
    assert len({s[0]["kind"] for s in cross}) >= 4
    for scenario in cross:
        names = {c["name"] for r in scenario for c in r["tool_calls"]}
        assert sum(bool(names & fns) for fns in APPS.values()) >= 2, names


def test_no_model_turn_follows_a_pending_intent_call(rows):
    for row in rows:
        for msg in row["messages"]:
            for call in msg.get("tool_calls", []):
                assert call["name"] not in PENDING_INTENT, row["id"]


def test_id_arguments_are_copied_from_a_tool_result_in_the_history(rows):
    checked = 0
    for row in rows:
        for call in row["tool_calls"]:
            for key in set(call["arguments"]) & set(ID_ARGUMENTS):
                results = [json.loads(m["content"]) for m in row["messages"] if m["role"] == "tool"]
                ids = [item[key] for res in results if isinstance(res, list) for item in res if key in item]
                assert call["arguments"][key] in ids, (row["id"], call)
                checked += 1
    assert checked > 30


def test_list_results_have_the_golden_format(rows):
    golden = {c["id"]: c for c in pc.load_contract()["cases"]}
    event_keys = list(json.loads(golden["update_calendar_event_after_list"]["messages"][2]["content"])[0])
    task_keys = list(json.loads(golden["complete_task_after_list"]["messages"][2]["content"])[0])
    seen = set()
    for row in rows:
        for prev, msg in zip(row["messages"], row["messages"][1:]):
            if msg["role"] != "tool":
                continue
            value = json.loads(msg["content"])
            assert pc.to_json(value) == msg["content"]  # byte format of the golden results
            if isinstance(value, list) and value and "event_id" in value[0]:
                assert all(list(item) == event_keys for item in value)
                assert all(re.fullmatch(r"[0-9a-f]{8}", item["event_id"]) for item in value)
                seen.add("events")
            if isinstance(value, list) and value and "task_id" in value[0]:
                assert all(list(item) == task_keys for item in value)
                assert all(re.fullmatch(r"[0-9a-f]{8}", item["task_id"]) for item in value)
                assert any(item["due_date"] is None for item in value)
                seen.add("tasks")
    assert seen == {"events", "tasks"}


def test_call_counts_counts_tool_calls_per_function():
    rows = [
        {"tool_calls": [{"name": "searchContacts", "arguments": {}}]},
        {"tool_calls": [{"name": "makeCall", "arguments": {}}, {"name": "list_tasks", "arguments": {}}]},
        {"tool_calls": [{"name": "searchContacts", "arguments": {}}]},
        {"tool_calls": []},
    ]
    assert syn.call_counts(rows) == {"searchContacts": 2, "makeCall": 1, "list_tasks": 1}


def test_send_message_flow_matches_the_golden_shape(rows):
    # Same shape as the golden cases after_tool_result / final_answer_after_tool_result.
    scenario = next(s for s in _scenarios(rows).values() if s[0]["kind"] == "send_message")
    assert [len(r["messages"]) for r in scenario] == [1, 3, 5]
    assert [[c["name"] for c in r["tool_calls"]] for r in scenario] == [["searchContacts"], ["sendMessage"], []]
    assert scenario[2]["messages"][-1]["content"].startswith('"Message sent to: ')
    assert not scenario[2]["completion"].startswith("<tool_call>")


def test_new_functions_are_the_calendar_and_todo_functions_besides_create_calendar_event():
    assert syn.NEW_FUNCTIONS == (APPS["CalendarApp"] | APPS["TodoApp"]) - {"create_calendar_event"}
    assert len(syn.NEW_FUNCTIONS) == 8


def test_counts_rows_per_function_kind_and_category():
    def row(scenario, kind, category, *names):
        return {"scenario": scenario, "kind": kind, "category": category, "tool_calls": [{"name": n, "arguments": {}} for n in names]}

    rows = [
        row("s0", "complete_task", "multi_turn", "list_tasks"),
        row("s0", "complete_task", "multi_turn", "complete_task"),
        row("s1", "search_contact", "single", "searchContacts"),
        row("s1", "search_contact", "single"),
        row("s2", "cross_event_and_task", "cross_app", "create_task", "create_task"),
    ]
    assert syn.counts(rows) == {
        "rows": 5,
        "scenarios": 3,
        "rows_with_new_functions": 3,
        "calls_per_function": {"create_task": 2, "list_tasks": 1, "complete_task": 1, "searchContacts": 1},
        "rows_per_function": {"(no call)": 1, "complete_task": 1, "create_task": 1, "list_tasks": 1, "searchContacts": 1},
        "rows_per_category": {"cross_app": 1, "multi_turn": 2, "single": 2},
        "scenarios_per_category": {"cross_app": 1, "multi_turn": 1, "single": 1},
        "rows_per_kind": {"complete_task": 2, "cross_event_and_task": 1, "search_contact": 2},
        "scenarios_per_kind": {"complete_task": 1, "cross_event_and_task": 1, "search_contact": 1},
    }


def test_complete_task_flow_matches_the_golden_shape(rows):
    # Same shape as the golden case complete_task_after_list.
    scenario = next(s for s in _scenarios(rows).values() if s[0]["kind"] == "complete_task")
    assert [len(r["messages"]) for r in scenario] == [1, 3]
    assert [[c["name"] for c in r["tool_calls"]] for r in scenario] == [["list_tasks"], ["complete_task"]]
