"""Regenerate the `cases` of contract/prompt_contract.json.

Prompts and model outputs come from the official Qwen3-4B chat template
(transformers `apply_chat_template`, enable_thinking=False), not from our own
renderer, so the golden file is an independent reference for the Python and
Kotlin renderers. The expected tool calls are written by hand below.

Usage: uv run python scripts/make_golden.py
"""

import json
from datetime import datetime

from transformers import AutoTokenizer

from toolcall_slm.prompt_contract import CONTRACT_PATH, load_contract

QWEN3_REPO = "Qwen/Qwen3-4B"
QWEN3_REVISION = "1cfa9a7208912126459214e8b04321603b3df60c"
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

SEARCH_ALICE = {"name": "searchContacts", "arguments": {"query": "Alice", "contactType": "INDIVIDUAL"}}
ALICE_RESULT = json.dumps(
    [{"contactDisplayName": "Alice Kim", "contactType": "INDIVIDUAL", "endpointValue": "alice_kim", "endpointDisplayName": "Alice Kim"}]
)
SEND_ALICE = {"name": "sendMessage", "arguments": {"endpointValue": "alice_kim", "messageBody": "I'm running late"}}

# Tool results of the list functions: the JSON of the returned list, as `json.dumps(..., ensure_ascii=False)`
# writes it. CalendarApp and TodoApp return exactly this text. A task without a due date has `"due_date": null`.
LIST_EVENTS = {"name": "list_calendar_events", "arguments": {"date": "2026-12-02"}}
EVENTS_RESULT = json.dumps(
    [
        {"event_id": "3f9a1c2e", "title": "Meeting with Mina", "datetime": "2026-12-02T14:00:00"},
        {"event_id": "b07d4e81", "title": "Dentist", "datetime": "2026-12-02T17:30:00"},
    ],
    ensure_ascii=False,
)
LIST_TASKS = {"name": "list_tasks", "arguments": {}}
TASKS_RESULT = json.dumps(
    [
        {"task_id": "5c2e9b70", "title": "Buy milk", "due_date": "2026-12-01"},
        {"task_id": "e41a07d3", "title": "Pay rent", "due_date": "2026-12-03"},
        {"task_id": "9d6f3a15", "title": "Call the plumber", "due_date": None},
    ],
    ensure_ascii=False,
)

# (id, now, conversation before the model's turn, model turn)
# The model turn is either a list of tool calls or a plain text answer.
CASES = [
    (
        "single_call",
        "2025-06-04T15:29:23",
        [{"role": "user", "content": 'Please set a reminder for a "Team Sync Meeting" this Friday, June 6th, 2025, at 2 PM.'}],
        [{"name": "create_calendar_event", "arguments": {"title": "Team Sync Meeting", "datetime": "2025-06-06T14:00:00"}}],
    ),
    (
        "multi_call_non_ascii",
        "2024-11-30T09:05:00",
        [
            {
                "role": "user",
                "content": "Add buying croissants at Café Mogador to my to-do list for Monday, "
                "and put lunch with Mina at 12:30 on Monday in my calendar.",
            }
        ],
        [
            {"name": "create_task", "arguments": {"title": "Buy croissants at Café Mogador", "due_date": "2024-12-02"}},
            {"name": "create_calendar_event", "arguments": {"title": "Lunch with Mina", "datetime": "2024-12-02T12:30:00"}},
        ],
    ),
    (
        "list_calendar_events",
        "2026-12-01T18:40:00",
        [{"role": "user", "content": "Push my meeting with Mina tomorrow to 4 PM."}],
        [LIST_EVENTS],
    ),
    (
        "update_calendar_event_after_list",
        "2026-12-01T18:40:00",
        [
            {"role": "user", "content": "Push my meeting with Mina tomorrow to 4 PM."},
            {"role": "assistant", "content": "", "tool_calls": [LIST_EVENTS]},
            {"role": "tool", "content": EVENTS_RESULT},
        ],
        [{"name": "update_calendar_event", "arguments": {"event_id": "3f9a1c2e", "datetime": "2026-12-02T16:00:00"}}],
    ),
    (
        "delete_calendar_event_after_list",
        "2026-12-01T18:40:00",
        [
            {"role": "user", "content": "Cancel my dentist appointment tomorrow."},
            {"role": "assistant", "content": "", "tool_calls": [LIST_EVENTS]},
            {"role": "tool", "content": EVENTS_RESULT},
        ],
        [{"name": "delete_calendar_event", "arguments": {"event_id": "b07d4e81"}}],
    ),
    (
        "complete_task_after_list",
        "2026-12-01T18:40:00",
        [
            {"role": "user", "content": "I bought the milk."},
            {"role": "assistant", "content": "", "tool_calls": [LIST_TASKS]},
            {"role": "tool", "content": TASKS_RESULT},
        ],
        [{"name": "complete_task", "arguments": {"task_id": "5c2e9b70"}}],
    ),
    (
        "update_and_delete_tasks_after_list",
        "2026-12-01T18:40:00",
        [
            {"role": "user", "content": "Move paying the rent to Friday and drop calling the plumber from my to-do list."},
            {"role": "assistant", "content": "", "tool_calls": [LIST_TASKS]},
            {"role": "tool", "content": TASKS_RESULT},
        ],
        [
            {"name": "update_task", "arguments": {"task_id": "e41a07d3", "due_date": "2026-12-04"}},
            {"name": "delete_task", "arguments": {"task_id": "9d6f3a15"}},
        ],
    ),
    (
        "after_tool_result",
        "2026-12-01T18:40:00",
        [
            {"role": "user", "content": "Tell Alice on ChatApp that I'm running late."},
            {"role": "assistant", "content": "", "tool_calls": [SEARCH_ALICE]},
            {"role": "tool", "content": ALICE_RESULT},
        ],
        [SEND_ALICE],
    ),
    (
        "final_answer_after_tool_result",
        "2026-12-01T18:40:00",
        [
            {"role": "user", "content": "Tell Alice on ChatApp that I'm running late."},
            {"role": "assistant", "content": "", "tool_calls": [SEARCH_ALICE]},
            {"role": "tool", "content": ALICE_RESULT},
            {"role": "assistant", "content": "", "tool_calls": [SEND_ALICE]},
            {"role": "tool", "content": json.dumps("Message sent to: Alice Kim.")},
        ],
        "I told Alice Kim that you're running late.",
    ),
    (
        "make_call_after_search",
        "2026-12-01T18:40:00",
        [
            {"role": "user", "content": "Call Alice."},
            {"role": "assistant", "content": "", "tool_calls": [SEARCH_ALICE]},
            {"role": "tool", "content": ALICE_RESULT},
        ],
        [{"name": "makeCall", "arguments": {"endpointValue": "alice_kim"}}],
    ),
]


def system_content(now: str) -> str:
    dt = datetime.fromisoformat(now)
    return f"Current date and time given in YYYY-MM-DDTHH:MM:SS format: {now}\nDay of week is {WEEKDAYS[dt.weekday()]}"


def main() -> None:
    tok = AutoTokenizer.from_pretrained(QWEN3_REPO, revision=QWEN3_REVISION)
    contract = load_contract()
    tools = contract["tools"]

    def render(messages, **kw):
        return tok.apply_chat_template(messages, tools=tools, tokenize=False, enable_thinking=False, **kw)

    cases = []
    for case_id, now, messages, model_turn in CASES:
        full_messages = [{"role": "system", "content": system_content(now)}, *messages]
        prompt = render(full_messages, add_generation_prompt=True)
        if isinstance(model_turn, str):
            final = {"role": "assistant", "content": model_turn}
            tool_calls = []
        else:
            final = {"role": "assistant", "content": "", "tool_calls": model_turn}
            tool_calls = model_turn
        full = render([*full_messages, final], add_generation_prompt=False)
        # The template renders the final assistant turn as the generation prompt
        # (with its empty think block) followed by the model output.
        suffix = "<|im_end|>\n"
        assert full.startswith(prompt) and full.endswith(suffix), case_id
        cases.append(
            {
                "id": case_id,
                "now": now,
                "messages": messages,
                "prompt": prompt,
                "model_output": full[len(prompt) : -len(suffix)],
                "tool_calls": tool_calls,
            }
        )

    contract["cases"] = cases
    CONTRACT_PATH.write_text(json.dumps(contract, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(cases)} cases to {CONTRACT_PATH}")


if __name__ == "__main__":
    main()
