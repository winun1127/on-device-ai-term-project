# 12: 최종 모델 데모 E2E + 기기 정확도 확인

**What to build:** 24에서 확정한 최종 모델을 기기에 올리고, 04의 provider를 거쳐 agent가 데모 시나리오를 처음부터 끝까지 실행한다. 시나리오는 데모 함수 12개(ADR-0004: CalendarApp 4개, TodoApp 5개, ChatApp 3개) 각각과 크로스앱 시나리오 몇 개다. 시작 전에 DemoApp을 걷어내고 데모 구성을 새 앱으로 바꾼다. 기기에서 데모 테스트셋 100개를 다시 돌려 PC의 fake-quant 결과와 일치하는지 확인하고, 데모 시나리오를 녹화한다.

**Blocked by:** 04, 16, 17, 24

**Status:** ready-for-agent

- [ ] `android/DemoApp/`과 `android/scripts/verify_demo_app.sh`를 지웠다. `device_run.sh`가 agent, ChatApp, CalendarApp, TodoApp을 설치하고, `docs/demo.md`가 이 구성(초기화 포함)에 맞게 고쳐져 있다.
- [ ] 최종 모델 `.litertlm`으로 agent가 데모 함수 12개 각각을 지시 하나(조회가 필요한 수정·삭제·완료는 조회 → 실행 흐름)로 실행한다(화면 녹화).
- [ ] 크로스앱 시나리오(예: TodoApp 할 일 목록을 보고 CalendarApp에 일정을 잡은 뒤 ChatApp으로 알리기) 2개 이상이 동작한다(화면 녹화).
- [x] (1차 시도, 아카이브) 기기에서 Mobile Actions eval 100개를 실행한 결과와 PC fake-quant 결과의 정확 일치 정확도 차이를 기록했다. 차이가 크면 원인을 분석했다.
- [ ] 24의 최종 모델로 기기에서 데모 테스트셋 100개를 실행한 결과와 PC fake-quant 결과의 정확 일치 정확도 차이를 기록했다. 차이가 크면 원인을 분석했다(ADR-0005: Mobile Actions 대신 데모 테스트셋).
- [x] 데모 실행 절차(무선 adb 연결, `run_privileged.sh`, 모델 push, 초기화)가 문서로 정리되어 있다.
- [ ] 실패한 시나리오가 있으면 원인(모델 출력, 파싱, 함수 실행)을 기록했다.

## Comments

**2026-11-27 (부분 완료, 데모 실행·녹화 전에서 중단)** 사용자 요청으로 DemoApp 수정이 예정되어 있어 데모 실행과 녹화 이전까지만 진행했다.

- 기기 정확도: 최종 모델 `export-r3-qat-int4/model.litertlm`(sha256 `1eadbe77…`)을 GPU 백엔드에서 Mobile Actions eval 앞 100개로 평가했다. 기기 89/100(89.0%), 같은 100개의 PC fake-quant(`r3-qat-int4`) 89/100(89.0%)로 차이 0.0%p이고, 100개 출력이 모두 바이트 단위로 같았다. 결과: `evaluation/results/r3-qat-int4-device-gpu/mobile_actions.json`(`pc_comparison` 포함). 소요 2,297 s, 시작 35.4 °C / thermal 0, 종료 35.6 °C / thermal 1. 명령: `litert_lm_advanced_main --backend=gpu --sampler_top_k=1 --max_output_tokens=512`.
- 데모 실행 절차: `docs/demo.md`(무선 adb, 설치, 모델 push, `run_privileged.sh`, 시나리오, 초기화).
- 남은 일(DemoApp 수정 후): 데모 함수 10개와 크로스앱 시나리오 2개 이상을 agent로 실행·녹화하고, 실패 원인을 기록한다. agent 앱은 13 측정 때 force-stop된 상태이고 Progressive tool disclosure는 꺼 두었다.

**2026-11-27 (ADR-0004 반영)** 데모 함수가 CalendarApp/TodoApp CRUD로 바뀌어 기준을 고쳤다. 위 기기 정확도(89/100)는 이전 계약(도구 10개) 기준 기록이며 그대로 유효하다(`litert_lm_advanced_main`, DemoApp과 무관). 최종 모델이 19로 바뀌면 기기 eval을 다시 돌린다.
