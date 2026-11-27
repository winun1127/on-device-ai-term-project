"""Convert google/mobile-actions rows into the prompt format, with each row's own tools."""

import re
from datetime import datetime

from toolcall_slm import prompt_contract as pc

_DEVELOPER = re.compile(
    r"\ACurrent date and time given in YYYY-MM-DDTHH:MM:SS format: (\S+)\nDay of week is (\w+)\n"
)


def normalize_schema(schema):
    """Gemini-style upper-case types (`OBJECT`, `STRING`) to lower-case JSON Schema types."""
    if isinstance(schema, dict):
        return {k: (v.lower() if k == "type" else normalize_schema(v)) for k, v in schema.items()}
    if isinstance(schema, list):
        return [normalize_schema(v) for v in schema]
    return schema


def row_tools(row: dict) -> list[dict]:
    """The row's own tool list as `{"type": "function", "function": ...}`, in its order, lower-case types."""
    return [{"type": "function", "function": normalize_schema(raw["function"])} for raw in row["tools"]]


def convert_row(row: dict, index: int) -> dict:
    """One Mobile Actions row -> {id, split, now, messages, tools, prompt, completion, tool_calls}.

    The prompt lists the row's own tools (as BFCL does), not the prompt contract;
    `tools` keeps them for parsing and scoring. The developer turn's date and
    weekday go into the system message. Arguments in the completion follow the
    row's property order.
    """
    tools = row_tools(row)
    properties = {t["function"]["name"]: list(t["function"]["parameters"]["properties"]) for t in tools}

    developer, user, assistant = row["messages"]
    assert (developer["role"], user["role"], assistant["role"]) == ("developer", "user", "assistant")
    m = _DEVELOPER.match(developer["content"])
    if not m:
        raise ValueError(f"unexpected developer turn: {developer['content']!r}")
    now = datetime.fromisoformat(m.group(1))
    weekday = pc.WEEKDAYS[now.weekday()]
    if m.group(2) != weekday:
        raise ValueError(f"weekday {m.group(2)} does not match {m.group(1)} ({weekday})")

    tool_calls = [
        {"name": tc["function"]["name"], "arguments": tc["function"]["arguments"]} for tc in assistant["tool_calls"]
    ]
    ordered = [
        {
            "name": c["name"],
            "arguments": {
                k: c["arguments"][k]
                for k in sorted(c["arguments"], key=properties[c["name"]].index)
            },
        }
        for c in tool_calls
    ]
    messages = [{"role": "user", "content": user["content"]}]
    split = row["metadata"]
    return {
        "id": f"mobile_actions-{split}-{index:05d}",
        "split": split,
        "now": m.group(1),
        "messages": messages,
        "tools": tools,
        "prompt": pc.render_prompt(messages, now=now, tools=tools),
        "completion": pc.render_tool_calls(ordered) + pc.END_OF_TURN,
        "tool_calls": tool_calls,
    }
