# 23: Pruning 라운드 1~3 + KD + QAT, int4 export와 라운드별 평가

**What to build:** 22의 튜닝된 원본을 teacher로 Pruning 라운드 3번을 돌린다(ADR-0005). 각 라운드는 08·09와 같은 방식(현재 모델에서 MLP 채널·레이어 중요도를 다시 계산, 균일한 모양 유지)으로 자르고 KD한다. 마지막 KD에는 10과 같은 int4 block32 fake-quant QAT를 넣는다.

| 라운드 | 레이어 | MLP 폭 | 크기 | KD |
|---|---|---|---|---|
| r1 | 36 → 30 | 9728 → 7168 | 약 2.83B | 1 epoch |
| r2 | 30 → 25 | 7168 → 4864 | 약 1.98B | 1 epoch |
| r3 | 25 → 20 | 4864 → 3072 | 약 1.39B | 2 epoch, QAT |

**Blocked by:** 22

**Status:** ready-for-agent

- [x] r1~r3의 pruned·KD 변형과 r3-qat이 이름 붙은 변형으로 저장되어 있고, 파라미터 수와 모양, 걸린 시간, GPU 사용량이 기록되어 있다.
- [x] 모든 변형의 데모 테스트셋 정확 일치(전체, 새 함수 예시)가 기록되어 있고, 새 `size_vs_accuracy.csv`가 있다.
- [x] r3-qat가 `litert-torch export_hf` int4 block32로 `.litertlm`으로 변환되고, 그 PC fake-quant 결과가 기록되어 있다. 20레이어 모델이 변환되지 않으면 Comments에 원인을 적는다.

## Comments

**결과 (2026-11-27 19:05–23:50, teacher `~/models/term-project/tuned-base`(22), 데모 테스트셋 1015행)**

- 실행: 08·09와 같은 CLI와 KD 하이퍼파라미터를 썼다. 학습 데이터는 `data/synthetic/train.jsonl`(sha256 `fd50f4a9…`)이고, pruning 보정 샘플도 같은 파일에서 128개(seed 0)를 뽑았다. KD 설정: A6000 4장 FSDP2, batch 32(GPU당 8), lr 2e-5, warmup 3%, cosine, wd 0, clip 1.0, 0.5·KL(T=1) + 0.5·CE, seed 0, gradient checkpointing. 각 라운드는 이전 라운드의 KD 변형에서 중요도를 다시 계산했다(r3-qat은 r3-pruned에서 시작).
- 변형 경로: `~/models/term-project/{r1,r2,r3}-{pruned,kd}`, `r3-qat`(git 밖). 기록: `compression/runs/rN-pruned.prune_report.json`, `rN-kd.train_record.json`, `rN-kd.gpu.csv`, `r3-qat.*`, `r3-qat-int4.export_record.json`.

| 변형 | 레이어 / MLP | 파라미터(튜닝된 원본 대비) | KD | 시간 | GPU당 최대 alloc/reserved | 전체 | 새 함수 예시 |
|---|---|---|---|---|---|---|---|
| tuned-base | 36 / 9728 | 4,022,468,096 (100%) | | | | 96.7% | 96.1% |
| r1-pruned | 30 / 7168 | 2,827,059,200 (70.3%) | | 56 s | | 15.9% | 8.5% |
| r1-kd | 30 / 7168 | 〃 | 1 epoch, 317 스텝 | 4,329 s | 22.8 / 28.3 GiB | **92.7%** | **93.6%** |
| r2-pruned | 25 / 4864 | 1,978,341,120 (49.2%) | | 41 s | | 11.5% | 0.0% |
| r2-kd | 25 / 4864 | 〃 | 1 epoch, 317 스텝 | 3,040 s | 19.5 / 23.9 GiB | **90.5%** | **92.7%** |
| r3-pruned | 20 / 3072 | 1,385,213,440 (34.4%) | | 34 s | | 7.3% | 10.5% |
| r3-kd | 20 / 3072 | 〃 | 2 epoch, 634 스텝 | 4,505 s | 17.1 / 22.7 GiB | 80.8% | 81.0% |
| r3-qat | 20 / 3072 | 〃 | 2 epoch, QAT int4 b32 | 4,737 s | 20.0 / 24.5 GiB | 79.9% | 82.1% |
| r3-qat-int4 (PC fake-quant) | 20 / 3072 | 〃 | | | | 79.1% | 78.8% |

- 모든 변형에서 hidden 2560, head 32/8, 어휘는 그대로다. pruning은 GPU 1장에서 했다. KD의 GPU 사용률은 4장 모두 평균 99–100%다(`*.gpu.csv`). 평가는 KD와 병렬로 GPU 0·1에서 변형마다 약 3–6분 걸렸다.
- 종류별(single / multi_turn / cross_app): r1-kd 92.3 / 94.6 / 90.0%, r2-kd 91.6 / 92.6 / 86.1%, r3-kd 92.0 / 77.0 / 75.4%, r3-qat-int4 92.0 / 75.4 / 71.8%. r3에서 떨어진 것은 주로 여러 턴과 크로스앱이다.
- 제거 레이어(튜닝된 원본 인덱스): r1 26–31, r2 14–18, r3 7–11. 각 보고서의 src 인덱스로는 r1 26–31, r2 14–18, r3 7–11이고, 앞쪽이 연속이라 두 인덱스가 같다. 최종 20레이어는 튜닝된 원본 인덱스로 0–6, 12–13, 19–25, 32–35다. 1 − cos는 0번이 0.88로 압도적으로 크고, 나머지는 0.03–0.14다. MLP는 레이어마다 활성값 질량의 r1 80.6–99.8%, r2 74.6–99.0%, r3 71.9–90.4%가 남는다.
- pruned 직후의 붕괴(7–16%)는 1차 시도(r1-pruned 95%)보다 훨씬 크다. 이번에는 라운드마다 레이어를 5–6개(1차 3개)와 MLP를 25–37%(1차 16–20%) 잘라서다. KD가 r1·r2에서는 기준 위로 회복시키지만 r3에서는 81%에서 멈춘다.
- **QAT**: r3-qat bf16은 r3-kd와 비슷하다(전체 −0.9pt, 새 함수 예시 +1.1pt). int4 fake-quant 손실은 −0.8pt다.
- `size_vs_accuracy.csv`: `evaluation/results/size_vs_accuracy.csv`(`cd evaluation && uv run toolcall-size-table`). base, tuned-base, r1–r3 pruned/kd, r3-qat, r3-qat-int4 10행.
- **20레이어 변환: 성공.** `litert-torch export_hf ~/models/term-project/r3-qat ~/models/term-project/export-r3-qat-int4 --quantization_recipe=dynamic_wi4b32_afp32`(CPU). 230 s, 최대 RSS 20.2 GiB, `model.litertlm` 784,271,904 B(sha256 `e3a82174…`). 버전은 10과 같다(litert-torch 0.10.0, ai-edge-quantizer 0.10.1 등, export record에 기록).
- **r3는 합격 기준(전체 85%) 아래다.** r3-kd 80.8%, r3-qat-int4 79.1%이고, 새 함수 예시(81.0%, 78.8%)는 70%를 넘는다. ADR-0005에 따라 24에서 마지막으로 기준을 넘은 라운드(r2)에 QAT를 붙인다.

**QAT 변형 아카이브 (2026-11-28, 사용자 결정)**: 변환기 int4 PTQ의 손실이 작아서(r2-kd → r2-kd-int4 −0.9pt) QAT 변형을 아카이브했다. 대상은 `r2-qat`, `r3-qat`, 그 int4 export, 평가·기기 결과, 학습·export 기록이고, 지우지 않고 `archive/adr-0005-qat/` 아래로 옮겼다(`evaluation/results/`, `compression/runs/`, `~/models/term-project/` 각각). 경로 표는 `evaluation/results/README.md`에 있다. `size_vs_accuracy.csv`는 이제 9행이고 QAT 행이 없다. 위 수치는 아카이브 전 기록 그대로다.
