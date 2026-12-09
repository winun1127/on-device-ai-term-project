# On-device Tool Calling SLM

Qwen3-4B를 **pruning, knowledge distillation, INT4 양자화**로 직접 경량화하고, Galaxy S24 Ultra 안에서 [LiteRT-LM](https://github.com/google-ai-edge/LiteRT-LM)으로 실행해 [Android AppFunctions](https://developer.android.com/ai/appfunctions)를 호출하는 Personal AI Agent입니다. 추론과 함수 실행이 모두 기기 안에서 일어나므로 개인 데이터가 기기 밖으로 나가지 않습니다.

> 서울과학기술대학교 「차세대인공지능」 Term Project (개인, 2026)

| | 원본 Qwen3-4B | 최종 모델 | 변화 |
|---|---|---|---|
| 파라미터 | 4.02B | **1.98B** | −51% |
| 모델 크기 | 8.06 GB (BF16) | **1.12 GB (INT4)** | −86% |
| 기기 정확도* | 97.1% | **93.1%** | −4.0%p |
| Latency* | 11.91 s | **6.22 s** | 약 1.9배 빠름 |

\* S24 Ultra GPU에서 잰 중앙값입니다. 원본은 SFT 후 INT4로 변환해 쟀습니다. 정확도는 함수 이름과 인자가 정답과 모두 일치한 비율(exact match)입니다.

## 데모

왼쪽은 에이전트 화면, 오른쪽은 같은 순간의 앱 화면입니다.

**ChatApp**: "Text Alice Smith 'I am running late'" → 연락처 검색 → 메시지 전송

![ChatApp](docs/assets/demo/chat.gif)

**CalendarApp**: "Push back the dentist tomorrow to 7 PM" → 일정 조회 → 시간 변경

![CalendarApp](docs/assets/demo/calendar.gif)

**TodoApp**: "I bought the milk, check it off" → 할 일 조회 → 완료 처리

![TodoApp](docs/assets/demo/todo.gif)

에이전트는 함수 12개를 다룹니다. 공식 샘플 ChatApp의 3개와, 직접 만든 CalendarApp 4개, TodoApp 5개입니다.

![AppFunctions architecture](docs/assets/slides/06-appfunctions.png)

<sub>CalendarApp·TodoApp 영상의 마지막 응답 문장은 녹화용 고정 문구입니다(<a href="android/agent/app/src/main/java/com/example/appfunctions/agent/domain/DemoMockReply.kt"><code>DemoMockReply.kt</code></a>). 도구 호출은 모델이 생성했습니다.</sub>

## 방법

![Accuracy vs size](notebooks/figures/accuracy_vs_size.png)

1. **데이터**: 함수 12개에 대한 합성 데이터를 만들었습니다(학습 10,150행, 테스트 1,015행). 테스트셋은 학습과 지시 템플릿과 이름·제목 값을 겹치지 않게 나눴습니다.
2. **SFT**: Qwen3-4B를 SFT해 teacher를 만들었습니다(60.9% → 96.7%).
3. **Iterative pruning + KD** ([Minitron](https://arxiv.org/abs/2407.14679) 방식, 3라운드): 라운드마다 현재 모델에서 중요도를 다시 계산해 구조적으로 자르고, KD로 정확도를 복구합니다.
   - Depth: Block Influence `1 − cos(x_in, x_out)`
   - Width: MLP activation 중요도 `mean |act(gate(x)) ⊙ up(x)|`
   - KD 손실: `0.5·KL(teacher‖student) + 0.5·CE`
4. **INT4 PTQ**: LiteRT-LM 변환기의 block-32 INT4를 적용했습니다(손실 −0.9%p). QAT도 시도했지만 정확도가 더 낮아서(85.9% vs 89.6%) 쓰지 않았습니다.
5. **기기 탑재**: 공식 [AppFunctions 샘플](https://github.com/android/appfunctions) 에이전트의 클라우드 Gemini 호출을 LiteRT-LM 온디바이스 provider로 바꿨습니다.

| 라운드 | 레이어 | MLP 폭 | 파라미터 | Pruning 직후 | KD 후 |
|---|---|---|---|---|---|
| SFT | 36 | 9,728 | 4.02B | – | 96.7% |
| R1 | 30 | 7,168 | 2.83B | 15.9% | 92.7% |
| **R2 (최종)** | **25** | **4,864** | **1.98B** | 11.5% | **90.5%** |
| R3 | 20 | 3,072 | 1.39B | 7.3% | 80.8% |

R3는 합격 기준(85%)에 못 미쳐서 R2를 최종 모델로 골랐습니다.

<details>
<summary>발표 슬라이드: Pruning, KD, 양자화</summary>

![Pruning](docs/assets/slides/17-pruning.png)
![Distillation](docs/assets/slides/18-distillation.png)
![Quantization](docs/assets/slides/24-quantization.png)

</details>

## 기기 측정 (S24 Ultra GPU)

| 변형 | 크기 | 정확도 | Latency | TTFT | Decode | RSS |
|---|---|---|---|---|---|---|
| Qwen3-4B (SFT 전) | 2.27 GB | 66.7% | 12.51 s | 8.50 s | 11.5 tok/s | 1638 MB |
| SFT | 2.27 GB | 97.1% | 11.91 s | 8.52 s | 11.4 tok/s | 1661 MB |
| R1 | 1.60 GB | 96.1% | 11.32 s | 8.48 s | 10.5 tok/s | 1385 MB |
| **R2 (최종)** | **1.12 GB** | **93.1%** | **6.22 s** | **4.43 s** | **16.5 tok/s** | **1157 MB** |
| R3 | 0.79 GB | 83.3% | 4.00 s | 2.84 s | 23.3 tok/s | 987 MB |

모든 변형은 INT4이며, 테스트셋에서 고른 102행으로 쟀습니다.

## 구조

```
compression/   경량화 파이프라인: SFT, pruning, KD, 합성 데이터, LiteRT-LM export
evaluation/    평가 하네스와 결과 (PC / 기기)
contract/      함수 스키마와 프롬프트 형식 (학습·평가·앱 공통)
android/       에이전트(upstream 포크 + LiteRT-LM provider), ChatApp, CalendarApp, TodoApp
notebooks/     분석과 그림
docs/          설계 결정(ADR), 데모 실행 절차, README 이미지
.scratch/      스펙과 작업 티켓 (실험 기록)
```

```bash
cd compression && uv sync && GPUS=0,1,2,3 scripts/run_valid_loss_retrain.sh   # SFT → (prune → KD) × 2
cd evaluation && uv sync && uv run pytest
```

기기 데모 실행 절차는 [`docs/demo.md`](docs/demo.md), 발표 자료는 [`project_presentation.pptx`](submissions/presentations/project_presentation.pptx)에 있습니다.

## 라이선스

`android/agent/`, `android/ChatApp/`은 [android/appfunctions](https://github.com/android/appfunctions)에서 가져온 코드이며 Apache License 2.0을 따릅니다.
