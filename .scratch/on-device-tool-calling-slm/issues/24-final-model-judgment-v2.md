# 24: 최종 모델 판정

**What to build:** 23의 결과로 최종 모델을 고른다(ADR-0005). 기본은 r3-qat-int4다. r3가 합격 기준(전체 85%, 새 함수 예시 70%) 아래이면, 마지막으로 기준을 넘은 라운드의 KD 변형에 QAT를 붙여 int4로 export한 것을 최종 모델로 삼는다.

**Blocked by:** 23

**Status:** ready-for-agent

- [x] 최종 모델 이름과 근거(라운드별 정확도, 크기)를 Comments에 적었다.
- [x] 최종 모델의 실패 예시를 18과 같은 유형(함수 선택, 인자, ID 옮겨 적기, 일정과 할 일 혼동, 파싱)으로 분류했다.
- [x] 최종 모델 `.litertlm`이 기기에서 실행되어 도구 호출 하나를 내놓는 것을 확인했다.

## Comments

**최종 모델: `r2-kd-int4`** = r2-kd(25레이어, MLP 4864, 1,978,341,120 파라미터, 튜닝된 원본의 49.2%)를 `litert-torch export_hf --quantization_recipe=dynamic_wi4b32_afp32`로 int4 변환한 것. `~/models/term-project/export-r2-kd-int4/model.litertlm`, 1,118,633,856 B(sha256 `ae71c35d3536…`). 기록은 `compression/runs/r2-kd-int4.export_record.json`(CPU 340 s, 최대 RSS 26.9 GiB). `docs/demo.md`와 `android/scripts/device_run.sh`의 기본 모델을 이것으로 바꿨다.

**근거 (데모 테스트셋 1015행, 정확 일치, 합격 기준 전체 85% / 새 함수 예시 70%)**

| 변형 | 레이어 | 파라미터 | 전체 | 새 함수 예시 | 판정 |
|---|---|---|---|---|---|
| tuned-base | 36 | 4.02B | 96.7% | 96.1% | 합격 |
| r1-kd | 30 | 2.83B | 92.7% | 93.6% | 합격 |
| r2-kd | 25 | 1.98B | 90.5% | 92.7% | 합격 |
| r3-kd | 20 | 1.39B | 80.8% | 81.0% | **전체 미달** |
| r3-qat-int4 (기본안, PC fake-quant) | 20 | 1.39B, 784 MB | 79.1% | 78.8% | **전체 미달** |
| r2-qat (bf16) | 25 | 1.98B | 86.1% | 86.1% | 합격 |
| r2-qat-int4 (티켓 문구의 대체안) | 25 | 1.98B, 1.12 GB | 85.9% | 85.2% | 겨우 합격 |
| **r2-kd-int4 (최종)** | 25 | 1.98B, 1.12 GB | **89.6%** | **92.4%** | 합격 |

- 기본안 r3-qat-int4가 기준 아래라서 ADR-0005대로 마지막으로 기준을 넘은 라운드 r2로 물러났다.
- **티켓 문구와 다른 점(사용자 결정, 2026-11-28):** 티켓은 "KD 변형에 QAT를 붙여 int4로 export한 것"을 최종 모델로 삼으라고 한다. 그래서 r2-qat을 만들었다(r2-pruned에서 r2-kd와 같은 KD 설정 + `--qat dynamic_wi4b32_afp32`, 1 epoch 317 스텝, A6000 4장, 2,969 s, GPU당 최대 22.0 / 25.4 GiB; 기록 `compression/runs/r2-qat.*`, export `r2-qat-int4.export_record.json`). 그런데 QAT가 정확도를 떨어뜨렸다. bf16에서 90.5%가 86.1%로, int4에서는 PTQ의 89.6%가 QAT의 85.9%로 내려갔다. 행 단위로 보면 r2-kd-int4만 맞힌 행이 87개, r2-qat-int4만 맞힌 행이 50개다(McNemar p ≈ 0.002). 크기는 같다. 그래서 사용자가 QAT 없는 r2-kd-int4를 골랐다. ADR-0005 본문("마지막으로 기준을 넘은 라운드의 변형을 최종 모델로 삼는다")은 QAT를 요구하지 않으므로 이 선택과 맞는다.
  - QAT가 손해인 이유로 짐작하는 것: r2-qat은 r2-pruned(11.5%)에서 1 epoch 만에 회복과 양자화 적응을 함께 해야 했다. r3에서는 2 epoch를 써서 QAT와 KD가 비슷했다(80.8% vs 79.9%). 반면 변환기 PTQ의 int4 손실은 r2-kd에서 −0.9pt로 작다.
- 최종 모델 종류별(PC fake-quant): single 263/287(91.6%), multi_turn 409/448(91.3%), cross_app 237/280(84.6%). 함수별로는 complete_task 56/56, list_tasks 165/168, delete_calendar_event 48/49가 가장 높고, delete_task 20/28, searchContacts 133/168, list_calendar_events 111/133, 텍스트 답변 78/91이 가장 낮다.
- 참고: r2-kd-int4의 PC 평가(`evaluation/results/r2-kd-int4/`)는 다른 세션이 돌렸다. 같은 fake-quant 하네스와 같은 데이터(`f1bd49af…`)다.

**실패 분류 (r2-kd-int4, PC, 106행; 18과 같은 판정 순서: 파싱 → 일정/할 일 혼동 → 함수 선택 → ID → 인자)**

- **함수 선택 57**
  - 같은 앱 안에서 동작을 헷갈린 경우가 대부분이다.
    - 할 일 삭제 → 완료(`delete_task` → `complete_task`) 8. "Scratch/Toss … off my to-do list" 같은 테스트 전용 표현이다.
    - 일정 수정·시간 변경에 새 일정을 만든 경우(`create_calendar_event`) 17. 조회 단계에서 10, 수정 단계에서 7이고, 크로스앱 rescheduling에서 많다.
    - 일정 생성 대신 조회(`list_calendar_events`) 4. 테스트 전용 템플릿 "Get X on my calendar at …"이다.
  - 조회 결과를 받고 텍스트로 답해야 할 때 동작 함수를 부른 경우 12.
    - 일정 조회 뒤 `delete_calendar_event` 4. 테스트 전용 "Pull up my calendar events …"다.
    - 할 일 조회 뒤 `complete_task` 4.
    - 연락처 찾기 뒤 `sendMessage` 4.
  - "meeting with Mina"처럼 사람 이름이 들어간 일정을 보고 불필요한 `searchContacts`를 덧붙인 경우 5.
  - 나머지 11은 흩어져 있다. 전화 대신 텍스트 답변을 하거나, 메시지 시나리오에 일정·할 일 함수를 덧붙인 경우 등이다.
- **인자 47**
  - 연락처 검색어 손상 23. "Study Group" → "Study", "Climbing Buddies" → "Muddy", "Oscar" → "Oosor", "Jiho" → "Ziho" 등 테스트 전용 이름·그룹을 옮겨 적다가 틀린다.
  - 할 일 → 일정 크로스앱에서 목록 중 엉뚱한 할 일의 제목을 고른 경우 11. due date로 할 일을 찾는 단계다.
  - 제목 철자 손상 4("Swim Practice" → "Sym Practice" 등), 날짜 계산 오류 5("2026-03-32", "2026-09-31" 등), 메시지 본문 1, 기타 3.
- **ID 옮겨 적기 1**: 목록의 다른 일정 ID를 골랐다.
- **파싱 1**: 두 번째 호출의 JSON을 닫지 못했다(`"title": "Pay rent","}`).
- **일정과 할 일 혼동 0**: 앱 단위로 판정했다. 일정 지시에 할 일 함수를 부르거나 그 반대인 경우가 없다. 1차 시도의 22개와 다르다.
- 튜닝된 원본의 실패 33개(함수 선택 24, 인자 5, 일정/할 일 혼동 2, 파싱 1, ID 1)와 비교하면, pruning 뒤에 새로 늘어난 것은 테스트 전용 이름·제목을 옮겨 적는 능력(인자)과 조회 뒤 텍스트로 답하는 판단이다.

**기기 확인 (S24 Ultra SM-S928N, SM8650, GPU 백엔드, `litert_lm_advanced_main` raw prompt, greedy)**

- `uv run python -m toolcall_eval.device --model ~/models/term-project/export-r2-kd-int4/model.litertlm --variant r2-kd-int4 --backend gpu --stride 10 --pc-variant r2-kd-int4`: 데모 테스트셋에서 10행마다 하나씩 고른 102행(kind 20종 모두, single 29 / multi_turn 45 / cross_app 28)이다.
- 폰에서 실행되고 도구 호출을 낸다. 예: `demo-0000-0` → `<tool_call>{"name": "create_calendar_event", "arguments": {"title": "Team Dinner", "datetime": "2026-02-10T16:00:00"}}</tool_call>`(정답). CLI 실패 0, 폰 모델 sha256이 export와 같다.
- 정확 일치 **95/102 = 93.1%**. 같은 행의 PC fake-quant도 95/102다. 출력이 글자까지 같은 행은 99/102이고, 정오가 갈린 행은 기기만 맞힌 것 1개, PC만 맞힌 것 1개다. 2,419 s(행당 약 24 s; 행마다 CLI가 모델을 새로 올림). 발열 상태가 시작할 때 0, 끝날 때 3(배터리 41.6°C)이었다. 정확도에는 영향이 없지만, 지연 시간 측정에는 식힌 뒤 따로 재야 한다.
- 결과: `evaluation/results/r2-kd-int4-device-gpu/demo_test.json`(+ `.predictions.jsonl`, `pc_comparison`).
- 같은 방식으로 r3-qat-int4도 돌렸다: 81/102 = 79.4%, PC와 같음(`evaluation/results/r3-qat-int4-device-gpu/`).
- 기기 러너 변경:
  - `--stride`(10행마다 하나씩 고르기)를 추가했다. 1015행 전체는 모델 하나에 4~6시간이 걸리고, `--limit`은 kind 순서로 정렬된 앞 행만 골라서 대표성이 없다.
  - 폰의 실행 디렉터리 이름에 데이터 sha와 행 선택 조건을 넣었다. 이어하기가 행 번호 기준이라, 1차 시도의 출력이 재사용될 뻔했다.
  - 모델을 다시 보낼지를 크기 대신 sha256으로 판단한다. 폰에 남아 있던 1차 시도의 `tuned-base-int4.litertlm`이 새 것과 크기까지 같았다.

**14(사용자 담당)에 영향을 주는 변화**

- 최종 모델이 `export-r2-kd-int4`(25레이어, 1.12 GB)다. 1차 시도의 `r3-qat-int4`가 아니다. 폰의 파일 이름은 `r2-kd-int4.litertlm`이다.
- 기기 결과 JSON에 `stride` 키가 생겼다. 10이면 102행 부분집합이다. 폰의 실행 디렉터리 이름도 `eval/<variant>-device-<backend>-<data sha 8자>-s<stride>[-l<limit>]`로 바뀌었다.
- `size_vs_accuracy.csv`에 `r2-qat`, `r2-kd-int4`, `r2-qat-int4` 행이 추가됐다(13행).
- export만 해 두고 아직 평가하지 않은 것: `r1-kd-int4`, `tuned-base-int4`, `r2-qat-int4`(기기). 기록은 세션 scratchpad에 있었고, PC 결과가 생기면 `compression/runs/`에 넣는다.

**QAT 변형 아카이브 (2026-11-28, 사용자 결정)**: 변환기 int4 PTQ의 손실이 작아서(r2-kd → r2-kd-int4 −0.9pt) QAT 변형을 아카이브했다. 대상은 `r2-qat`, `r3-qat`, 그 int4 export, 평가·기기 결과, 학습·export 기록이고, 지우지 않고 `archive/adr-0005-qat/` 아래로 옮겼다(`evaluation/results/`, `compression/runs/`, `~/models/term-project/` 각각). 경로 표는 `evaluation/results/README.md`에 있다. `size_vs_accuracy.csv`는 이제 9행이고 QAT 행이 없다. 위 수치는 아카이브 전 기록 그대로다.

**기기 평가를 앱 경로로 바꾸고 export 설정을 바꿈 (2026-11-28)**

- 기기 평가가 CLI 대신 agent 앱의 instrumented test `DeviceEvalTest`로 돈다. 엔진 로드 1번, 행마다 새 세션, raw prompt, greedy, 스트리밍으로, 앱과 같은 방식이다. 정확도와 함께 행마다 TTFT, latency(TTFT + 디코드, 로드 제외), cold-start latency(로드 포함), throughput((prompt + 출력 토큰) / latency), prefill·decode 속도, RSS를 기록한다. CLI는 같은 프롬프트에서 TTFT가 앱의 약 2배여서 그 시간 수치는 쓰지 않는다.
- 기기에 올리는 export를 `export-r2-kd-int4-p1024-c2048`로 바꿨다. recipe는 같고 `--prefill_lengths=128,512,1024 --cache_length=2048`이다. 기록은 `compression/runs/r2-kd-int4-p1024-c2048.export_record.json`이다. 102행(stride 10), GPU, 중앙값 기준:

| export | 정확도 | latency | TTFT | throughput | decode | RSS |
|---|---|---|---|---|---|---|
| r2-kd-int4 (prefill 128, cache 4096) | 95/102 | 10.71 s | 8.32 s | 162 tok/s | 14.5 tok/s | 1485 MB |
| r2-kd-int4-p1024-c2048 | 95/102 | 6.22 s | 4.43 s | 273 tok/s | 16.5 tok/s | 1157 MB |

  두 export 모두 PC r2-kd-int4와 정확도가 같다(출력 동일 99/102, 100/102).
- 제약: 엔진의 `maxNumTokens`를 더 크게 줘도 export의 cache 2048에서 막힌다. system message만 약 1.5k 토큰이라, 한 스레드에 짧은 도구 왕복 3번 정도가 들어간다. 넘으면 "Maximum kv-cache size reached"나 "Input token ids are too long"으로 실패한다. 데모 테스트셋의 최장 프롬프트 1,879 토큰과 최장 출력 86 토큰은 들어간다.
- 결과: `evaluation/results/r2-kd-int4-p1024-c2048-device-gpu/`. `evaluation/results/r2-kd-int4-device-gpu/`는 앱 경로로 다시 잰 결과로 바뀌었다.

**14(사용자 담당)에 영향을 주는 변화 (2026-11-28)**

- 폰의 최종 모델 파일 이름이 `r2-kd-int4-p1024-c2048.litertlm`이다.
- 기기 결과 JSON이 바뀌었다. `perf`(median/p90/max)와 예측마다 `perf`가 생겼고, `device`에는 `engine_load_s`, `rss_after_load_mb`, `failures`가 있다. CLI 시절의 `command`, `cli_failures`, `peak_ram_mb`는 없다. `--backend` 옵션도 없어졌다(GPU만).

**최종 모델 vs 베이스라인, 기기 (2026-11-28)**

모두 같은 export 설정(int4 b32, prefill 128/512/1024, cache 2048)과 같은 102행(stride 10, GPU, 앱 경로)에서 쟀다. 값은 중앙값이다. 기록은 `compression/runs/<변형>.export_record.json`, 결과는 `evaluation/results/<변형>-device-gpu/`, 표와 그림은 `notebooks/04_device.ipynb`에 있다.

| 변형 | 레이어 | 파일 | 기기 정확도 | Latency | TTFT | decode | 콜드 스타트 | RSS | 측정 중 배터리 |
|---|---|---|---|---|---|---|---|---|---|
| base-int4 (원본 Qwen3-4B) | 36 | 2.27 GB | 68/102 = 66.7% | 12.51 s | 8.50 s | 11.5 tok/s | 27.4 s | 1638 MB | 39.7°C |
| tuned-base-int4 | 36 | 2.27 GB | 99/102 = 97.1% | 11.91 s | 8.52 s | 11.4 tok/s | 26.6 s | 1661 MB | 39.9°C |
| r1-kd-int4 | 30 | 1.60 GB | 98/102 = 96.1% | 11.32 s | 8.48 s | 10.5 tok/s | 22.3 s | 1385 MB | 42.1°C |
| **r2-kd-int4 (최종)** | 25 | 1.12 GB | 95/102 = 93.1% | 6.22 s | 4.43 s | 16.5 tok/s | 12.4 s | 1157 MB | 40.4°C |
| r3-kd-int4 | 20 | 0.79 GB | 85/102 = 83.3% | 4.00 s | 2.84 s | 23.3 tok/s | 10.7 s | 987 MB | 37.2°C |

- 모든 변형에서 기기 정확도와 PC 정확도의 차이가 2행 이내다. base, tuned-base, r1-kd는 bf16 PC 결과와, r3-kd는 int4 PC 결과와 비교했다.
- r1-kd는 측정 중 배터리 온도가 가장 높았다(중앙값 42.1°C). 그래서 decode가 tuned-base보다도 느리게 나와, 속도 수치는 실제보다 불리하게 나왔을 수 있다.
