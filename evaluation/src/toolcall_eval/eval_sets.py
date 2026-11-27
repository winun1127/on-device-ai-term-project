"""Eval sets: each example is a rendered prompt plus a way to score the model's output.

- mobile_actions: Mobile Actions eval split (961 rows), each row's own tools (as in the dataset), exact match.
- demo_test:      synthetic CalendarApp/TodoApp/ChatApp rows (112, ticket 18), demo function tools, exact match;
                  also scored on the rows that use a function the final model was not trained on.
- bfcl_simple:    BFCL v4 non-live `simple_python` (400), BFCL's own tools, BFCL AST checker.
- bfcl_multiple:  BFCL v4 non-live `multiple` (200), BFCL's own tools, BFCL AST checker.

The first two read the jsonl files that compression/scripts generate (git-ignored).
BFCL prompts are rendered with the same Qwen3 renderer as our data, but with the BFCL
function docs as the tool list instead of the demo functions.
"""

import copy
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from toolcall_slm.prompt_contract import CONTRACT_PATH, ToolCallParseError, load_tools, parse_tool_calls, render_prompt
from toolcall_slm.synthetic import NEW_FUNCTIONS

from toolcall_eval.scoring import Score, score_output

DATA_DIR = CONTRACT_PATH.parents[1] / "compression" / "data"
EXACT_SET_FILES = {
    "mobile_actions": DATA_DIR / "mobile_actions" / "eval.jsonl",
    "demo_test": DATA_DIR / "synthetic" / "demo_test.jsonl",
}
BFCL_CATEGORIES = {"bfcl_simple": "simple_python", "bfcl_multiple": "multiple"}
EVAL_SETS = [*EXACT_SET_FILES, *BFCL_CATEGORIES]
# Per eval set: subset name -> functions; summaries report accuracy on the rows using any of them.
EVAL_SUBSETS = {"demo_test": {"new_functions": NEW_FUNCTIONS}}

# BFCL questions don't depend on the date, but our prompt always carries one; keep it fixed.
BFCL_NOW = datetime(2025, 1, 1, 12, 0, 0)
# ast_checker only uses the model name to look up `underscore_to_dot`; any Qwen3 FC entry
# with underscore_to_dot=False (function names keep their dots) gives the same checks.
BFCL_CHECKER_MODEL = "Qwen/Qwen3-0.6B-FC"


@dataclass
class ExactExample:
    id: str
    prompt: str
    gold: list[dict]  # [{"name", "arguments"}], [] = a plain text answer is expected
    tools: list[dict]
    kind: str | None = None  # synthetic scenario kind, for per-kind breakdowns
    category: str | None = None  # synthetic scenario category: single, multi_turn, cross_app

    @property
    def functions(self) -> list[str]:
        return [c["name"] for c in self.gold]

    def score(self, output: str) -> Score:
        return score_output(output, self.gold, self.tools)


@dataclass
class BfclExample:
    id: str
    prompt: str
    gold: list[dict]  # BFCL possible answers: [{name: {param: [acceptable values]}}]
    tools: list[dict]  # BFCL function docs wrapped as {"type": "function", "function": doc}
    category: str = ""
    kind: str | None = field(default=None, init=False)

    @property
    def functions(self) -> list[str]:
        return [next(iter(answer)) for answer in self.gold]

    def score(self, output: str) -> Score:
        from bfcl_eval.constants.enums import Language
        from bfcl_eval.eval_checker.ast_eval.ast_checker import ast_checker

        try:
            calls = parse_tool_calls(output, self.tools)
        except ToolCallParseError as e:
            return Score(False, f"parse: {e}")
        decoded = [{c["name"]: c["arguments"]} for c in calls]
        docs = [t["function"] for t in self.tools]
        try:
            checked = ast_checker(docs, decoded, self.gold, Language.PYTHON, self.category, BFCL_CHECKER_MODEL)
        except Exception as e:  # the checker can choke on odd argument values; that is a wrong answer
            return Score(False, f"checker: {e!r}", calls)
        if not checked["valid"]:
            return Score(False, f"mismatch: {checked.get('error_type', '')}", calls)
        return Score(True, None, calls)


def _read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def _load_exact(path: Path) -> list[ExactExample]:
    if not path.exists():
        raise FileNotFoundError(
            f"{path} is missing; regenerate it with `cd compression && uv run python scripts/convert_mobile_actions.py "
            "&& uv run python scripts/make_synthetic_data.py --seed 0`"
        )
    # Mobile Actions rows carry their own tool list; the demo test set uses the prompt contract.
    contract_tools = load_tools()
    return [
        ExactExample(r["id"], r["prompt"], r["tool_calls"], r.get("tools", contract_tools), r.get("kind"), r.get("category"))
        for r in _read_jsonl(path)
    ]


def _load_bfcl(category: str) -> list[BfclExample]:
    from bfcl_eval.constants.eval_config import POSSIBLE_ANSWER_PATH, PROMPT_PATH
    from bfcl_eval.utils import add_language_specific_hint_to_function_doc

    filename = f"BFCL_v4_{category}.json"
    entries = add_language_specific_hint_to_function_doc(_read_jsonl(PROMPT_PATH / filename))
    answers = {a["id"]: a["ground_truth"] for a in _read_jsonl(POSSIBLE_ANSWER_PATH / filename)}
    examples = []
    for entry in entries:
        tools = [{"type": "function", "function": copy.deepcopy(doc)} for doc in entry["function"]]
        prompt = render_prompt(entry["question"][0], BFCL_NOW, tools)
        examples.append(BfclExample(entry["id"], prompt, answers[entry["id"]], tools, category))
    return examples


def load_eval_set(name: str) -> list[ExactExample] | list[BfclExample]:
    if name in EXACT_SET_FILES:
        return _load_exact(EXACT_SET_FILES[name])
    if name in BFCL_CATEGORIES:
        return _load_bfcl(BFCL_CATEGORIES[name])
    raise ValueError(f"unknown eval set {name!r}; choose from {EVAL_SETS}")
