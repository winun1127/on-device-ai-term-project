Status: ready-for-agent

# 스펙: 온디바이스 Tool Calling 에이전트용 경량 언어 모델

> 2026-11-27: 데모 함수 구성은 ADR-0004로 바뀌었다(DemoApp → CalendarApp/TodoApp CRUD, 프롬프트 계약 교체, Mobile Actions는 자체 도구로 평가). 아래의 "데모 함수 10개", "데모 앱" 관련 스토리는 그 이전 기준이다.
> 2026-11-27: ADR-0005로 다시 바뀌었다. Mobile Actions와 BFCL은 학습과 평가에서 모두 빠지고, 지표는 템플릿을 나눈 데모 테스트셋(약 300행) 하나다. 학습 데이터는 합성 데이터 약 1만 행이다. 1차 시도는 아카이브하고 튜닝된 원본부터 다시 만들며, Pruning 라운드 3번으로 레이어 36 → 30 → 25 → 20, MLP 폭 9728 → 7168 → 4864 → 3072(약 1.39B)까지 줄인다. 아래의 Mobile Actions·BFCL 관련 스토리와 2.1B 스케줄은 그 이전 기준이다.

## Problem Statement

On-device AI 강의 term project(개인, 2026-12-02 제출)로, Galaxy S24 Ultra 안에서 동작하는 tool calling 에이전트를 만들어야 한다. 이 과제의 핵심은 작은 모델을 그대로 가져다 쓰는 것이 아니다. 큰 모델에 수업에서 배운 경량화 기법(iterative pruning + fine-tuning, knowledge distillation, quantization)을 직접 적용해 작은 모델로 만들고, 그 과정에서 성능이 얼마나 유지되는지를 수치로 보여주는 것이다.

현재 레포는 비어 있다. Android의 AppFunctions 샘플(`android/appfunctions`) agent는 클라우드 Gemini를 쓰고, 경량화한 모델을 기기에서 실행하는 경로가 없다. 또 학습 데이터(Mobile Actions)의 함수와 샘플 ChatApp의 함수가 서로 다르다.

## Solution

Qwen3-4B(**원본 모델**)를 학습 데이터로 SFT해 **튜닝된 원본**을 만든다. 이것을 teacher로 삼아 **Pruning 라운드** 3번(라운드마다 pruning 후 KD)과 QAT를 거쳐 약 2.1B의 **최종 모델**을 만든다. 최종 모델은 LiteRT-LM(`.litertlm`)으로 변환해 S24 Ultra에서 실행한다. `android/appfunctions` agent의 LLM 호출 자리를 기기 내 LiteRT-LM으로 바꾸고, **데모 함수** 10개(Mobile Actions 7개를 노출하는 직접 만든 데모 앱과 ChatApp 3개)를 AppFunctions로 호출하는 데모를 보여준다.

**변형**마다 같은 평가(Mobile Actions eval, **데모 테스트셋**, BFCL)로 **정확 일치** 정확도를 재고, 최종 모델과 튜닝된 원본은 기기에서 속도와 메모리를 측정한다. 결과는 보고서와 발표 자료로 정리한다.

## User Stories

### 경량화 파이프라인

1. As a 학생 연구자, I want 원본 모델(Qwen3-4B)을 학습 데이터로 SFT한 튜닝된 원본을 만들기를, so that KD의 teacher가 데모 함수 형식을 알고 있게 된다.
2. As a 학생 연구자, I want 각 파이프라인 단계가 HF 체크포인트 디렉터리를 받아 HF 체크포인트 디렉터리를 내놓기를, so that 단계를 독립적으로 다시 실행하고 비교할 수 있다.
3. As a 학생 연구자, I want Pruning 라운드마다 현재 모델에서 MLP 채널 중요도를 다시 계산하기를, so that 진짜 iterative pruning이 된다.
4. As a 학생 연구자, I want Pruning 라운드마다 레이어 중요도를 다시 계산해 덜 중요한 레이어를 제거하기를, so that depth도 단계적으로 줄일 수 있다.
5. As a 학생 연구자, I want MLP 폭이 9728 → 8128 → 6496 → 4864, 레이어 수가 36 → 33 → 30 → 27로 줄어들기를, so that 3라운드 뒤 약 2.1B(원본의 약 52%)가 된다.
6. As a 학생 연구자, I want pruning이 모든 레이어에 같은 MLP 폭을 남기기를, so that LiteRT-LM 변환기가 표준 Qwen3 구성으로 모델을 읽을 수 있다.
7. As a 학생 연구자, I want attention head와 hidden 크기는 건드리지 않기를, so that 변환과 GPU 커널의 위험을 피할 수 있다.
8. As a 학생 연구자, I want 각 Pruning 라운드 직후 튜닝된 원본을 teacher로 1 epoch KD를 하기를, so that pruning으로 잃은 성능을 복구할 수 있다.
9. As a 학생 연구자, I want KD 손실이 응답 토큰에 대해 0.5·forward KL(teacher‖student, 온도 1)과 0.5·정답 CE의 합이기를, so that teacher 분포와 정답을 함께 배운다.
10. As a 학생 연구자, I want KD가 student의 전체 파라미터를 학습하기를, so that pruning 손상을 충분히 복구할 수 있다.
11. As a 학생 연구자, I want teacher를 KD 중에 바로 추론해서 logit을 얻기를, so that soft target을 미리 저장하는 과정이 필요 없다.
12. As a 학생 연구자, I want 마지막 KD 라운드에 변환기의 int4 block32 형식을 흉내 낸 fake-quant를 넣은 QAT를 하기를, so that 변환기가 반올림해도 정확도가 덜 떨어진다.
13. As a 학생 연구자, I want 라운드마다 나온 모델을 각각 이름 붙은 변형으로 저장하기를, so that 보고서에 라운드별 크기와 정확도 곡선을 그릴 수 있다.
14. As a 학생 연구자, I want 모든 변형의 파라미터 수와 모양을 기록하기를, so that 보고서 표에 정확한 크기를 넣을 수 있다.
15. As a 학생 연구자, I want 학습한 체크포인트를 `litert-torch export_hf`로 `.litertlm`으로 변환하기를, so that LiteRT-LM에서 실행할 수 있다.
16. As a 학생 연구자, I want 같은 최종 모델을 int8 recipe, int4 recipe, int4 + QAT 세 가지로 변환하기를, so that 양자화 방식을 비교할 수 있다.
17. As a 학생 연구자, I want 튜닝된 원본도 `.litertlm`으로 변환하기를, so that 기기에서 경량화 전후 속도를 비교할 수 있다.
18. As a 학생 연구자, I want 변환할 때 Qwen3 tool call 처리기를 그대로 쓰기를, so that 기기에서 `<tool_call>` 출력이 파싱된다.
19. As a 학생 연구자, I want 각 학습 단계의 하이퍼파라미터, 시드, 걸린 시간, GPU 사용량을 기록하기를, so that 보고서에 재현 정보를 넣을 수 있다.

### 학습 데이터

20. As a 학생 연구자, I want Mobile Actions의 train split(8,693행)을 Qwen3 chat 템플릿 형식으로 바꾸기를, so that Qwen3를 그대로 학습시킬 수 있다.
21. As a 학생 연구자, I want 변환된 예시의 모델 출력이 `<tool_call>` JSON 형식이고 thinking이 꺼져(빈 think 블록) 있기를, so that 기기의 Qwen3 처리기가 바로 파싱할 수 있다.
22. As a 학생 연구자, I want Mobile Actions developer 턴의 날짜와 요일이 system 메시지에 들어가기를, so that 상대 날짜("내일 3시")를 풀 수 있다.
23. As a 학생 연구자, I want 모든 학습 예시의 tool 목록에 데모 함수 10개가 모두 들어가기를, so that 학습 프롬프트가 실제 데모 프롬프트와 같다.
24. As a 학생 연구자, I want Mobile Actions의 대문자 Gemini 스타일 타입(`OBJECT`, `STRING`)을 데모에서 쓰는 tool 정의와 같은 형식으로 바꾸기를, so that 학습과 배포의 스키마가 일치한다.
25. As a 학생 연구자, I want ChatApp 함수(메시지 보내기, 연락처 검색, 전화 걸기)에 대한 합성 예시 약 1,000개를 템플릿으로 만들기를, so that 공개 데이터가 없는 함수도 학습할 수 있다.
26. As a 학생 연구자, I want 합성 예시에 이름, 메시지, 시간 목록을 조합한 다양한 영어 지시가 들어가기를, so that 특정 문장에 과적합되지 않는다.
27. As a 학생 연구자, I want 합성 예시에 여러 앱을 거치는 예시(예: 연락처 검색 후 메일 보내기)가 포함되기를, so that 크로스앱 데모 시나리오를 학습할 수 있다.
28. As a 학생 연구자, I want 합성 예시의 정답이 템플릿에서 결정적으로 정해지기를, so that 정답이 틀릴 걱정이 없다.
29. As a 학생 연구자, I want 합성 데이터 일부를 학습에서 빼서 데모 테스트셋으로 쓰기를, so that 데모 함수 정확도를 공정하게 잴 수 있다.
30. As a 학생 연구자, I want 데이터 생성이 시드로 재현되기를, so that 다시 만들어도 같은 데이터가 나온다.

### 평가

31. As a 학생 연구자, I want Mobile Actions eval split(961행)에서 모든 변형의 정확 일치 정확도를 재기를, so that 경량화 단계별 정확도를 주 지표로 비교할 수 있다.
32. As a 학생 연구자, I want 데모 테스트셋(약 100개)에서 모든 변형의 정확 일치 정확도를 재기를, so that 데모에서 실제로 될지 알 수 있다.
33. As a 학생 연구자, I want BFCL non-live simple·multiple에서 모든 변형을 평가하기를, so that 일반화 성능이 얼마나 떨어지는지 보고할 수 있다.
34. As a 학생 연구자, I want 원본 모델도 같은 평가로 재기를, so that SFT 효과를 표의 첫 줄로 보여줄 수 있다.
35. As a 학생 연구자, I want 양자화 변형을 PC에서 변환기 형식을 흉내 낸 fake-quant로 평가하기를, so that 기기에 올리기 전에 정확도를 알 수 있다.
36. As a 학생 연구자, I want 함수 이름과 인자가 모두 같아야 정확 일치로 세는 채점기를 하나로 두기를, so that 모든 평가가 같은 기준을 쓴다.
37. As a 학생 연구자, I want 채점기가 인자 비교 규칙(키 순서, 공백, 날짜 형식)을 명시적으로 고정하기를, so that 결과가 일관된다.
38. As a 학생 연구자, I want 여러 도구 호출이 나오는 예시도 채점되기를, so that 2~3개를 호출하는 Mobile Actions 예시와 크로스앱 예시를 평가할 수 있다.
39. As a 학생 연구자, I want 함수별·호출 수별로 정확도를 나눈 결과를 받기를, so that 어떤 함수가 경량화에 약한지 분석할 수 있다.
40. As a 학생 연구자, I want 평가 결과가 변형 이름과 함께 기계가 읽을 수 있는 파일로 저장되기를, so that 보고서 표와 그래프를 자동으로 만들 수 있다.
41. As a 학생 연구자, I want 최종 모델을 기기에서 Mobile Actions 100개로 다시 평가하기를, so that PC의 fake-quant 결과와 기기 결과가 일치하는지 확인할 수 있다.

### 기기 런타임과 에이전트

42. As a 데모 사용자, I want agent가 클라우드 Gemini 대신 기기 내 LiteRT-LM 최종 모델로 응답하기를, so that 인터넷 없이 에이전트가 동작한다.
43. As a 개발자, I want LiteRT-LM provider가 기존 `LlmProvider` 인터페이스를 구현하기를, so that orchestrator와 함수 실행 코드를 바꾸지 않아도 된다.
44. As a 개발자, I want provider가 대화 기록을 interaction ID별로 로컬에서 관리하기를, so that 도구 결과를 넣어 다음 턴을 이어갈 수 있다.
45. As a 개발자, I want provider가 AppFunctionMetadata를 학습 때와 똑같은 tool 정의로 바꾸기를, so that 모델이 학습 때 본 프롬프트를 그대로 받는다.
46. As a 개발자, I want provider가 system 메시지에 학습 때와 같은 형식으로 현재 날짜와 요일을 넣기를, so that 상대 날짜가 맞게 풀린다.
47. As a 개발자, I want provider가 모델 출력의 `<tool_call>` JSON을 도구 호출로 파싱하고 함수 이름을 AppFunction으로 되돌리기를, so that orchestrator가 함수 실행을 할 수 있다.
48. As a 개발자, I want 모르는 함수 이름이나 잘못된 JSON은 오류로 처리되기를, so that 에이전트가 죽지 않는다.
49. As a 개발자, I want provider를 설정에서 고를 수 있고 API 키가 없어도 동작하기를, so that Gemini 키 없이 실행할 수 있다.
50. As a 개발자, I want CPU와 GPU 백엔드를 고를 수 있기를, so that 두 백엔드를 비교 측정할 수 있다.
51. As a 개발자, I want `.litertlm` 파일을 adb로 기기에 넣고 앱이 그 경로에서 읽기를, so that 모델을 바꿀 때 앱을 다시 빌드하지 않아도 된다.
52. As a 개발자, I want Tailscale 무선 adb로 연결한 S24 Ultra에서 `run_privileged.sh`로 agent를 실행하기를, so that USB 없이 다른 앱의 AppFunctions를 호출할 수 있다.

### 데모 앱과 데모 시나리오

53. As a 데모 사용자, I want "내일 오후 3시에 팀 회의 일정 잡아줘" 같은 지시로 데모 앱 캘린더에 일정이 기록되기를, so that 캘린더 함수 실행을 볼 수 있다.
54. As a 데모 사용자, I want 메일 보내기 지시로 데모 앱의 보낸 메일함에 메일이 기록되기를, so that 메일 함수 실행을 볼 수 있다.
55. As a 데모 사용자, I want 연락처 추가 지시로 데모 앱 연락처 목록에 항목이 생기기를, so that 연락처 함수 실행을 볼 수 있다.
56. As a 데모 사용자, I want "손전등 켜줘"/"꺼줘"로 기기의 실제 손전등이 켜지고 꺼지기를, so that 실제 하드웨어 제어를 볼 수 있다.
57. As a 데모 사용자, I want "와이파이 설정 열어줘"로 실제 시스템 와이파이 설정 화면이 열리기를, so that 시스템 앱 열기를 볼 수 있다.
58. As a 데모 사용자, I want "강남역 근처 카페 지도에서 보여줘"로 실제 지도 앱이 검색어와 함께 열리기를, so that 지도 함수 실행을 볼 수 있다.
59. As a 데모 사용자, I want ChatApp에 메시지를 보내거나 연락처를 검색하거나 전화를 거는 지시가 동작하기를, so that 샘플 앱 연동을 볼 수 있다.
60. As a 데모 사용자, I want 여러 앱을 거치는 지시(예: ChatApp에서 연락처를 찾고 데모 앱으로 메일 보내기)가 한 번에 동작하기를, so that 크로스앱 에이전트를 볼 수 있다.
61. As a 데모 사용자, I want 데모 앱 화면에서 기록된 일정, 메일, 연락처를 확인하기를, so that 함수 실행 결과를 눈으로 확인할 수 있다.
62. As a 발표자, I want 데모 앱 기록을 한 번에 초기화하기를, so that 데모를 깨끗한 상태에서 다시 시작할 수 있다.
63. As a 개발자, I want 데모 앱의 7개 함수가 Mobile Actions 스키마(함수 이름, 인자 이름과 타입)를 그대로 따르기를, so that 학습 데이터와 데모가 일치한다.
64. As a 개발자, I want 와이파이 설정, 지도, 결과 화면을 여는 함수가 PendingIntent를 반환하기를, so that 백그라운드 실행 제약을 피하고 agent가 화면을 연다.
65. As a 발표자, I want 데모 시나리오 녹화본을 갖기를, so that 발표 중 기기 문제가 생겨도 데모를 보여줄 수 있다.

### 기기 측정

66. As a 학생 연구자, I want 최종 모델과 튜닝된 원본에 대해 CPU와 GPU 백엔드에서 TTFT, prefill 속도, decode 속도를 측정하기를, so that 경량화로 얼마나 빨라졌는지 보여줄 수 있다.
67. As a 학생 연구자, I want 같은 조건에서 최대 메모리와 `.litertlm` 파일 크기를 측정하기를, so that 메모리 절감을 보여줄 수 있다.
68. As a 학생 연구자, I want 측정이 데모 함수 10개가 들어간 실제 데모 프롬프트로 10회 반복한 중앙값이기를, so that 실사용 조건의 안정적인 수치를 얻는다.
69. As a 학생 연구자, I want 측정 결과가 파일로 PC에 저장되기를, so that 보고서 표를 자동으로 만들 수 있다.

### 보고서와 발표

70. As a 학생, I want 변형별 크기, 정확도(세 평가), 기기 성능을 한 표로 정리하기를, so that 경량화의 효과를 한눈에 보여줄 수 있다.
71. As a 학생, I want Pruning 라운드별 크기 대 정확도 그래프를 갖기를, so that iterative pruning의 효과를 보여줄 수 있다.
72. As a 학생, I want int8, int4, int4 + QAT 비교 결과를 갖기를, so that 직접 적용한 양자화 기법의 효과를 보여줄 수 있다.
73. As a 학생, I want 보고서를 서론 → 방법 → 실험 → 데모 → 한계 순으로 쓰기를, so that 정해진 양식이 없어도 일관된 구조를 갖는다.
74. As a 학생, I want 발표 자료가 보고서의 핵심 표, 그래프, 데모 영상을 담기를, so that 발표 시간 안에 결과를 전달할 수 있다.
75. As a 학생, I want 보고서에서 "함수 실행"과 "시스템 앱 열기"를 구분해 쓰기를, so that AppFunctions가 하는 일을 과장하지 않는다.

## Implementation Decisions

### 모듈 구성 (레포 루트 아래 네 영역)

- **compression**: Python(uv, Python 3.11). 데이터 변환·합성, SFT, pruning, KD, QAT, 변환.
- **eval**: Python 평가 하네스. Mobile Actions, 데모 테스트셋, BFCL을 다룬다.
- **android**: `android/appfunctions`를 포크한 사본. upstream 커밋을 기록하고 소스를 복사한다(submodule 아님). LiteRT-LM provider와 데모 앱을 추가한다.
- **report**: 보고서, 발표 자료, 결과 표와 그래프.

### 모델과 구조 (ADR-0002)

- 원본 모델: Qwen3-4B. 구조는 레이어 36개, hidden 2560, MLP 폭 9728, attention head 32개, KV head 8개, head_dim 128, 어휘 151,936, 임베딩 공유. 파라미터는 약 4.0B.
- 튜닝된 원본: 원본을 학습 데이터 전체로 2 epoch 전체 파라미터 SFT한 변형. 손실은 응답 토큰에만 걸고, bf16을 쓴다.
- 변형 목록: 원본 / 튜닝된 원본 / 1·2·3라운드 각각의 pruned 직후와 KD 후 / 3라운드 + QAT. 양자화 비교는 int8 recipe, int4 recipe, int4 + QAT로 한다.

### Pruning 라운드

- 라운드마다 줄이는 양:

  | | MLP 폭 | 레이어 | 크기 |
  |---|---|---|---|
  | 원본 | 9728 | 36 | 약 4.0B |
  | 1라운드 후 | 8128 | 33 | 약 3.3B |
  | 2라운드 후 | 6496 | 30 | 약 2.7B |
  | 3라운드 후 | 4864 | 27 | 약 2.1B |

- MLP 채널 중요도: 학습 데이터에서 뽑은 보정용 샘플에 대한 중간 활성값 크기. 모든 레이어에 같은 폭을 남긴다. 레이어마다 상위 채널을 고르되 남는 폭은 같다.
- 레이어 중요도: 레이어 입력과 출력 hidden state의 코사인 유사도(1 − cos). 값이 가장 작은 레이어부터 제거한다.
- 중요도는 라운드마다 현재 모델에서 다시 계산한다.
- 출력은 표준 Qwen3 config(스칼라 `intermediate_size`와 `num_hidden_layers`만 바뀜)로 transformers가 그대로 로드할 수 있어야 한다.
- attention head 수, KV head 수, hidden 크기, 어휘는 바꾸지 않는다.

### KD

- teacher는 항상 튜닝된 원본이다. 학습 중에 바로 추론한다(bf16).
- 손실: 응답 토큰에 대해 0.5·KL(teacher‖student, T=1) + 0.5·CE.
- 라운드마다 1 epoch, 전체 파라미터 학습.

### QAT와 변환 (ADR-0001)

- QAT: 3라운드 KD에 변환기의 int4 block32 가중치 양자화를 흉내 내는 fake-quant(straight-through estimator)를 선형 레이어에 넣는다. 블록 크기와 대칭 여부 등은 변환기의 recipe와 같게 맞춘다. 저장되는 체크포인트는 fp/bf16이고 실제 반올림은 변환기가 한다.
- 변환: `litert-torch export_hf`(버전 고정)로 `.litertlm`을 만들고 Qwen3 템플릿과 tool call 처리기를 쓴다. 양자화 recipe는 int8(`dynamic_wi8_afp32`)과 int4(`dynamic_wi4b32_afp32`)를 쓴다.
- 미리 양자화된 체크포인트(GPTQ/AWQ)는 쓰지 않는다. 변환기가 받지 않는다.

### 데이터 형식 (프롬프트 계약)

- Qwen3 chat 템플릿을 쓴다. system 메시지에 tool 정의 목록과 현재 날짜·요일이 들어간다.
- 모델 출력은 빈 think 블록 뒤에 `<tool_call>{"name": ..., "arguments": {...}}</tool_call>`이 1개 이상 오는 형식이다.
- tool 정의는 데모 함수 10개 전체이고 순서가 고정된다. Mobile Actions의 대문자 타입은 소문자 JSON Schema 타입으로 정규화한다.
- **프롬프트 계약 golden 파일**은 두 가지를 담는다. 하나는 데모 함수 10개의 tool 정의 목록이고, 다른 하나는 대표 대화 몇 개를 렌더링한 프롬프트 문자열과 모델 출력을 파싱한 결과다. Python 데이터 변환기와 Android provider가 모두 이 파일을 기준으로 삼는다.
- 합성 데이터: ChatApp 함수 3개와 크로스앱 조합에 대한 템플릿 기반 영어 예시 약 1,000개. 시드를 고정한다. 그중 일부를 떼어 데모 테스트셋 약 100개로 쓰고, 이것은 학습에 쓰지 않는다.

### 평가

- 채점기 하나: (모델 출력 텍스트, 정답 도구 호출 목록) → 정확 일치 여부.
  - 도구 호출의 순서는 무시하고 집합으로 비교한다.
  - 인자는 키 순서를 무시한다.
  - 문자열의 앞뒤 공백은 정규화한다.
  - 날짜·시간은 정답 형식 문자열 그대로 비교한다.
- Mobile Actions eval 961개, 데모 테스트셋 약 100개, BFCL non-live simple·multiple.
- PC 평가는 HF 모델로 한다. 양자화 변형은 fake-quant로 평가한다.
- 결과는 변형 이름, 평가셋, 전체 정확도, 함수별·호출 수별 정확도를 담아 기계가 읽을 수 있는 파일로 저장한다.

### Android

- 새 LLM provider: 기존 `LlmProvider` 인터페이스를 LiteRT-LM Kotlin API(`litertlm-android`, 버전 고정)로 구현한다.
  - interaction ID별 대화 기록을 로컬에 저장한다.
  - AppFunctionMetadata를 프롬프트 계약과 같은 tool 정의로 바꾼다.
  - 모델 출력을 직접 파싱해서 orchestrator의 도구 호출 형식으로 돌려준다. 자동 tool calling은 끈다.
  - provider 목록 enum과 팩토리, DI에 등록한다. API 키 검사를 통과하도록 처리한다.
  - CPU/GPU 백엔드를 선택할 수 있다(GPU는 manifest에 OpenCL 선언이 필요하다).
  - 모델 파일은 기기 저장소 경로에서 읽는다.
- 데모 앱: 함수 7개를 Mobile Actions 스키마 그대로 AppFunctions로 노출한다.
  - 캘린더 등록, 메일 보내기, 연락처 추가는 앱 내부 저장소에 기록하고 결과 화면을 여는 PendingIntent를 반환한다.
  - 손전등 켜기·끄기는 카메라 torch를 직접 제어한다.
  - 와이파이 설정 열기와 지도 검색은 시스템 설정 intent와 지도 intent를 감싼 PendingIntent를 반환한다.
  - 기록 초기화 기능을 둔다.
- ChatApp: 샘플 그대로 쓴다.
- 실행: Tailscale 무선 adb(`adb connect`) 후 `run_privileged.sh`. 연결이 끊기면 다시 실행해야 한다.

### 순서와 위험

1. 처음부터 끝까지 이어지는 경로 검증: 임의로 줄인 Qwen3 → `export_hf` → `.litertlm` → S24 Ultra → provider → ChatApp 함수 호출. 실패하면 ADR-0002를 다시 연다.
2. 데이터 변환과 합성
3. SFT, 평가 하네스, 데모 앱
4. Pruning 3라운드와 QAT
5. 변환과 기기 측정
6. 데모 녹화, 보고서, 발표

가능한 한 빨리 진행하고, 마감은 12/2다. SFT를 시작하기 전에 GPU를 점유한 다른 학습 작업을 종료할지 사용자에게 확인한다.

## Testing Decisions

좋은 테스트는 모듈의 외부 동작만 본다. 입력을 주고 출력과 관찰 가능한 결과를 확인하며, 중요도 계산 순서나 내부 텐서 같은 구현 세부는 검증하지 않는다. 테스트 seam은 네 개뿐이다.

1. **파이프라인 단계 CLI** (Python): 아주 작은 랜덤 초기화 Qwen3(레이어 4개, hidden 64 수준)로 각 단계를 실행하고 다음을 확인한다.
   - 출력 체크포인트가 transformers로 다시 로드되는지
   - forward가 도는지
   - config의 MLP 폭과 레이어 수, 파라미터 수가 기대값과 같은지
   - KD와 SFT 몇 스텝에서 손실이 줄어드는지
   - QAT 체크포인트가 fp로 저장되는지
   - 단계 출력이 `export_hf`로 변환되는지(느리면 별도 표시)
2. **프롬프트 계약 golden 파일** (Python ↔ Android):
   - Python 데이터 변환기가 대표 대화를 golden 프롬프트와 바이트 단위로 같게 렌더링하는지
   - Android provider의 tool 정의 변환과 프롬프트 구성이 같은 golden과 일치하는지(JVM 단위 테스트)
   - 양쪽 파서가 golden 모델 출력을 같은 도구 호출로 파싱하는지
3. **평가 채점기와 하네스** (Python):
   - 정답을 그대로 돌려주는 가짜 모델로 하네스 전체를 돌리면 100%가 나오는지
   - 일부러 틀린 출력(함수 이름 오류, 인자 오류, 호출 누락, 잘못된 JSON)은 실패로 세는지
   - 인자 정규화 규칙이 지켜지는지
4. **기기 E2E** (adb 스크립트, 반자동):
   - 데모 앱 함수 7개를 `cmd app_function execute-app-function`으로 하나씩 직접 실행한다.
   - agent로 데모 시나리오를 실행한다.
   - 기기 측정 스크립트로 TTFT, prefill, decode, 메모리를 수집한다.

기존 테스트 선례: `android/appfunctions` 샘플의 JVM 단위 테스트(agent 모듈)와 instrumented 테스트(ChatApp) 구성을 따른다. Python 쪽은 선례가 없으므로 pytest를 쓴다.

## Out of Scope

- one-shot pruning 비교군 (시간이 남으면)
- AWQ식 스케일 조정 (시간이 남으면)
- 한국어 지시 (시간이 남으면)
- attention head, hidden 크기, 어휘(임베딩) pruning
- 레이어마다 폭이 다른 non-uniform pruning
- GPTQ/AWQ로 미리 양자화한 체크포인트를 기기에 배포하는 것
- NPU 백엔드
- 시스템 캘린더·연락처 저장소에 실제로 쓰거나 실제 메일을 보내는 것
- 설정 앱이나 지도 앱 내부를 조작하는 것(와이파이 켜고 끄기, 검색 결과 읽기)
- 음성 입력(agent의 Gemini Live 경로)
- 다른 공개 tool calling 데이터셋(xLAM, Glaive, Hermes, ToolACE)을 학습에 섞는 것. 필요해지면 따로 결정한다.

## Further Notes

- 용어는 `GLOSSARY.md`를 따른다. ADR-0001(런타임과 양자화), ADR-0002(원본 모델과 teacher), ADR-0003(데모 함수 집합)을 존중한다.
- Mobile Actions는 CC-BY-4.0이므로 보고서에 출처를 표기한다. Google이 FunctionGemma 270M으로 보고한 수치(파인튜닝 전 58%, 후 85%)를 참고 비교치로 쓸 수 있다.
- LiteRT-LM v0.20.0, litert-torch v0.10.0(또는 사용할 nightly)은 고정해서 기록한다. 변환에는 RAM 32GB 이상과 Python 3.11이 필요하다.
- AppFunctions는 Android 16 이상에서만 동작하므로, S24 Ultra의 OS 버전을 첫 작업에서 확인해야 한다.
- 이 레포는 같은 과제의 이전 작업 공간과 무관하게 새로 시작한다. 이전 작업 공간은 참고하지 않는다.
