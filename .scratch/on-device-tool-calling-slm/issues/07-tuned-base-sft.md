# 07: 튜닝된 원본 SFT

**What to build:** 파이프라인 단계 CLI 형태(HF 체크포인트 디렉터리를 받아 HF 체크포인트 디렉터리를 내놓음)의 SFT CLI를 만든다. 원본 모델을 05의 최종 학습 데이터로 2 epoch 전체 파라미터 SFT(응답 토큰만 손실, bf16)해서 튜닝된 원본을 만들고, 06의 하네스로 평가한다. 이 모델이 이후 모든 KD의 teacher가 된다.

**Blocked by:** 05, 06

**Status:** ready-for-agent

- [x] **시작 전에** 다른 학습 작업이 GPU를 점유하고 있는지 확인하고, 종료할지 사용자에게 확인받았다. 되돌릴 수 없는 조치라서다.
- [x] pytest: 아주 작은 랜덤 Qwen3로 SFT CLI를 몇 스텝 돌리면 손실이 줄고, 출력 체크포인트가 transformers로 다시 로드된다.
- [x] 튜닝된 원본 체크포인트가 저장되어 있고, 하이퍼파라미터, 시드, 걸린 시간, GPU 사용량이 기록되어 있다.
- [x] 튜닝된 원본의 세 평가셋 결과가 저장되어 있다. Mobile Actions eval 정확도가 원본보다 의미 있게 높다.

## Comments

**결과 (ticket/07-tuned-base-sft):**

- GPU 확인: 사용자가 다른 GPU 작업 종료를 이미 승인했고, 시작 시점에 GPU 1–3이 비어 있었다. GPU 0은 ticket 01 몫이라 쓰지 않았다.
- SFT CLI: `compression/src/toolcall_slm/sft.py` (`toolcall-sft` / `torchrun -m toolcall_slm.sft`). 받는 것은 HF 디렉터리(또는 hub id + `--revision`), 내놓는 것은 HF 디렉터리(bf16 safetensors + tokenizer + `train_record.json`)다. 공용 학습 루프 `training.py`가 left padding, `logits_to_keep`로 응답 위치 logit만 계산, FSDP2, 손실 hook을 맡는다. 08 KD가 같은 루프에 손실 함수만 바꿔 끼우면 된다.
- 테스트: `cd compression && HF_HUB_OFFLINE=1 uv run pytest -q -m "not slow"` 실행 결과 35 passed. `tests/test_sft.py`는 tiny 랜덤 Qwen3(레이어 4, hidden 64)를 CPU에서 16 스텝 돌려 손실 감소, transformers 재로드(bf16·shape·파라미터 수 유지), forward, 기록된 하이퍼파라미터를 확인한다.
- 학습: Qwen/Qwen3-4B @ 1cfa9a7, `data/final/train.jsonl` 9,621행(sha256 11517d51…). 2 epoch, 전체 파라미터, bf16 연산 / fp32 master, FSDP2 3×A6000 (GPU 1,2,3). global batch 36 (12/GPU), AdamW lr 1e-5, warmup 3% 후 cosine, wd 0, clip 1.0, max_seq_len 2048, gradient checkpointing, seed 0, 534 스텝. 걸린 시간 5,455 s(91분), GPU당 최대 25.6 GiB allocated / 38–45 GiB reserved. 기록: `compression/runs/tuned-base.train_record.json`.
- 체크포인트: `~/models/term-project/tuned-base/` (git 밖).
- 평가(`evaluation/results/tuned-base/`, 원본 대비):
  - Mobile Actions eval: 85.6% → **94.8%** (911/961)
  - 데모 테스트셋: 66.7% → **100%** (102/102)
  - BFCL simple_python: 94.5% → **75.0%** (300/400)
  - BFCL multiple: 93.5% → **75.0%** (150/200)
- BFCL이 떨어진 이유: 실패의 대부분(simple 68/100, multiple 35/50)은 잘못된 JSON이다. 학습 데이터의 인자 값이 모두 문자열이라서 숫자 인자 뒤에도 `"}}`로 닫는 습관이 생겼다(예: `{"num1": 40, "num2": 50"}}`). 트레이너 문제가 아니라 데이터 분포 문제다. 일반성을 지키려면 문자열이 아닌 인자를 가진 tool call 데이터를 섞어 다시 SFT해야 한다. 이 상태로 두면 KD student도 이 습관을 물려받는다. 결정이 필요하다.
- 공유 노트: `notes/07-sft.md` (CLI, 트레이너 재사용 방법, 하이퍼파라미터, 결과).
