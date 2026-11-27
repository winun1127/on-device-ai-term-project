# 09: Pruning 라운드 2·3

**What to build:** 08의 CLI로 2라운드(MLP 폭 6496, 레이어 30)와 3라운드(MLP 폭 4864, 레이어 27)를 실행한다. 각 라운드는 이전 라운드의 KD 후 변형에서 중요도를 다시 계산해 시작한다. 각 라운드의 pruned 직후와 KD 후 변형을 평가하고, 라운드별 크기 대 정확도 곡선 데이터를 만든다.

**Blocked by:** 08

**Status:** ready-for-agent

- [x] 2라운드와 3라운드의 pruned 변형과 KD 후 변형이 저장되어 있고, 파라미터 수가 기록되어 있다. 3라운드 후 약 2.1B여야 한다.
- [x] 네 변형의 세 평가셋 결과가 저장되어 있다.
- [x] 원본부터 3라운드까지 크기 대 정확도 곡선을 그릴 수 있는 데이터가 하나의 표로 모여 있다.
- [x] 각 라운드의 걸린 시간과 GPU 사용량이 기록되어 있다.

## Comments

- 2026-11-27 (2·3라운드 실행, teacher `~/models/term-project/tuned-base`, 08과 같은 CLI·하이퍼파라미터, 스크립트 `notes/09-run-rounds.sh`):
  - 변형 경로: `~/models/term-project/{r2,r3}-{pruned,kd}`. 기록: `compression/runs/rN-pruned.prune_report.json`, `rN-kd.train_record.json`, `rN-kd.gpu.csv`(30초마다 nvidia-smi). 평가: `evaluation/results/{r2,r3}-{pruned,kd}/`(네 평가셋 모두).
  - 파라미터: r2 30 레이어 / MLP 6496 → 2,672,230,400개(튜닝된 원본의 66.4%). r3 27 레이어 / MLP 4864 → **2,105,491,712개(52.3%, 약 2.1B)**.
  - 제거 레이어(튜닝된 원본 인덱스): r1 26, 30, 31 / r2 16, 17, 18 / r3 10, 11, 29(r3 보고서의 src 인덱스로는 10, 11, 25).
  - 시간·GPU(A6000 4장 FSDP2, 300 스텝): KD r2 1,965 s(33분), r3 1,719 s(29분). GPU당 최대 allocated/reserved r2 21.4/26.2 GiB, r3 18.9/24.0 GiB, 사용률 97–98%. pruning은 GPU 1장에서 r2 48 s, r3 42 s. 평가는 변형마다 GPU 2장으로 약 3분.
  - 크기 대 정확도 표: `evaluation/results/size_vs_accuracy.csv`(`cd evaluation && uv run toolcall-size-table`, 테스트 `tests/test_size_table.py`). base, tuned-base, r1–r3 pruned/kd 8행.
    - mobile_actions: tuned-base 94.8% → r1-kd 93.9% → r2-kd 92.8% → r3-kd 91.7%
    - demo_test: 100% → 100% → 99.0% → 100%
    - bfcl_simple: 75.0% → 49.0% → 25.0% → 12.75%
    - bfcl_multiple: 75.0% → 45.0% → 24.5% → 9.0%
    - pruned 직후: r2 91.5 / 43.1 / 37.8 / 34.5%, r3 77.8 / 70.6 / 14.5 / 16.5%(같은 순서).
  - BFCL 회귀(사용자 승인, 기록만): 라운드마다 더 떨어지고 KD 후가 pruned 직후보다 낮다. 08과 같은 원인으로, teacher의 학습 인자가 모두 문자열이라 숫자 인자를 문자열로 낸다.
  - 보충: 최종(r3) 남은 레이어는 튜닝된 원본 인덱스로 0–9, 12–15, 19–25, 27, 28, 32–35. MLP는 레이어마다 활성값 질량의 r2 85.1–99.8%, r3 80.2–99.2%가 남는다. r2-kd bfcl_simple 오답 300개 중 186개가 숫자 인자를 `"}}`로 닫아 JSON이 깨지는 parse 오류다(`{"number": 5"}}`). r2-pruned의 demo_test 하락(43.1%)은 거의 모두 여러 단계 send_message 시나리오의 인자 불일치이고 KD가 회복한다.
