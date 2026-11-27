import hashlib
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
LIST_KINDS = {"list_calendar_events", "list_tasks"}


@pytest.fixture(scope="module")
def test_rows():
    return syn.generate("demo_test", seed=0)


@pytest.fixture(scope="module")
def train_rows():
    return syn.generate("train", seed=1)


@pytest.fixture(scope="module", params=["demo_test", "train"])
def rows(request, test_rows, train_rows):
    return {"demo_test": test_rows, "train": train_rows}[request.param]


def _scenarios(rows):
    out = {}
    for r in rows:
        out.setdefault(r["scenario"], []).append(r)
    return out


def _instructions(rows):
    return [s[0]["messages"][0]["content"] for s in _scenarios(rows).values()]


def _text(row):
    """What a row shows the model besides the fixed system prompt: messages and completion."""
    return "\n".join([m["content"] for m in row["messages"]] + [row["completion"]])


# --- Both splits -------------------------------------------------------------------------


def test_same_seed_gives_same_data(test_rows):
    assert syn.generate("demo_test", seed=0) == test_rows
    assert syn.generate("demo_test", seed=1) != test_rows


def test_every_row_round_trips_through_the_contract_renderer_and_parser(rows):
    for row in rows:
        now = datetime.fromisoformat(row["now"])
        assert row["prompt"] == pc.render_prompt(row["messages"], now=now)
        assert row["completion"].endswith(pc.END_OF_TURN)
        assert pc.parse_tool_calls(row["completion"].removesuffix(pc.END_OF_TURN)) == row["tool_calls"]


def test_uses_all_12_functions_in_each_category(rows):
    counts = syn.call_counts(rows)
    assert set(counts) == set().union(*APPS.values())
    assert {r["category"] for r in rows} == {"single", "multi_turn", "cross_app"}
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
        for msg in row["messages"]:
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


def test_send_message_flow_matches_the_golden_shape(rows):
    # Same shape as the golden cases after_tool_result / final_answer_after_tool_result.
    scenario = next(s for s in _scenarios(rows).values() if s[0]["kind"] == "send_message")
    assert [len(r["messages"]) for r in scenario] == [1, 3, 5]
    assert [[c["name"] for c in r["tool_calls"]] for r in scenario] == [["searchContacts"], ["sendMessage"], []]
    assert scenario[2]["messages"][-1]["content"].startswith('"Message sent to: ')
    assert not scenario[2]["completion"].startswith("<tool_call>")


def test_complete_task_flow_matches_the_golden_shape(rows):
    # Same shape as the golden case complete_task_after_list.
    scenario = next(s for s in _scenarios(rows).values() if s[0]["kind"] == "complete_task")
    assert [len(r["messages"]) for r in scenario] == [1, 3]
    assert [[c["name"] for c in r["tool_calls"]] for r in scenario] == [["list_tasks"], ["complete_task"]]


# --- Calendar event / task boundary (GLOSSARY) --------------------------------------------


def _created(rows, kind):
    return [(r["messages"][0]["content"], r["tool_calls"][0]) for r in rows if r["kind"] == kind]


def test_an_explicit_calendar_or_to_do_word_decides_against_the_title(rows):
    event_titles = {e[0] for split in syn.EVENTS.values() for e in split}
    task_titles = {t[0] for split in syn.TASKS.values() for t in split}
    seen = set()
    for text, call in _created(rows, "boundary_explicit"):
        title = call["arguments"]["title"]
        if call["name"] == "create_calendar_event":
            assert "calendar" in text and title in task_titles | {t for s in syn.NEW_TASK_TITLES.values() for t in s}
        else:
            assert call["name"] == "create_task"
            assert re.search(r"to-do|task", text) and title in event_titles | {t for s in syn.NEW_EVENT_TITLES.values() for t in s}
        seen.add(call["name"])
    assert seen == {"create_calendar_event", "create_task"}


def test_without_an_app_word_a_time_of_day_makes_an_event(rows):
    seen = set()
    for text, call in _created(rows, "boundary_time"):
        assert not re.search(r"calendar|to-do|task", text, re.IGNORECASE), text
        has_time = re.search(r"\b(AM|PM|noon)\b", text) is not None
        assert call["name"] == ("create_calendar_event" if has_time else "create_task"), text
        seen.add(call["name"])
    assert seen == {"create_calendar_event", "create_task"}


# --- The two splits ------------------------------------------------------------------------


def test_demo_test_set_is_about_1000_rows_and_train_about_10000(test_rows, train_rows):
    assert 900 <= len(test_rows) <= 1100
    assert 9000 <= len(train_rows) <= 11000
    assert {r["split"] for r in test_rows} == {"demo_test"}
    assert {r["split"] for r in train_rows} == {"train"}


def test_joined_instructions_keep_the_pronoun_i_capitalized(rows):
    for instruction in _instructions(rows):
        assert not re.search(r"\bi\b", instruction), instruction


def test_demo_test_instructions_are_unique_except_for_list_requests(test_rows):
    scenarios = [s for s in _scenarios(test_rows).values() if s[0]["kind"] not in LIST_KINDS]
    first = [s[0]["messages"][0]["content"] for s in scenarios]
    assert len(first) == len(set(first))


def _pools():
    """(name, train pool, test pool) for every split template or value list of the generator."""
    return [
        (name, value["train"], value["demo_test"])
        for name, value in vars(syn).items()
        if isinstance(value, dict) and set(value) == {"train", "demo_test"}
    ]


def test_every_action_has_6_or_more_train_and_4_or_more_test_only_templates():
    templates = [(name, tr, te) for name, tr, te in _pools() if name.endswith("_TEMPLATES")]
    assert len(templates) >= 14
    for name, train, test in templates:
        assert len(train) >= 6, name
        assert len(test) >= 4, name


def test_split_pools_share_no_template_or_value():
    for name, train, test in _pools():
        assert train and test, name
        assert not set(train) & set(test), name


def _pattern(template: str) -> re.Pattern:
    """A template as a regex: a message body may be any text, other fields have no punctuation."""
    out = ""
    for literal, field in re.findall(r"([^{]*)(\{\w+\}|$)", template):
        out += re.escape(literal)
        if field:
            out += ".+" if field == "{body}" else r"[^.,?!\"]+"
    return re.compile(out)


@pytest.mark.parametrize("this, other", [("demo_test", "train"), ("train", "demo_test")])
def test_no_instruction_matches_a_template_of_the_other_split(this, other, test_rows, train_rows):
    data = {"demo_test": test_rows, "train": train_rows}
    patterns = {
        split: [_pattern(t) for name, *pools in _pools() if name.endswith("_TEMPLATES") for t in pools[split == "demo_test"]]
        for split in data
    }
    own = [i for i in _instructions(data[this]) if any(p.fullmatch(i) for p in patterns[this])]
    assert len(own) > len(_instructions(data[this])) / 2  # the patterns do match instructions
    for instruction in _instructions(data[this]):
        assert not any(p.fullmatch(instruction) for p in patterns[other]), instruction


def _values(split: str) -> set[str]:
    """Names, titles and message bodies of one split, as regexes ({time} in a body is any time)."""
    out = set()
    for name, train, test in _pools():
        if not name.endswith("_TEMPLATES"):
            for value in train if split == "train" else test:
                text = value if isinstance(value, str) else value[0]
                out.add(r"(?<!\w)" + re.escape(text).replace(r"\{time\}", ".+?") + r"(?!\w)")
    return out


@pytest.mark.parametrize("this, other", [("demo_test", "train"), ("train", "demo_test")])
def test_no_name_title_or_body_of_one_split_appears_in_the_other(this, other, test_rows, train_rows):
    data = {"demo_test": test_rows, "train": train_rows}
    text = "\n".join(_text(r) for r in data[other])
    for value in _values(this):
        assert not re.search(value, text), value


def test_golden_case_values_are_test_only():
    golden_events = {"Meeting with Mina", "Dentist"}
    golden_tasks = {"Buy milk", "Pay rent", "Call the plumber"}
    assert golden_events <= {e[0] for e in syn.EVENTS["demo_test"]}
    assert golden_tasks <= {t[0] for t in syn.TASKS["demo_test"]}
    assert {"Alice", "Bob"} <= set(syn.FIRST_NAMES["demo_test"])


# The training data the tuned base (ticket 22) was trained on; growing the demo test set must not change it.
TRAIN_SHA256 = "fd50f4a967989d755bdcb894d4bdfe06219b146f90ca97b2dd43107279cc9687"


def test_train_split_is_byte_identical_to_the_tuned_base_training_data(train_rows):
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in train_rows).encode("utf-8")
    assert hashlib.sha256(data).hexdigest() == TRAIN_SHA256


# --- SFT format ---------------------------------------------------------------------------


def test_train_rows_are_the_qwen3_chat_template_of_their_conversation(train_rows):
    transformers = pytest.importorskip("transformers")
    try:
        tok = transformers.AutoTokenizer.from_pretrained("Qwen/Qwen3-4B", local_files_only=True)
    except OSError:
        pytest.skip("Qwen3-4B tokenizer is not in the local Hugging Face cache")
    tools = pc.load_tools()
    for row in train_rows[::97]:
        text = row["completion"].removesuffix(pc.END_OF_TURN)
        content = "" if row["tool_calls"] else text
        system = {"role": "system", "content": pc.system_content(datetime.fromisoformat(row["now"]))}
        turn = {"role": "assistant", "content": content, "tool_calls": row["tool_calls"]}
        expected = tok.apply_chat_template(
            [system, *row["messages"], turn], tools=tools, tokenize=False, enable_thinking=False
        )
        assert row["prompt"] + row["completion"] + "\n" == expected, row["id"]


# --- counts -------------------------------------------------------------------------------


def test_call_counts_counts_tool_calls_per_function():
    rows = [
        {"tool_calls": [{"name": "searchContacts", "arguments": {}}]},
        {"tool_calls": [{"name": "makeCall", "arguments": {}}, {"name": "list_tasks", "arguments": {}}]},
        {"tool_calls": [{"name": "searchContacts", "arguments": {}}]},
        {"tool_calls": []},
    ]
    assert syn.call_counts(rows) == {"searchContacts": 2, "makeCall": 1, "list_tasks": 1}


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
