"""Hold out a valid split from the synthetic training data, by scenario.

Reads data/synthetic/train.jsonl and writes data/synthetic-valid/train.jsonl and valid.jsonl
(git-ignored) and data/synthetic-valid/stats.json (committed). A scenario's rows (one per
model turn) all go to the same side; within each kind, `--fraction` of the scenarios go to valid.
These files are for the valid-loss retrain only; the reported models were trained on the full
data/synthetic/train.jsonl.

Usage: uv run python scripts/make_valid_split.py [--fraction 0.05] [--seed 0]
"""

import argparse
import collections
import hashlib
import json
import random
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
SRC = DATA / "synthetic" / "train.jsonl"
OUT = DATA / "synthetic-valid"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fraction", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    src = SRC.read_bytes()
    rows = [json.loads(line) for line in src.decode("utf-8").splitlines() if line.strip()]
    scenarios_by_kind = collections.defaultdict(list)
    for r in rows:
        if r["scenario"] not in scenarios_by_kind[r["kind"]]:
            scenarios_by_kind[r["kind"]].append(r["scenario"])
    rng = random.Random(args.seed)
    valid_scenarios = set()
    for kind in sorted(scenarios_by_kind):
        scenarios = scenarios_by_kind[kind]
        valid_scenarios.update(rng.sample(scenarios, max(1, round(len(scenarios) * args.fraction))))

    OUT.mkdir(parents=True, exist_ok=True)
    stats = {"source": str(SRC.relative_to(DATA.parent)), "source_sha256": hashlib.sha256(src).hexdigest(),
             "fraction": args.fraction, "seed": args.seed}
    for split in ("train", "valid"):
        part = [r for r in rows if (r["scenario"] in valid_scenarios) == (split == "valid")]
        data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in part).encode("utf-8")
        (OUT / f"{split}.jsonl").write_bytes(data)
        stats[split] = {
            "file": f"{split}.jsonl",
            "sha256": hashlib.sha256(data).hexdigest(),
            "rows": len(part),
            "scenarios": len({r["scenario"] for r in part}),
            "rows_per_kind": dict(sorted(collections.Counter(r["kind"] for r in part).items())),
        }
        print(f"{split}: {len(part)} rows -> {OUT / f'{split}.jsonl'}")
    (OUT / "stats.json").write_text(json.dumps(stats, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
