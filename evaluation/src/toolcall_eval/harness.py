"""Run one variant on one eval set and summarise the scores."""

from collections import defaultdict
from collections.abc import Callable, Sequence

# A model as the harness sees it: prompts in, raw output texts out (same order).
Generate = Callable[[list[str]], list[str]]

NO_CALL = "(no call)"  # per_function key for rows that expect a plain text answer


def _bucket(counts: dict) -> dict:
    return {
        key: {"n": n, "correct": c, "accuracy": c / n}
        for key, (n, c) in sorted(counts.items(), key=lambda kv: str(kv[0]))
    }


def summarize(examples: Sequence, correct: Sequence[bool], variant: str, eval_set: str) -> dict:
    per_function = defaultdict(lambda: [0, 0])
    per_num_calls = defaultdict(lambda: [0, 0])
    per_kind = defaultdict(lambda: [0, 0])
    for ex, ok in zip(examples, correct):
        # A row counts once for each distinct function in its gold calls.
        for name in sorted(set(ex.functions)) or [NO_CALL]:
            per_function[name][0] += 1
            per_function[name][1] += ok
        per_num_calls[str(len(ex.functions))][0] += 1
        per_num_calls[str(len(ex.functions))][1] += ok
        if ex.kind is not None:
            per_kind[ex.kind][0] += 1
            per_kind[ex.kind][1] += ok

    n, c = len(examples), sum(correct)
    result = {
        "variant": variant,
        "eval_set": eval_set,
        "n": n,
        "correct": c,
        "accuracy": c / n if n else 0.0,
        "per_function": _bucket(per_function),
        "per_num_calls": _bucket(per_num_calls),
    }
    if per_kind:
        result["per_kind"] = _bucket(per_kind)
    return result


def run_eval(examples: Sequence, generate: Generate, variant: str, eval_set: str) -> tuple[dict, list[dict]]:
    """Generate for every example, score, and return (result summary, per-example predictions)."""
    outputs = generate([ex.prompt for ex in examples])
    predictions = []
    for ex, output in zip(examples, outputs, strict=True):
        score = ex.score(output)
        predictions.append({"id": ex.id, "correct": score.correct, "error": score.error, "output": output})
    result = summarize(examples, [p["correct"] for p in predictions], variant, eval_set)
    return result, predictions
