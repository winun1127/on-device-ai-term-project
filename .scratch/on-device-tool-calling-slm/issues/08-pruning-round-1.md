# 08: Pruning 라운드 1 (pruning CLI + KD CLI)

**What to build:** 파이프라인 단계 CLI 형태의 pruning CLI와 KD CLI를 만들고 첫 Pruning 라운드를 실행한다.
- **pruning CLI**: 현재 모델에서 중요도를 다시 계산한다. MLP 채널은 보정용 샘플에 대한 활성값 크기로, 레이어는 입력과 출력 hidden state의 1 − cos로 매긴다. 목표 MLP 폭과 레이어 수로 줄이되 레이어마다 같은 폭을 남기고, 표준 Qwen3 config로 저장한다.
- **KD CLI**: teacher는 튜닝된 원본이고 학습 중에 바로 추론한다. 손실은 응답 토큰에 대한 0.5·KL(T=1) + 0.5·CE이고, 전체 파라미터를 1 epoch 학습한다.
- **실행**: 튜닝된 원본을 MLP 폭 8128, 레이어 33으로 pruning한 뒤 KD한다. pruned 직후와 KD 후의 두 변형을 평가한다.

**Blocked by:** 07

**Status:** ready-for-agent

- [x] pytest: 아주 작은 랜덤 Qwen3를 pruning CLI에 넣으면 출력 config의 MLP 폭과 레이어 수가 지정값과 같고, 파라미터 수가 기대값과 일치하고, transformers로 로드되어 forward가 돈다.
- [x] pytest: 아주 작은 teacher와 student로 KD CLI를 몇 스텝 돌리면 손실이 준다.
- [x] 1라운드 pruned 변형과 KD 후 변형이 저장되어 있고, 파라미터 수와 모양이 기록되어 있다.
- [x] 두 변형의 세 평가셋 결과가 저장되어 있다.
- [x] 제거된 레이어 번호와 중요도 값이 기록되어 있다(보고서용).

## Comments

- 2026-11-27 (Phase A/B, branch `ticket/08-pruning-round-1`):
  - Pruning CLI `toolcall-prune` (`compression/src/toolcall_slm/prune.py`). 보정 샘플(기본 128개, `data/final/train.jsonl`, seed 0) 한 번의 forward로 MLP 채널 중요도(down_proj 입력의 평균 |activation|)와 레이어 중요도(평균 1 − cos(입력, 출력))를 계산한다. 레이어마다 상위 채널을 같은 폭만큼 남기고, 1 − cos가 가장 작은 레이어를 제거한다. 출력은 표준 Qwen3 config + tokenizer + `prune_report.json`(중요도 값, 제거 레이어, 파라미터 수).
  - 테스트 `tests/test_prune.py`: 목표 shape·파라미터 수·로드·forward, 그리고 일부러 no-op 레이어(1번)와 죽은 채널을 넣은 모델에서 그 레이어/채널이 제거되고 logits가 그대로인지 확인한다.
  - KD CLI `toolcall-kd` (`compression/src/toolcall_slm/kd.py`). 07의 `training.train` 루프 위에 `KDLoss`(0.5·KL(teacher‖student, T=1)·T² + 0.5·CE, 응답 토큰만, teacher는 rank마다 bf16 사본으로 학습 중 바로 추론)를 꽂았다. 기본 1 epoch. 테스트 `tests/test_kd.py`: 작은 teacher/student로 16 스텝 후 loss와 KL이 줄고 출력이 student shape 그대로 로드되는지.
  - 확인: 실제 Qwen3-4B 원본으로 pruning 시험 실행(33 레이어 / 8128) → 3,314,171,648 파라미터(01의 L33/I8128과 같음), 34 s, GPU 1장. tiny 모델로 KD를 GPU 1장과 FSDP 2장에서 돌려 같은 loss가 나오는 것을 확인했다.
  - Phase C는 처음에 보류했다(teacher의 BFCL 회귀). 사용자가 SFT를 다시 하지 않고 현재 teacher로 진행하기로 결정했다.
- 2026-11-27 (Phase C, 1라운드 실행, teacher `~/models/term-project/tuned-base`):
  - 변형 경로: `~/models/term-project/r1-pruned`, `~/models/term-project/r1-kd`. 둘 다 33 레이어, MLP 8128, 파라미터 3,314,171,648개(튜닝된 원본 4,022,468,096개의 82.4%). hidden 2560, head 32/8, 어휘는 그대로다. 기록 파일은 `compression/runs/r1-pruned.prune_report.json`, `compression/runs/r1-kd.train_record.json`.
  - 제거 레이어: 26, 30, 31(0부터 센 튜닝된 원본 인덱스). 1 − cos는 각각 0.0267, 0.0265, 0.0231이다. 가장 큰 값은 0번 0.888과 35번 0.107이고, 나머지는 0.023–0.088이다. MLP는 폭 8128에서 레이어마다 활성값 질량의 88.3–99.9%가 남는다. pruning은 48 s, GPU 1장.
  - KD: 1 epoch(300 스텝), A6000 4장 FSDP2, batch 32, lr 2e-5, warmup 3%, cosine, seed 0. 2,208 s(37분). GPU당 최대 24.0 GiB allocated / 28.9 GiB reserved, 사용률 약 97%.
  - 평가(`evaluation/results/{r1-pruned,r1-kd}/`), 튜닝된 원본 → pruned 직후 → KD 후 순:
    - mobile_actions: 94.8% → 78.8% → 93.9%
    - demo_test: 100% → 95.1% → 100%
    - bfcl_simple: 75.0% → 66.2% → 49.0%
    - bfcl_multiple: 75.0% → 66.0% → 45.0%
  - **BFCL 회귀는 teacher에서 물려받은 것이다**(사용자 승인, 보고서 한계에 넣는다). 학습 데이터의 인자가 모두 문자열이라 teacher가 이미 숫자 인자에서 JSON을 깨뜨린다. KD 후 student는 숫자를 문자열로 내는 쪽으로 더 기운다. bfcl_simple 오답 204개 중 162개가 parse 오류가 아닌 타입·값 불일치다. 그래서 목표 과제는 teacher 수준으로 회복되지만 BFCL은 pruned 직후보다도 낮다.
