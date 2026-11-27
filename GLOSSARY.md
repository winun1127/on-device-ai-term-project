# 온디바이스 Tool Calling 에이전트용 경량 언어 모델

On-device AI 강의 term project. 큰 언어 모델에 pruning·knowledge distillation·quantization을 적용해 작은 모델로 만들고, 그 모델이 Galaxy S24 Ultra 안에서 AppFunctions를 호출하는 에이전트로 동작하게 한다.

## 모델

**원본 모델 (Base Model)**:
경량화를 시작하는 모델. 학습 전 상태 그대로이며, teacher가 아니다.
_Avoid_: large model, teacher

**튜닝된 원본 (Tuned Base)**:
원본 모델을 학습 데이터로 SFT한 변형. Knowledge distillation의 teacher는 항상 이 모델이다.
_Avoid_: teacher(원본 모델을 가리키는 뜻으로), fine-tuned base

**변형 (Variant)**:
경량화 파이프라인의 한 단계를 거쳐 나온 모델 하나. 예: 원본, pruned, pruned+KD, pruned+KD+quant.
_Avoid_: 버전, 체크포인트(모델 단위의 뜻으로)

**Pruning 라운드 (Pruning Round)**:
Iterative pruning의 한 단계. 현재 모델에서 중요도를 다시 계산해 목표 압축량의 일부를 잘라내고, 이어서 짧은 knowledge distillation으로 성능을 복구한다.
_Avoid_: iteration, step

**최종 모델 (Deployed Model)**:
기기에 올려 데모에 쓰는 변형 하나.
_Avoid_: 온디바이스 모델, 배포 모델

## 에이전트

**도구 호출 (Tool Call)**:
모델이 출력하는 함수 이름과 인자의 묶음. 실제로 실행되었는지와는 무관하다.
_Avoid_: function call(실행의 뜻으로)

**데모 함수 (Demo Function)**:
데모에서 에이전트가 호출할 수 있는 AppFunction. CalendarApp의 함수 4개, TodoApp의 함수 5개, ChatApp의 함수 3개로 이루어진다. Mobile Actions 데이터셋의 함수 중 데모 함수로 남은 것은 일정 만들기 하나뿐이다.
_Avoid_: 도구 목록, API

**프롬프트 계약 (Prompt Contract)**:
데모 함수와 그 스키마를 고정한 것. 항상 최신 하나만 있다. Mobile Actions나 BFCL처럼 외부 데이터셋으로 평가할 때는 계약이 아니라 그 데이터셋의 도구 목록을 쓴다.
_Avoid_: tool schema, 함수 목록, 계약 v1/v2

**일정 (Calendar Event)**:
시각이 정해진 약속. CalendarApp이 다룬다. 지시에 시각이 있으면 일정이다.
_Avoid_: 이벤트(할 일과 섞어 쓰는 뜻으로)

**할 일 (Task)**:
마감 날짜만 있거나 날짜가 없는 해야 할 일. TodoApp이 다루며 완료할 수 있다. 지시에 "일정"이나 "할 일"이 명시되면 그 말을 따른다.
_Avoid_: todo, 일정(마감의 뜻으로)

**함수 실행 (Function Execution)**:
도구 호출을 받아 기기에서 해당 AppFunction을 실제로 실행하는 것.
_Avoid_: 도구 호출(실행의 뜻으로)

## 평가

**정확 일치 (Exact Match)**:
한 예시에서 모델의 도구 호출 목록이 정답과 함수 이름·인자까지 모두 같은 것. 정확도 지표는 모두 이 기준으로 센다.
_Avoid_: 정답률, success

**데모 테스트셋 (Demo Test Set)**:
데모 함수에 대한 지시 약 100개로 이루어진 평가용 묶음. 한 번의 호출로 끝나는 지시, 조회 결과를 받아 다음 호출을 이어가는 여러 턴 지시, 여러 앱을 거치는 시나리오로 구성된다.
_Avoid_: 자체 평가셋, custom set
