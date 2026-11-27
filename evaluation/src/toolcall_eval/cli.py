"""Evaluate one variant (HF checkpoint) on one or more eval sets and write result files.

    uv run toolcall-eval --variant base --model Qwen/Qwen3-4B --revision <sha> --set mobile_actions

Writes <out-dir>/<variant>/<eval_set>.json (summary) and <eval_set>.predictions.jsonl (raw outputs).
"""

import argparse
import hashlib
import importlib.metadata
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from toolcall_eval.eval_sets import BFCL_CATEGORIES, EVAL_SETS, EVAL_SUBSETS, EXACT_SET_FILES, load_eval_set
from toolcall_eval.harness import run_eval

DEFAULT_OUT_DIR = Path(__file__).resolve().parents[2] / "results"


def _parse_args(argv):
    from toolcall_eval.model import FAKE_QUANT

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--variant", required=True, help="variant name used in result files, e.g. base, sft, r1-kd")
    p.add_argument("--model", required=True, help="HF checkpoint directory or hub id")
    p.add_argument("--revision", default=None, help="hub revision (commit sha) when --model is a hub id")
    p.add_argument("--set", dest="sets", action="append", choices=EVAL_SETS, help="repeatable; default: all")
    p.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    p.add_argument("--batch-size", type=int, default=32)
    p.add_argument("--max-new-tokens", type=int, default=512)
    p.add_argument("--device", default="cuda", help="torch device; pick the GPU with CUDA_VISIBLE_DEVICES")
    p.add_argument("--fake-quant", default=None, help=f"fake-quant scheme name; registered: {sorted(FAKE_QUANT)}")
    p.add_argument("--limit", type=int, default=None, help="only the first N examples (smoke tests)")
    args = p.parse_args(argv)
    if args.fake_quant is not None and args.fake_quant not in FAKE_QUANT:
        p.error(f"unknown --fake-quant {args.fake_quant!r}; registered: {sorted(FAKE_QUANT)} (ticket 10 adds them)")
    args.sets = args.sets or EVAL_SETS
    return args


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv=None):
    args = _parse_args(argv)
    import torch
    import transformers

    from toolcall_eval.model import load_generator

    generate = load_generator(
        args.model, args.revision, args.fake_quant, args.batch_size, args.max_new_tokens, args.device
    )
    out_dir = args.out_dir / args.variant
    out_dir.mkdir(parents=True, exist_ok=True)

    for eval_set in args.sets:
        examples = load_eval_set(eval_set)[: args.limit]
        start = time.monotonic()
        result, predictions = run_eval(examples, generate, args.variant, eval_set, EVAL_SUBSETS.get(eval_set))
        runtime = time.monotonic() - start

        versions = {"torch": torch.__version__, "transformers": transformers.__version__}
        if eval_set in BFCL_CATEGORIES:
            versions["bfcl_eval"] = importlib.metadata.version("bfcl-eval")
            result["bfcl_category"] = BFCL_CATEGORIES[eval_set]
        else:
            result["data_sha256"] = _sha256(EXACT_SET_FILES[eval_set])
        result.update(
            {
                "model": args.model,
                "revision": args.revision,
                "fake_quant": args.fake_quant,
                "limit": args.limit,
                "generation": {
                    "greedy": True,
                    "max_new_tokens": args.max_new_tokens,
                    "batch_size": args.batch_size,
                    "backend": "hf-transformers",
                    "device": args.device,
                },
                "versions": versions,
                "runtime_sec": round(runtime, 1),
                "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
        )
        (out_dir / f"{eval_set}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
        with (out_dir / f"{eval_set}.predictions.jsonl").open("w", encoding="utf-8") as f:
            for p in predictions:
                f.write(json.dumps(p, ensure_ascii=False) + "\n")
        print(f"{args.variant} {eval_set}: {result['correct']}/{result['n']} = {result['accuracy']:.4f} ({runtime:.0f}s)")


if __name__ == "__main__":
    main()
