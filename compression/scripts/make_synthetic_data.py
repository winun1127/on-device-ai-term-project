"""Generate the demo test set for the CalendarApp/TodoApp/ChatApp prompt contract.

Writes data/synthetic/demo_test.jsonl (git-ignored) and data/synthetic/stats.json
(committed). Every row is parsed back and must give its tool calls. All rows are
for evaluation; nothing here goes into training data.

data/final/train.jsonl (the training data of the current final model) was made by
the generator before ticket 18 (git history: ticket 05); data/final/stats.json
records it.

Usage: uv run python scripts/make_synthetic_data.py [--seed 0]
"""

import argparse
import collections
import hashlib
import json
from pathlib import Path

from toolcall_slm import prompt_contract as pc
from toolcall_slm import synthetic as syn

DATA = Path(__file__).resolve().parents[1] / "data"


def _check_round_trip(rows: list[dict], tools: list[dict]) -> None:
    for row in rows:
        parsed = pc.parse_tool_calls(row["completion"].removesuffix(pc.END_OF_TURN), tools=tools)
        if parsed != row["tool_calls"]:
            raise AssertionError(f"round-trip mismatch in {row['id']}: {parsed} != {row['tool_calls']}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    tools = pc.load_tools()
    rows = syn.generate(seed=args.seed, tools=tools)
    _check_round_trip(rows, tools)

    path = DATA / "synthetic" / "demo_test.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode("utf-8")
    path.write_bytes(data)
    print(f"{len(rows)} rows -> {path}")

    stats = {
        "seed": args.seed,
        "contract_tool_names": [t["function"]["name"] for t in tools],
        "new_functions": sorted(syn.NEW_FUNCTIONS),
        "sha256": hashlib.sha256(data).hexdigest(),
        "round_trip_ok": len(rows),
        **syn.counts(rows),
        "calls_per_row": dict(sorted(collections.Counter(len(r["tool_calls"]) for r in rows).items())),
        "max_prompt_chars": max(len(r["prompt"]) for r in rows),
        "max_completion_chars": max(len(r["completion"]) for r in rows),
    }
    (DATA / "synthetic" / "stats.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
