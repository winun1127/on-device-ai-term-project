"""Convert google/mobile-actions rows into the prompt contract format."""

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


def _check_tools(raw_tools: list[dict], contract_tools: dict[str, dict]) -> None:
    for raw in raw_tools:
        fn = normalize_schema(raw["function"])
        expected = contract_tools.get(fn["name"])
        # Dict equality ignores property order; `required` is compared as a set.
        same = expected is not None and (
            {**fn, "parameters": {**fn["parameters"], "required": set(fn["parameters"].get("required", []))}}
            == {**expected, "parameters": {**expected["parameters"], "required": set(expected["parameters"].get("required", []))}}
        )
        if not same:
            raise ValueError(f"tool {fn['name']} differs from the prompt contract")


def convert_row(row: dict, index: int, tools: list[dict] | None = None) -> dict:
    """One Mobile Actions row -> {id, split, now, messages, prompt, completion, tool_calls}.

    The prompt lists all demo functions (not only the row's 7). The developer
    turn's date and weekday go into the system message. Arguments in the
    completion follow the contract's property order.
    """
    if tools is None:
        tools = pc.load_tools()
    contract_tools = {t["function"]["name"]: t["function"] for t in tools}
    _check_tools(row["tools"], contract_tools)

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
                for k in sorted(c["arguments"], key=list(contract_tools[c["name"]]["parameters"]["properties"]).index)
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
        "prompt": pc.render_prompt(messages, now=now, tools=tools),
        "completion": pc.render_tool_calls(ordered) + pc.END_OF_TURN,
        "tool_calls": tool_calls,
    }
