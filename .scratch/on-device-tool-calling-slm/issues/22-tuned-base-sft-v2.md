# 22: 튜닝된 원본 SFT (합성 데이터)

**What to build:** 원본 모델(Qwen3-4B)을 21의 학습 데이터로 SFT해 새 튜닝된 원본을 만든다. 하이퍼파라미터는 07을 따른다(2 epoch, 전체 파라미터, lr 1e-5, cosine, seed 0). 원본 모델과 튜닝된 원본을 새 데모 테스트셋으로 평가한다.

**Blocked by:** 21

**Status:** ready-for-agent

- [x] 튜닝된 원본 체크포인트가 `~/models/term-project/tuned-base/`에 있고, 하이퍼파라미터, 데이터 sha256, 시드, 걸린 시간, GPU 사용량이 기록되어 있다.
- [x] 원본 모델과 튜닝된 원본의 데모 테스트셋 정확 일치(전체, 새 함수 예시, 종류별, 함수별)가 기록되어 있다.
- [x] 튜닝된 원본이 합격 기준(전체 85%, 새 함수 예시 70%)을 넘는다. 못 넘으면 pruning으로 넘어가지 않고 Comments에 원인을 적는다.

## Comments

**결과 (2026-11-27)**

- 데모 테스트셋: 학습 시작 뒤 사용자 결정으로 290행에서 **1015행**으로 늘렸다(21 Comments의 후속 변경, 커밋 1e9d81c). 학습 데이터는 바이트까지 그대로다. 아래 평가는 모두 1015행(`data_sha256` `f1bd49af…`) 기준이다.
- 학습: Qwen/Qwen3-4B @ 1cfa9a7, `data/synthetic/train.jsonl` 10,150행(sha256 `fd50f4a9…9687`). 하이퍼파라미터는 07과 같다: 2 epoch, 전체 파라미터, bf16 연산 / fp32 master, FSDP2 3×A6000(GPU 1,2,3), global batch 36(GPU당 12), AdamW lr 1e-5, warmup 3% 후 cosine, wd 0, clip 1.0, max_seq_len 2048, gradient checkpointing, seed 0. 562 스텝(epoch당 281).
- 시간·GPU: 9,079 s(151분, 저장 포함 9,098 s). 07의 91분보다 길다. GPU당 최대 26.9 GiB allocated / 35.8–38.0 GiB reserved, nvidia-smi 메모리 최대 37.1–39.4 GiB, 평균 사용률 99.6–100%. final loss 5.1e-6.
- 기록: `compression/runs/tuned-base.train_record.json`, `compression/runs/tuned-base.gpu.csv`(30초마다 nvidia-smi). 체크포인트: `~/models/term-project/tuned-base/`(git 밖, 7.6 GB). 실행 스크립트는 세션 scratchpad에 있었다. 명령은 위 하이퍼파라미터와 같다(`torchrun --nproc_per_node 3 -m toolcall_slm.sft --model Qwen/Qwen3-4B --revision 1cfa9a7… --data data/synthetic/train.jsonl --out ~/models/term-project/tuned-base --epochs 2 --batch-size 36 --micro-batch-size 12 --lr 1e-5 --warmup-ratio 0.03 --gradient-checkpointing`).

**데모 테스트셋 정확 일치 (원본 → 튜닝된 원본, `evaluation/results/{base,tuned-base}/`)**

| | 원본 | 튜닝된 원본 |
|---|---|---|
| 전체 | 618/1015 = 60.9% | **982/1015 = 96.7%** |
| 새 함수 예시 | 371/669 = 55.5% | **643/669 = 96.1%** |
| single | 240/287 = 83.6% | 282/287 = 98.3% |
| multi_turn | 288/448 = 64.3% | 432/448 = 96.4% |
| cross_app | 90/280 = 32.1% | 268/280 = 95.7% |

- 함수별(행 기준) 튜닝된 원본: list_tasks 168/168, 텍스트 답변 91/91, update_calendar_event 62/63, searchContacts 165/168, makeCall 41/42, create_task 133/137, update_task 34/35, complete_task 54/56, sendMessage 101/105, delete_calendar_event 47/49, list_calendar_events 124/133, create_calendar_event 126/136, **delete_task 21/28(75%)**. 가장 낮은 것은 delete_task다.
- 종류별(kind) 튜닝된 원본: 낮은 순으로 cross_event_and_task 24/28, delete_task 49/56, create_calendar_event 38/42, delete_calendar_event 52/56, cross_reschedule_and_message 53/56이다. 나머지는 95% 이상이다.
- 원본과 튜닝된 원본의 함수별·종류별 전체 값은 각 `demo_test.json`의 `per_function`, `per_kind`, `per_category`, `per_subset`에 있다.

**판정: 합격.** 전체 96.7% ≥ 85%, 새 함수 예시 96.1% ≥ 70%. 23(pruning)으로 넘어간다.
