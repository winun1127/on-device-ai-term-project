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
        [{"role": "user", "content": "Turn on the flashlight and show me Café Mogador on the map."}],
        [
            {"name": "turn_on_flashlight", "arguments": {}},
            {"name": "show_map", "arguments": {"query": "Café Mogador"}},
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
