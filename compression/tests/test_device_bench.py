from pathlib import Path

from toolcall_slm import device_bench as db

FIXTURES = Path(__file__).parent / "fixtures"


def read(name: str) -> str:
    return (FIXTURES / name).read_text()


def test_parses_each_iteration_of_a_cpu_benchmark_log():
    runs = db.parse_log(read("bench_l33_cpu.log"))
    assert runs == [
        {
            "ttft_s": 31.11,
            "prefill_tokens": 1157,
            "prefill_tok_s": 37.34,
            "decode_tokens": 64,
            "decode_tok_s": 8.09,
            "peak_ram_mb": 3279.86,
            "peak_accelerator_mb": None,
        },
        {
            "ttft_s": 32.02,
            "prefill_tokens": 1157,
            "prefill_tok_s": 36.28,
            "decode_tokens": 64,
            "decode_tok_s": 8.18,
            "peak_ram_mb": 3279.86,
            "peak_accelerator_mb": None,
        },
    ]


def test_gpu_log_reports_accelerator_memory_per_iteration():
    runs = db.parse_log(read("bench_l33_gpu.log"))
    assert [r["prefill_tok_s"] for r in runs] == [101.63, 101.82]
    assert [r["peak_accelerator_mb"] for r in runs] == [0.0, 0.0]


def test_summary_is_the_median_of_the_iterations():
    rows = [(3.0, 30.0, 40, 9.0, 100.0), (1.0, 50.0, 40, 7.0, 300.0), (2.0, 40.0, 42, 8.0, 200.0)]
    runs = [
        {
            "ttft_s": t,
            "prefill_tokens": 1157,
            "prefill_tok_s": p,
            "decode_tokens": d,
            "decode_tok_s": s,
            "peak_ram_mb": m,
            "peak_accelerator_mb": None,
        }
        for t, p, d, s, m in rows
    ]
    assert db.summarize(runs) == {
        "num_runs": 3,
        "ttft_s": 2.0,
        "prefill_tokens": 1157,
        "prefill_tok_s": 40.0,
        "decode_tokens": 40,
        "decode_tok_s": 8.0,
        "peak_ram_mb": 200.0,
        "peak_accelerator_mb": None,
    }


def test_app_state_reports_stopped_when_pidof_prints_nothing():
    assert db.app_state("") == "stopped"
    assert db.app_state("  \n") == "stopped"


def test_app_state_reports_running_pids():
    assert db.app_state("12345 678\n") == "running (pids 12345 678)"
