"""Eval sets: each example is a rendered prompt plus a way to score the model's output.

- demo_test: synthetic CalendarApp/TodoApp/ChatApp rows (tickets 18, 21), demo function tools, exact match;
             also scored on the rows that use a function the final model was not trained on.

It reads the jsonl file that compression/scripts generates (git-ignored).
Mobile Actions and BFCL were dropped by ADR-0005 (ticket 20).
"""

import json
from dataclasses import dataclass
from pathlib import Path

from toolcall_slm.prompt_contract import CONTRACT_PATH, load_tools
from toolcall_slm.synthetic import NEW_FUNCTIONS

from toolcall_eval.scoring import Score, score_output

DATA_DIR = CONTRACT_PATH.parents[1] / "compression" / "data"
EXACT_SET_FILES = {"demo_test": DATA_DIR / "synthetic" / "demo_test.jsonl"}
EVAL_SETS = [*EXACT_SET_FILES]
# Per eval set: subset name -> functions; summaries report accuracy on the rows using any of them.
EVAL_SUBSETS = {"demo_test": {"new_functions": NEW_FUNCTIONS}}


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


def _read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def _load_exact(path: Path) -> list[ExactExample]:
    if not path.exists():
        raise FileNotFoundError(
            f"{path} is missing; regenerate it with `cd compression && uv run python scripts/make_synthetic_data.py --seed 0`"
        )
    tools = load_tools()
    return [
        ExactExample(r["id"], r["prompt"], r["tool_calls"], tools, r.get("kind"), r.get("category")) for r in _read_jsonl(path)
    ]


def load_eval_set(name: str) -> list[ExactExample]:
    if name in EXACT_SET_FILES:
        return _load_exact(EXACT_SET_FILES[name])
    raise ValueError(f"unknown eval set {name!r}; choose from {EVAL_SETS}")
