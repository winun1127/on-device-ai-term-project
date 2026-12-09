# On-device Tool Calling SLM: 경량화한 Qwen3로 동작하는 Android Personal AI Agent

Qwen3-4B를 **iterative structured pruning + knowledge distillation + INT4 양자화**로 직접 경량화하고, 그 모델을 Galaxy S24 Ultra 안에서 [LiteRT-LM](https://github.com/google-ai-edge/LiteRT-LM)으로 실행해 [Android AppFunctions](https://developer.android.com/ai/appfunctions)를 호출하는 에이전트를 만든 프로젝트입니다. 서울과학기술대학교 「차세대인공지능」 Term Project(개인, 2026년 2학기)입니다.

| 원본 Qwen3-4B | → | 최종 모델 `r2-kd-int4` |
|---|---|---|
| 4.02B 파라미터, 36 레이어, 8.06 GB (BF16) | | **1.98B (−51%)**, 25 레이어, **1.12 GB (INT4, −86%)** |
| 기기 정확도 97.1% (튜닝 후, INT4) | | 기기 정확도 **93.1%** |
| Latency 11.91 s, decode 11.4 tok/s | | Latency **6.22 s (약 1.9배 빠름)**, decode **16.5 tok/s** |

> 정확도는 모델이 낸 도구 호출이 정답과 함수 이름·인자까지 모두 같은 비율(exact match)입니다. 기기 수치는 S24 Ultra GPU에서 잰 중앙값입니다.

## 데모

사용자 요청 하나를 받아 에이전트가 여러 번 도구를 호출해 앱을 조작합니다. 모델 추론과 함수 실행이 모두 기기 안에서 일어나고, 네트워크를 쓰지 않습니다.

| ChatApp | CalendarApp | TodoApp |
|---|---|---|
| ![ChatApp demo](docs/assets/demo/chat-agent.gif) | ![CalendarApp demo](docs/assets/demo/calendar-agent.gif) | ![TodoApp demo](docs/assets/demo/todo-agent.gif) |
| "Text Alice Smith 'I am running late'" | "Push back the dentist tomorrow to 7 PM" | "I bought the milk, check it off" |

![Demo: Agent → CalendarApp](docs/assets/slides/28-demo-calendar.png)

<details>
<summary>ChatApp, TodoApp 데모 흐름</summary>

![Demo: Agent → ChatApp](docs/assets/slides/27-demo-chat.png)
![Demo: Agent → TodoApp](docs/assets/slides/29-demo-todo.png)

</details>

원본 영상은 [`submissions/presentations/demo/`](submissions/presentations/demo/)에 있습니다(`*-agent.mp4`는 에이전트 화면, `*-app.mp4`는 같은 순간의 앱 화면).

> CalendarApp·TodoApp 함수는 결과로 PendingIntent를 돌려줘서 원래는 "Should I proceed?" 버튼으로 턴이 끝납니다. 녹화에서는 ChatApp과 같은 모양이 되도록 마지막 문장을 고정 문구로 바꿨습니다([`DemoMockReply.kt`](android/agent/app/src/main/java/com/example/appfunctions/agent/domain/DemoMockReply.kt), 플래그 파일이 있을 때만 켜짐). 도구 호출과 인자는 모델이 생성한 그대로입니다.

## 동기

![Motivation](docs/assets/slides/04-motivation.png)

클라우드 LLM + MCP 기반 비서는 연락처·메시지·일정 같은 개인 데이터를 서버로 보내야 합니다. AppFunctions는 기기에 설치된 앱이 함수를 도구로 노출하는 "On-device MCP"이므로, LLM까지 기기 안으로 가져오면 개인 데이터가 기기를 떠나지 않는 에이전트를 만들 수 있습니다. 문제는 모바일에서 돌릴 만큼 작으면서 도구 호출을 정확히 하는 모델입니다.

![AppFunctions](docs/assets/slides/06-appfunctions.png)

에이전트가 다루는 **데모 함수는 12개**입니다. 공식 샘플 ChatApp의 3개(`searchContacts`, `sendMessage`, `makeCall`)에, 직접 만든 CalendarApp 4개(일정 CRUD)와 TodoApp 5개(할 일 CRUD + 완료)를 더했습니다.

## 방법

### 1. 데이터셋

![Dataset](docs/assets/slides/12-dataset.png)

데모 함수 12개에 대한 합성 데이터를 템플릿으로 만들었습니다([`synthetic.py`](compression/src/toolcall_slm/synthetic.py)). 학습 10,150행, 평가용 **데모 테스트셋 1,015행**이며, 한 번의 호출로 끝나는 지시, 조회 결과를 받아 다음 호출로 이어가는 multi-turn 지시, 여러 앱을 거치는 cross-app 시나리오로 구성됩니다. 평가가 템플릿 암기를 재지 않도록 **학습과 테스트의 지시 템플릿과 이름·제목 값을 겹치지 않게 나눴습니다**.

### 2. 튜닝된 원본 (Teacher)

Qwen3-4B를 학습 데이터로 full SFT해 **튜닝된 원본**을 만들었습니다(60.9% → 96.7%). 원본은 우리 함수 형식을 모르기 때문에, 이후 모든 KD의 teacher는 이 모델입니다([ADR-0002](docs/adr/0002-qwen3-4b-tuned-base-teacher.md)).

### 3. Iterative Pruning + Knowledge Distillation (3 라운드)

![Accuracy vs size](notebooks/figures/accuracy_vs_size.png)

NVIDIA [Minitron](https://arxiv.org/abs/2407.14679)의 iterative pruning + distillation을 따랐습니다. 라운드마다 **현재 모델에서 중요도를 다시 계산**해 잘라내고, 곧바로 KD로 복구합니다.

| 라운드 | 레이어 | MLP 폭 | 파라미터 | Pruning 직후 | KD 후 |
|---|---|---|---|---|---|
| 튜닝된 원본 | 36 | 9,728 | 4.02B | – | 96.7% |
| Round 1 | 30 | 7,168 | 2.83B | 15.9% | 92.7% |
| **Round 2** | **25** | **4,864** | **1.98B** | 11.5% | **90.5%** |
| Round 3 | 20 | 3,072 | 1.39B | 7.3% | 80.8% |

![Pruning](docs/assets/slides/17-pruning.png)

- **Depth pruning**: Block Influence([ShortGPT](https://arxiv.org/abs/2403.03853)), `1 − cos(x_in, x_out)`가 낮은 레이어 제거
- **Width pruning**: MLP 채널별 activation 중요도 `mean |act(gate(x)) ⊙ up(x)|`로 채널 제거. 변환기가 표준 Qwen3 구성으로 읽을 수 있도록 모든 레이어에 같은 폭을 남겼고, attention head와 hidden 크기는 건드리지 않았습니다([ADR-0001](docs/adr/0001-litert-lm-runtime.md)).
- 구현: [`prune.py`](compression/src/toolcall_slm/prune.py)

![Distillation](docs/assets/slides/18-distillation.png)

- **KD 손실**: 응답 토큰에 대해 `0.5 · KL(teacher ‖ student, T=1) + 0.5 · CE(정답)`, student 전체 파라미터 학습, teacher logit은 학습 중 바로 추론
- 1 epoch, RTX A6000 × 4. 구현: [`kd.py`](compression/src/toolcall_slm/kd.py)

합격 기준(전체 85%, 처음 보는 함수 예시 70%)을 넘은 마지막 라운드인 **Round 2를 최종 모델로** 골랐습니다([ADR-0005](docs/adr/0005-demo-test-set-only-retrain-from-tuned-base.md)).

### 4. INT4 양자화

![Quantization](docs/assets/slides/24-quantization.png)

LiteRT-LM 변환기(`litert-torch export_hf`)의 `dynamic_wi4b32_afp32` recipe로 INT4 block-32 PTQ를 적용했습니다. 3.96 GB → 1.12 GB(−72%)에 정확도 손실은 0.9%p입니다. 변환기 형식을 흉내 낸 fake-quant QAT([`fake_quant.py`](compression/src/toolcall_slm/fake_quant.py))도 시도했지만, 1 epoch 안에 pruning 복구와 양자화 적응을 같이 해야 해서 오히려 정확도가 떨어졌습니다(r2 기준 PTQ 89.6% vs QAT 85.9%, McNemar p ≈ 0.002). 그래서 PTQ를 택했습니다.

### 5. 기기 탑재

Android 공식 [AppFunctions 샘플](https://github.com/android/appfunctions)의 Testing Agent는 클라우드 Gemini를 씁니다. 여기에 LiteRT-LM provider를 추가해 기기 안에서 최종 모델을 실행하도록 바꿨습니다([`litertlm/`](android/agent/app/src/main/java/com/example/appfunctions/agent/data/litertlm/), 변경 목록은 [`android/UPSTREAM.md`](android/UPSTREAM.md)). 함수 스키마와 프롬프트 형식은 [프롬프트 계약](contract/prompt_contract.json) 하나로 고정해 학습·평가·앱이 같은 프롬프트를 쓰게 했고, 앱 쪽 프롬프트가 계약과 같은지 테스트로 확인합니다.

## 결과

![Result](docs/assets/slides/25-result.png)

S24 Ultra GPU, 같은 export 설정(INT4 b32, prefill 128/512/1024, KV cache 2048), 데모 테스트셋 102행(10행마다 1행, 20개 유형 모두 포함)에서 잰 값입니다. 시간은 중앙값입니다.

| 변형 | 레이어 | 파일 | 기기 정확도 | Latency | TTFT | Decode | Cold start | RSS |
|---|---|---|---|---|---|---|---|---|
| Qwen3-4B (원본) | 36 | 2.27 GB | 66.7% | 12.51 s | 8.50 s | 11.5 tok/s | 27.4 s | 1638 MB |
| 튜닝된 원본 | 36 | 2.27 GB | 97.1% | 11.91 s | 8.52 s | 11.4 tok/s | 26.6 s | 1661 MB |
| r1-kd | 30 | 1.60 GB | 96.1% | 11.32 s | 8.48 s | 10.5 tok/s | 22.3 s | 1385 MB |
| **r2-kd (최종)** | **25** | **1.12 GB** | **93.1%** | **6.22 s** | **4.43 s** | **16.5 tok/s** | **12.4 s** | **1157 MB** |
| r3-kd | 20 | 0.79 GB | 83.3% | 4.00 s | 2.84 s | 23.3 tok/s | 10.7 s | 987 MB |

- 모든 변형에서 기기 정확도와 PC 정확도의 차이가 2행 이내입니다. 최종 모델의 PC 정확도(1,015행 전체)는 89.6%입니다.
- 최종 모델의 실패 106건을 분류하면 함수 선택 57(같은 앱 안의 동작 혼동, 조회 뒤 텍스트로 답해야 할 때 동작 함수 호출), 인자 47(처음 보는 이름·제목을 옮겨 적다 손상) 순이고, 일정과 할 일 혼동은 0건입니다.

세부 수치와 그림은 [`notebooks/`](notebooks/)(데이터셋·학습·평가·기기), 결과 원본은 [`evaluation/results/`](evaluation/results/), 학습·export 기록은 [`compression/runs/`](compression/runs/)에 있습니다.

## 저장소 구조

```
compression/        경량화 파이프라인 (Python, uv): SFT, pruning, KD, fake-quant, 합성 데이터, LiteRT-LM export
evaluation/         평가 하네스: exact-match 채점, PC 평가, 기기 평가 러너, 결과(results/)
contract/           프롬프트 계약 (데모 함수 12개 스키마 + 프롬프트 형식)
android/
  agent/            AppFunctions Testing Agent + LiteRT-LM provider (upstream 포크)
  ChatApp/          공식 샘플 (변경 없음)
  CalendarApp/      직접 만든 일정 앱 (AppFunction 4개)
  TodoApp/          직접 만든 할 일 앱 (AppFunction 5개)
  scripts/          설치·모델 push·검증 스크립트
notebooks/          데이터셋·학습·평가·기기 결과 분석과 그림
docs/
  adr/              설계 결정 기록 (ADR 0001–0005)
  demo.md           S24 Ultra 데모 실행 절차
.scratch/           스펙과 작업 티켓 01–24 (각 티켓의 Comments에 실험 기록)
GLOSSARY.md         용어집
```

## 실행

모델 체크포인트와 `.litertlm` 파일은 크기 때문에 저장소에 포함하지 않았습니다.

```bash
# 경량화 파이프라인: SFT → (prune → KD) × 라운드. 전체 흐름과 하이퍼파라미터는 아래 스크립트에 있습니다.
cd compression && uv sync
GPUS=0,1,2,3 scripts/run_valid_loss_retrain.sh
uv run pytest

# 평가
cd evaluation && uv sync && uv run pytest
```

기기 데모 실행 절차(무선 adb, 앱 설치, 모델 push, 에이전트 실행)는 [`docs/demo.md`](docs/demo.md)에 있습니다. 필요 환경: Android 16(API 36) 이상 기기, JDK 21, Android SDK.

## 개발 과정

스펙과 티켓 단위로 작업했고, 큰 방향 전환은 ADR로 남겼습니다. 1차 시도(Mobile Actions 데이터셋 + BFCL 평가)에서는 최종 모델이 새 데모 함수에서 26.8%에 그쳤습니다. 실패 대부분이 이미 학습한 Mobile Actions 함수 쪽으로 쏠리는 함수 선택 오류였습니다. 그래서 데모 함수 전용 합성 데이터로 튜닝된 원본부터 다시 만들고, 더 과감하게 pruning했습니다([ADR-0004](docs/adr/0004-calendar-todo-crud-demo-functions.md), [ADR-0005](docs/adr/0005-demo-test-set-only-retrain-from-tuned-base.md)). 1차 시도의 결과는 지우지 않고 `archive/adr-0003/` 아래에 남겨 두었습니다. 발표 자료: [`project_presentation.pptx`](submissions/presentations/project_presentation.pptx).

## 참고 문헌

- Muralidharan et al., *Compact Language Models via Pruning and Knowledge Distillation*, NeurIPS 2024 (Minitron)
- Men et al., *ShortGPT: Layers in Large Language Models are More Redundant Than You Expect*, Findings of ACL 2025
- [Qwen3](https://huggingface.co/Qwen/Qwen3-4B), [LiteRT-LM](https://github.com/google-ai-edge/LiteRT-LM), [Android AppFunctions](https://developer.android.com/ai/appfunctions)

## 라이선스

`android/agent/`, `android/ChatApp/`은 [android/appfunctions](https://github.com/android/appfunctions)에서 가져왔으며 Apache License 2.0([`android/LICENSE`](android/LICENSE))을 따릅니다. 원본 모델 Qwen3-4B도 Apache 2.0입니다.
