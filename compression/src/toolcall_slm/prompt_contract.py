"""Prompt contract shared by training data, evaluation and the Android provider.

The golden file `contract/prompt_contract.json` (repo root) is the source of truth.
The renderer reproduces the Qwen3-4B chat template with tools and
enable_thinking=False for the message shapes we use:

- user:      {"role": "user", "content": str}
- assistant: {"role": "assistant", "content": str, "tool_calls": [{"name", "arguments"}]}
- tool:      {"role": "tool", "content": str}  (the function result, verbatim)

The system message is not passed in; it is built from `now`.
"""

import json
import re
from datetime import datetime
from pathlib import Path

CONTRACT_PATH = Path(__file__).resolve().parents[3] / "contract" / "prompt_contract.json"

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

_TOOLS_HEADER = (
    "# Tools\n\nYou may call one or more functions to assist with the user query.\n\n"
    "You are provided with function signatures within <tools></tools> XML tags:\n<tools>"
)
_TOOLS_FOOTER = (
    "\n</tools>\n\nFor each function call, return a json object with function name and arguments "
    "within <tool_call></tool_call> XML tags:\n<tool_call>\n"
    '{"name": <function-name>, "arguments": <args-json-object>}\n</tool_call>'
)
# Generation prompt with thinking switched off: an empty think block.
GENERATION_PROMPT = "<|im_start|>assistant\n<think>\n\n</think>\n\n"
END_OF_TURN = "<|im_end|>"


def load_contract(path: Path = CONTRACT_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_tools(path: Path = CONTRACT_PATH) -> list[dict]:
    """The demo function tool definitions, in their fixed order."""
    return load_contract(path)["tools"]


def to_json(value) -> str:
    """JSON as the Qwen3 template's `tojson` writes it: `, ` and `: ` separators, no ASCII escaping."""
    return json.dumps(value, ensure_ascii=False)


def system_content(now: datetime) -> str:
    stamp = now.strftime("%Y-%m-%dT%H:%M:%S")
    return f"Current date and time given in YYYY-MM-DDTHH:MM:SS format: {stamp}\nDay of week is {WEEKDAYS[now.weekday()]}"


def render_tool_calls(tool_calls: list[dict], content: str = "") -> str:
    """An assistant turn's text (without the end-of-turn token): content then one block per call."""
    out = content
    for i, call in enumerate(tool_calls):
        if i > 0 or content:
            out += "\n"
        out += '<tool_call>\n{"name": "' + call["name"] + '", "arguments": ' + to_json(call["arguments"]) + "}\n</tool_call>"
    return out


class ToolCallParseError(ValueError):
    """The model output is not a well-formed list of <tool_call> blocks."""


class UnknownFunctionError(ToolCallParseError):
    """A tool call names a function that is not in the tool list."""


_THINK_BLOCK = re.compile(r"\A\s*<think>.*?</think>", re.DOTALL)
_TOOL_CALL_BLOCK = re.compile(r"<tool_call>(.*?)</tool_call>", re.DOTALL)


def parse_tool_calls(text: str, tools: list[dict] | None = None) -> list[dict]:
    """Tool calls in a model output, in order. A plain text answer has none.

    Raises ToolCallParseError for malformed blocks and UnknownFunctionError for
    names that are not in `tools` (default: the demo functions).
    """
    if tools is None:
        tools = load_tools()
    known = {t["function"]["name"] for t in tools}
    text = _THINK_BLOCK.sub("", text, count=1)

    calls = []
    for block in _TOOL_CALL_BLOCK.findall(text):
        try:
            obj = json.loads(block)
        except json.JSONDecodeError as e:
            raise ToolCallParseError(f"invalid JSON in <tool_call>: {e}") from e
        if not isinstance(obj, dict) or not isinstance(obj.get("name"), str) or not isinstance(obj.get("arguments"), dict):
            raise ToolCallParseError(f'<tool_call> must be {{"name": str, "arguments": object}}, got: {block.strip()}')
        if obj["name"] not in known:
            raise UnknownFunctionError(f"unknown function: {obj['name']}")
        calls.append({"name": obj["name"], "arguments": obj["arguments"]})

    if text.count("<tool_call>") != len(calls) or text.count("</tool_call>") != len(calls):
        raise ToolCallParseError("unbalanced <tool_call> tags")
    return calls


def render_prompt(messages: list[dict], now: datetime, tools: list[dict] | None = None) -> str:
    """The full prompt up to and including the generation prompt for the model's next turn."""
    if tools is None:
        tools = load_tools()
    out = "<|im_start|>system\n" + system_content(now) + "\n\n" + _TOOLS_HEADER
    for tool in tools:
        out += "\n" + to_json(tool)
    out += _TOOLS_FOOTER + END_OF_TURN + "\n"

    for i, msg in enumerate(messages):
        role = msg["role"]
        if role == "user":
            out += "<|im_start|>user\n" + msg["content"] + END_OF_TURN + "\n"
        elif role == "assistant":
            # Earlier assistant turns are rendered without a think block, as the template does.
            out += "<|im_start|>assistant\n" + render_tool_calls(msg.get("tool_calls") or [], msg.get("content") or "")
            out += END_OF_TURN + "\n"
        elif role == "tool":
            if i == 0 or messages[i - 1]["role"] != "tool":
                out += "<|im_start|>user"
            out += "\n<tool_response>\n" + msg["content"] + "\n</tool_response>"
            if i == len(messages) - 1 or messages[i + 1]["role"] != "tool":
                out += END_OF_TURN + "\n"
        else:
            raise ValueError(f"unsupported role: {role!r}")
    return out + GENERATION_PROMPT
