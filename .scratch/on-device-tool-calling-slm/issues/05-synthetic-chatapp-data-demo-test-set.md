# 05: ChatApp 합성 데이터 + 데모 테스트셋

**What to build:** 공개 데이터가 없는 ChatApp 함수 3개(메시지 보내기, 연락처 검색, 전화 걸기)와 크로스앱 조합에 대해, 템플릿 기반 영어 합성 예시 약 1,000개를 시드를 고정해 만든다. 이름, 메시지, 시간 목록을 조합하고 정답은 템플릿에서 결정적으로 정해진다. 그중 약 100개(크로스앱 시나리오 포함)를 데모 테스트셋으로 떼어 학습에서 제외한다. 나머지는 03의 Mobile Actions train과 합쳐 최종 학습 데이터로 만든다. 모두 03의 프롬프트 계약 형식을 따른다.

**Blocked by:** 03

**Status:** ready-for-agent

- [x] 같은 시드로 다시 생성하면 같은 데이터가 나온다.
- [x] 합성 예시가 ChatApp 함수 3개를 고루 포함하고, 크로스앱 예시(ChatApp 함수와 Mobile Actions 함수를 함께 호출)를 포함한다.
- [x] ChatApp 함수의 실제 호출 흐름(연락처 검색으로 ID를 얻은 뒤 메시지 보내기 또는 전화 걸기)이 데이터에 도구 결과 턴으로 반영되어 있다.
- [x] 모든 예시가 03의 렌더러와 파서로 round-trip된다.
- [x] 데모 테스트셋 약 100개가 학습 데이터와 겹치지 않는다(지시 문자열 기준 검사).
- [x] 최종 학습 데이터의 함수별 개수 통계를 기록했다.

## Comments

**결과 (ticket/05-synthetic-data):**

- 코드: `compression/src/toolcall_slm/synthetic.py`(`generate(seed)`, `call_counts`), 스크립트 `compression/scripts/make_synthetic_data.py`, 테스트 `compression/tests/test_synthetic.py`(7개; 전체 31개 통과).
- 출력(.jsonl은 gitignore, stats는 커밋): `compression/data/synthetic/{train,demo_test}.jsonl` + `stats.json`, `compression/data/final/train.jsonl` + `stats.json`.
- 시드 0: 시나리오 455개(9종), 행 1,030개. 한 행은 모델 턴 하나이고, 2~3턴 시나리오는 2~3행이 된다. train 928행(410 시나리오), 데모 테스트셋 102행(45 시나리오, 종류별 10%를 시나리오 단위로 분리). 같은 시드로 다시 만들면 sha256까지 같다.
- 최종 학습 데이터: Mobile Actions train 8,693 + 합성 train 928 = 9,621행. 함수별 호출 수: create_calendar_event 3215, send_email 2099, create_contact 1945, show_map 1837, open_wifi_settings 1117, turn_on_flashlight 830, turn_off_flashlight 727, searchContacts 410, sendMessage 171, makeCall 122.
- 흐름: searchContacts → 도구 결과(upstream `ContactSearchResult` 목록 JSON) → sendMessage/makeCall. sendMessage 뒤에는 `"Message sent to: X."` 결과와 텍스트 답변 턴(`tool_calls: []`)이 온다. makeCall과 Mobile Actions 함수는 PendingIntent를 반환해서 upstream orchestrator가 턴을 멈추므로, 그 뒤에는 모델 턴이 없다. 그래서 검색 결과가 필요 없는 호출(캘린더, 지도, 손전등)은 두 번째 턴에서 ChatApp 호출과 함께 낸다.
- 크로스앱: 메일(send_email), 연락처 저장(create_contact), 메시지+캘린더, 메시지+지도, 전화+손전등 켜기/끄기.
- 메모: 최종 데이터에서 ChatApp 행은 약 10%다. 07에서 ChatApp 정확도가 낮으면 업샘플링한다. 도구 결과 문자열 형식은 04의 provider와 맞춰야 한다(골든 규칙: 반환값의 JSON 문자열).
