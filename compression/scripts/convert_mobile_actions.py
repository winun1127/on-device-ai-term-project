"""Convert google/mobile-actions into the prompt format, each row with its own tool list.

Writes data/mobile_actions/{train,eval}.jsonl (git-ignored) and
data/mobile_actions/stats.json (committed). Every converted row is parsed back
and must give the original tool calls.

Usage: uv run python scripts/convert_mobile_actions.py
"""

import collections
import hashlib
import json
from pathlib import Path

from huggingface_hub import hf_hub_download

from toolcall_slm import mobile_actions as ma
from toolcall_slm import prompt_contract as pc

REPO_ID = "google/mobile-actions"
REVISION = "e920309bc2acbc2e99a5e3201cf37df2b9fd9151"
LICENSE = "CC-BY-4.0"
OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "mobile_actions"


def main() -> None:
    src = Path(hf_hub_download(REPO_ID, "dataset.jsonl", repo_type="dataset", revision=REVISION))
    raw_bytes = src.read_bytes()
    rows = [json.loads(line) for line in raw_bytes.decode("utf-8").splitlines() if line.strip()]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    per_split = collections.defaultdict(list)
    for row in rows:
        split = row["metadata"]
        ex = ma.convert_row(row, index=len(per_split[split]))
        parsed = pc.parse_tool_calls(ex["completion"].removesuffix(pc.END_OF_TURN), tools=ex["tools"])
        if parsed != ex["tool_calls"]:
            raise AssertionError(f"round-trip mismatch in {ex['id']}: {parsed} != {ex['tool_calls']}")
        per_split[split].append(ex)

    stats = {
        "source": {
            "dataset": REPO_ID,
            "revision": REVISION,
            "file": "dataset.jsonl",
            "sha256": hashlib.sha256(raw_bytes).hexdigest(),
            "license": LICENSE,
            "url": f"https://huggingface.co/datasets/{REPO_ID}",
        },
        "tools": "each row's own tool list (the dataset's `tools`), not the prompt contract",
        "splits": {},
    }
    for split, examples in per_split.items():
        path = OUT_DIR / f"{split}.jsonl"
        with path.open("w", encoding="utf-8") as f:
            for ex in examples:
                f.write(json.dumps(ex, ensure_ascii=False) + "\n")
        stats["splits"][split] = {
            "rows": len(examples),
            "round_trip_ok": len(examples),
            "calls_per_row": dict(sorted(collections.Counter(len(e["tool_calls"]) for e in examples).items())),
            "calls_per_function": dict(
                collections.Counter(c["name"] for e in examples for c in e["tool_calls"]).most_common()
            ),
            "max_prompt_chars": max(len(e["prompt"]) for e in examples),
            "max_completion_chars": max(len(e["completion"]) for e in examples),
        }
        print(f"{split}: {len(examples)} rows -> {path}")

    (OUT_DIR / "stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
