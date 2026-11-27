"""Generate the synthetic training data and the demo test set (ADR-0005).

Writes data/synthetic/train.jsonl and data/synthetic/demo_test.jsonl (git-ignored)
and data/synthetic/stats.json (committed). The two splits use different seeds and
share no instruction template, name, title or message body. Every row is parsed
back and must give its tool calls, and every row must fit the SFT max_seq_len in
Qwen3-4B tokens.

data/final/ holds the first attempt's training data record (ADR-0003); it is not
written here.

Usage: uv run python scripts/make_synthetic_data.py [--train-seed 1] [--test-seed 0]
"""

import argparse
import collections
import hashlib
import json
from pathlib import Path

from transformers import AutoTokenizer

from toolcall_slm import prompt_contract as pc
from toolcall_slm import synthetic as syn
from toolcall_slm.training import TrainConfig

DATA = Path(__file__).resolve().parents[1] / "data"
QWEN3_REPO = "Qwen/Qwen3-4B"
QWEN3_REVISION = "1cfa9a7208912126459214e8b04321603b3df60c"
FILES = {"train": "train.jsonl", "demo_test": "demo_test.jsonl"}


def _check_round_trip(rows: list[dict], tools: list[dict]) -> None:
    for row in rows:
        parsed = pc.parse_tool_calls(row["completion"].removesuffix(pc.END_OF_TURN), tools=tools)
        if parsed != row["tool_calls"]:
            raise AssertionError(f"round-trip mismatch in {row['id']}: {parsed} != {row['tool_calls']}")


def _max_tokens(rows: list[dict], tokenizer) -> int:
    """Most prompt + completion tokens in one row; an error if a row would not fit SFT."""
    lengths = tokenizer([r["prompt"] + r["completion"] for r in rows], add_special_tokens=False)["input_ids"]
    longest = max(len(ids) for ids in lengths)
    if longest > TrainConfig().max_seq_len:
        raise AssertionError(f"a row has {longest} tokens > max_seq_len {TrainConfig().max_seq_len}")
    return longest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train-seed", type=int, default=1)
    parser.add_argument("--test-seed", type=int, default=0)
    args = parser.parse_args()
    if args.train_seed == args.test_seed:
        parser.error("the training data and the demo test set need different seeds")

    tools = pc.load_tools()
    tokenizer = AutoTokenizer.from_pretrained(QWEN3_REPO, revision=QWEN3_REVISION)
    stats = {
        "contract_tool_names": [t["function"]["name"] for t in tools],
        "new_functions": sorted(syn.NEW_FUNCTIONS),
    }
    for split, seed in (("train", args.train_seed), ("demo_test", args.test_seed)):
        rows = syn.generate(split, seed=seed, tools=tools)
        _check_round_trip(rows, tools)

        path = DATA / "synthetic" / FILES[split]
        path.parent.mkdir(parents=True, exist_ok=True)
        data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode("utf-8")
        path.write_bytes(data)
        print(f"{split}: {len(rows)} rows -> {path}")

        stats[split] = {
            "seed": seed,
            "file": FILES[split],
            "sha256": hashlib.sha256(data).hexdigest(),
            "round_trip_ok": len(rows),
            **syn.counts(rows),
            "calls_per_row": dict(sorted(collections.Counter(len(r["tool_calls"]) for r in rows).items())),
            "max_prompt_chars": max(len(r["prompt"]) for r in rows),
            "max_completion_chars": max(len(r["completion"]) for r in rows),
            "max_tokens": _max_tokens(rows, tokenizer),
        }
    (DATA / "synthetic" / "stats.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
