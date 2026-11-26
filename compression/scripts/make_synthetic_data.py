"""Generate the synthetic ChatApp data and the final training data.

Writes (the .jsonl files are git-ignored, the stats are committed):
- data/synthetic/{train,demo_test}.jsonl, data/synthetic/stats.json
- data/final/train.jsonl = data/mobile_actions/train.jsonl + data/synthetic/train.jsonl,
  data/final/stats.json

Needs data/mobile_actions/train.jsonl (scripts/convert_mobile_actions.py).
Every row is parsed back and must give its tool calls.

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


def _write(path: Path, rows: list[dict]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode("utf-8")
    path.write_bytes(data)
    print(f"{len(rows)} rows -> {path}")
    return hashlib.sha256(data).hexdigest()


def _summary(rows: list[dict], sha256: str) -> dict:
    return {
        "rows": len(rows),
        "sha256": sha256,
        "round_trip_ok": len(rows),
        "calls_per_row": dict(sorted(collections.Counter(len(r["tool_calls"]) for r in rows).items())),
        "calls_per_function": syn.call_counts(rows),
        "max_prompt_chars": max(len(r["prompt"]) for r in rows),
        "max_completion_chars": max(len(r["completion"]) for r in rows),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    tools = pc.load_tools()
    synthetic = syn.generate(seed=args.seed, tools=tools)
    mobile_path = DATA / "mobile_actions" / "train.jsonl"
    mobile = [json.loads(line) for line in mobile_path.read_text(encoding="utf-8").splitlines()]
    final = mobile + synthetic["train"]

    for rows in (synthetic["train"], synthetic["demo_test"], final):
        _check_round_trip(rows, tools)
    test_instructions = {r["messages"][0]["content"] for r in synthetic["demo_test"]}
    overlap = test_instructions & {r["messages"][0]["content"] for r in final}
    if overlap:
        raise AssertionError(f"demo test instructions found in training data: {sorted(overlap)[:5]}")

    syn_stats = {
        "seed": args.seed,
        "demo_test_fraction": syn.DEMO_TEST_FRACTION,
        "contract_tool_names": [t["function"]["name"] for t in tools],
        "splits": {},
    }
    for split in ("train", "demo_test"):
        rows = synthetic[split]
        summary = _summary(rows, _write(DATA / "synthetic" / f"{split}.jsonl", rows))
        summary["scenarios"] = len({r["scenario"] for r in rows})
        summary["rows_per_kind"] = dict(collections.Counter(r["kind"] for r in rows))
        summary["instruction_overlap_with_final_train"] = len(overlap) if split == "demo_test" else None
        syn_stats["splits"][split] = summary
    (DATA / "synthetic" / "stats.json").write_text(json.dumps(syn_stats, indent=2) + "\n", encoding="utf-8")

    final_stats = {
        "sources": {"mobile_actions_train": len(mobile), f"synthetic_train_seed{args.seed}": len(synthetic["train"])},
        **_summary(final, _write(DATA / "final" / "train.jsonl", final)),
    }
    (DATA / "final" / "stats.json").write_text(json.dumps(final_stats, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
