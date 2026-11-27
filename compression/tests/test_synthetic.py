import json
from datetime import datetime

import pytest

from toolcall_slm import prompt_contract as pc
from toolcall_slm import synthetic as syn

CHATAPP = {"searchContacts", "sendMessage", "makeCall"}
# The cross-app scenarios still call Mobile Actions functions that the CalendarApp/TodoApp
# contract dropped; ticket 18 rewrites the generator for the new contract.
OLD_SCENARIOS = pytest.mark.xfail(strict=True, reason="cross-app scenarios use functions no longer in the contract (ticket 18)")


@pytest.fixture(scope="module")
def data():
    return syn.generate(seed=0)


def _rows(data):
    return data["train"] + data["demo_test"]


def test_same_seed_gives_same_data(data):
    assert syn.generate(seed=0) == data
    assert syn.generate(seed=1) != data


@OLD_SCENARIOS
def test_every_row_round_trips_through_the_contract_renderer_and_parser(data):
    for row in _rows(data):
        now = datetime.fromisoformat(row["now"])
        assert row["prompt"] == pc.render_prompt(row["messages"], now=now)
        assert row["completion"].endswith(pc.END_OF_TURN)
        assert pc.parse_tool_calls(row["completion"].removesuffix(pc.END_OF_TURN)) == row["tool_calls"]


def test_chatapp_actions_use_the_endpoint_value_from_a_search_result_turn(data):
    checked = 0
    for row in _rows(data):
        for call in row["tool_calls"]:
            if call["name"] not in ("sendMessage", "makeCall"):
                continue
            # The history ends with the searchContacts call and its result.
            assistant, tool = row["messages"][-2], row["messages"][-1]
            assert [c["name"] for c in assistant["tool_calls"]] == ["searchContacts"]
            results = json.loads(tool["content"])
            assert call["arguments"]["endpointValue"] in [r["endpointValue"] for r in results]
            checked += 1
    assert checked > 0


@OLD_SCENARIOS
def test_covers_each_chatapp_function_evenly_and_includes_cross_app_turns(data):
    counts = syn.call_counts(data["train"])
    assert CHATAPP <= set(counts)
    actions = [counts["sendMessage"], counts["makeCall"]]
    assert min(actions) / max(actions) > 0.6
    assert 900 <= len(_rows(data)) <= 1200

    tool_names = {t["function"]["name"] for t in pc.load_tools()}
    cross = [r for r in _rows(data) if r["kind"].startswith("cross_")]
    assert cross
    # A cross-app scenario calls a ChatApp function and a Mobile Actions function.
    for scenario in {r["scenario"] for r in cross}:
        names = {c["name"] for r in cross if r["scenario"] == scenario for c in r["tool_calls"]}
        assert names & CHATAPP and names & (tool_names - CHATAPP), names
    kinds = {r["kind"] for r in cross}
    mobile = {c["name"] for r in cross for c in r["tool_calls"]} - CHATAPP
    assert len(kinds) >= 4 and len(mobile) >= 4, (kinds, mobile)


def test_demo_test_set_is_about_100_rows_and_shares_no_instruction_with_train(data):
    test, train = data["demo_test"], data["train"]
    assert 90 <= len(test) <= 120
    assert {r["split"] for r in test} == {"demo_test"} and {r["split"] for r in train} == {"train"}
    instructions = lambda rows: {r["messages"][0]["content"] for r in rows}  # noqa: E731
    assert not instructions(test) & instructions(train)
    # Whole scenarios are held out, including cross-app ones.
    assert not {r["scenario"] for r in test} & {r["scenario"] for r in train}
    assert {r["kind"] for r in test} == {r["kind"] for r in train}


def test_call_counts_counts_tool_calls_per_function():
    rows = [
        {"tool_calls": [{"name": "searchContacts", "arguments": {}}]},
        {"tool_calls": [{"name": "makeCall", "arguments": {}}, {"name": "turn_on_flashlight", "arguments": {}}]},
        {"tool_calls": [{"name": "searchContacts", "arguments": {}}]},
        {"tool_calls": []},
    ]
    assert syn.call_counts(rows) == {"searchContacts": 2, "makeCall": 1, "turn_on_flashlight": 1}


def test_send_message_flow_matches_the_golden_shape(data):
    # Same shape as the golden cases after_tool_result / final_answer_after_tool_result.
    rows = [r for r in _rows(data) if r["kind"] == "send_message"]
    scenario = [r for r in rows if r["scenario"] == rows[0]["scenario"]]
    assert [len(r["messages"]) for r in scenario] == [1, 3, 5]
    assert [[c["name"] for c in r["tool_calls"]] for r in scenario] == [["searchContacts"], ["sendMessage"], []]
    assert scenario[2]["messages"][-1]["content"].startswith('"Message sent to: ')
    assert not scenario[2]["completion"].startswith("<tool_call>")
