import csv
import json

from toolcall_eval.size_table import build_size_table, main

SETS = ["demo_test"]


def write_result(results, variant, eval_set, correct, n):
    d = results / variant
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{eval_set}.json").write_text(json.dumps({"variant": variant, "eval_set": eval_set, "n": n, "correct": correct, "accuracy": correct / n}))


def write_prune_report(runs, variant, layers, width, params_before, params_after):
    runs.mkdir(parents=True, exist_ok=True)
    (runs / f"{variant}.prune_report.json").write_text(json.dumps({
        "shape_before": {"num_hidden_layers": 36, "intermediate_size": 9728},
        "shape_after": {"num_hidden_layers": layers, "intermediate_size": width},
        "params_before": params_before,
        "params_after": params_after,
    }))


def make_tree(tmp_path):
    results, runs = tmp_path / "results", tmp_path / "runs"
    for v in ["base", "tuned-base", "r1-pruned", "r1-kd"]:
        write_result(results, v, "demo_test", correct=4, n=10)
    write_prune_report(runs, "r1-pruned", 33, 8128, params_before=4000, params_after=3300)
    return results, runs


def test_rows_cover_unpruned_and_pruned_variants_in_pipeline_order(tmp_path):
    results, runs = make_tree(tmp_path)

    rows = build_size_table(results, runs)

    assert [r["variant"] for r in rows] == ["base", "tuned-base", "r1-pruned", "r1-kd"]
    base, tuned, pruned, kd = rows
    assert (base["round"], base["stage"], base["params"], base["num_layers"], base["mlp_width"]) == (0, "base", 4000, 36, 9728)
    assert (tuned["round"], tuned["stage"], tuned["params"]) == (0, "sft", 4000)
    assert (pruned["round"], pruned["stage"], pruned["params"], pruned["num_layers"], pruned["mlp_width"]) == (1, "pruned", 3300, 33, 8128)
    assert (kd["round"], kd["stage"], kd["params"], kd["num_layers"]) == (1, "kd", 3300, 33)
    assert kd["demo_test"] == 0.4
    assert kd["params_ratio"] == 0.825


def test_cli_writes_csv_with_every_round_found(tmp_path):
    results, runs = make_tree(tmp_path)
    for v in ["r2-pruned", "r2-kd"]:
        for s in SETS:
            write_result(results, v, s, correct=5, n=10)
    write_prune_report(runs, "r2-pruned", 30, 6496, params_before=3300, params_after=2800)
    out = tmp_path / "table.csv"

    main(["--results-dir", str(results), "--runs-dir", str(runs), "--out", str(out)])

    with out.open() as f:
        rows = list(csv.DictReader(f))
    assert [r["variant"] for r in rows] == ["base", "tuned-base", "r1-pruned", "r1-kd", "r2-pruned", "r2-kd"]
    assert rows[-1]["params"] == "2800" and rows[-1]["params_ratio"] == "0.7" and rows[-1]["mlp_width"] == "6496"
    assert rows[-1]["demo_test"] == "0.5"
    assert list(rows[0]) == ["variant", "round", "stage", "num_layers", "mlp_width", "params", "params_ratio",
                             "demo_test", "quant", "litertlm_bytes"]


def write_export_record(runs, variant, src, recipe, litertlm_bytes):
    (runs / f"{variant}.export_record.json").write_text(json.dumps({
        "variant": variant, "src": src, "recipe": recipe, "litertlm_bytes": litertlm_bytes,
    }))


def test_quantized_exports_get_rows_with_their_recipe_and_file_size(tmp_path):
    results, runs = make_tree(tmp_path)
    for s in SETS:
        write_result(results, "r1-kd-int4", s, correct=2, n=10)
    write_export_record(runs, "r1-kd-int4", src="r1-kd", recipe="dynamic_wi4b32_afp32", litertlm_bytes=1234)

    rows = build_size_table(results, runs)

    assert [r["variant"] for r in rows] == ["base", "tuned-base", "r1-pruned", "r1-kd", "r1-kd-int4"]
    q = rows[-1]
    assert (q["round"], q["stage"], q["num_layers"], q["mlp_width"], q["params"]) == (1, "kd", 33, 8128, 3300)
    assert (q["quant"], q["litertlm_bytes"], q["demo_test"]) == ("dynamic_wi4b32_afp32", 1234, 0.2)
    assert (rows[3]["quant"], rows[3]["litertlm_bytes"]) == ("", "")


def test_a_qat_rerun_of_a_round_gets_a_row_after_that_rounds_kd(tmp_path):
    results, runs = make_tree(tmp_path)
    for s in SETS:
        write_result(results, "r1-qat", s, correct=3, n=10)
    (runs / "r1-qat.train_record.json").write_text(json.dumps({"stage": "kd", "qat": {"recipe": "dynamic_wi4b32_afp32"}}))

    rows = build_size_table(results, runs)

    assert [r["variant"] for r in rows] == ["base", "tuned-base", "r1-pruned", "r1-kd", "r1-qat"]
    assert (rows[-1]["round"], rows[-1]["stage"], rows[-1]["params"], rows[-1]["quant"]) == (1, "qat", 3300, "")
