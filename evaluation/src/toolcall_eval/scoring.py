"""The exact-match scorer: one rule for every eval set that has exact gold calls.

A model output is correct iff it parses (with the prompt contract's parser) into the
same set of tool calls as the gold list:
- call order is ignored (multiset comparison);
- argument key order is ignored;
- strings (at any depth) are compared after stripping leading/trailing whitespace;
- nothing else is normalised: dates, times and numbers must match the gold text exactly.
A gold list of [] means a plain text answer is expected: correct iff there are no calls.
"""

import json
from dataclasses import dataclass

from toolcall_slm.prompt_contract import ToolCallParseError, parse_tool_calls


@dataclass
class Score:
    correct: bool
    error: str | None = None  # why it is wrong: parse error or mismatch
    predicted: list[dict] | None = None  # parsed calls, None if the output didn't parse


def _normalize(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        return {k: _normalize(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_normalize(v) for v in value]
    return value


def _canonical(calls: list[dict]) -> list[str]:
    return sorted(
        json.dumps({"name": c["name"], "arguments": _normalize(c["arguments"])}, sort_keys=True, ensure_ascii=False)
        for c in calls
    )


def score_output(output: str, gold: list[dict], tools: list[dict] | None = None) -> Score:
    """Score one model output against the gold calls. `tools` defaults to the demo functions."""
    try:
        predicted = parse_tool_calls(output, tools)
    except ToolCallParseError as e:
        return Score(False, f"parse: {e}")
    if _canonical(predicted) != _canonical(gold):
        return Score(False, "mismatch", predicted)
    return Score(True, None, predicted)
