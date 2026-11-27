# 18: 새 데모 테스트셋 생성 + 최종 모델 평가 + 재학습 판정

**What to build:** 15의 계약으로 데모 테스트셋 약 100개를 `make_synthetic_data.py`로 새로 만든다. 시드는 고정한다. 아직 학습에 쓰지 않으므로 전부 평가용이다. 이 데모 테스트셋과 Mobile Actions(데이터셋 자체 도구)로 최종 모델 `r3-qat-int4`(PC fake-quant)를 평가한다. 그 결과로 다시 학습할지 판정한다(ADR-0004).

데모 테스트셋 구성:
- **한 번의 호출로 끝나는 지시**: 함수 12개를 고루 쓴다.
- **조회 결과를 받아 ID로 수정, 삭제, 완료하는 여러 턴 지시**: 예: "내일 회의 4시로 미뤄줘", "우유 사기 끝났어"
- **여러 앱을 거치는 시나리오**: 예: 할 일 목록을 보고 일정 잡기, 오늘 일정을 조회해 ChatApp으로 보내기, 연락처를 찾아 메시지를 보내고 할 일 추가하기

지켜야 할 점:
- 도구 결과는 16, 17의 앱 반환 형식과 예시 데이터를 따른다.
- PendingIntent를 반환하는 호출 뒤에는 orchestrator가 턴을 멈춘다(05 Comments 참고). 시나리오는 이 흐름을 따른다.
- 일정과 할 일의 경계가 애매한 지시는 넣지 않는다.

**Blocked by:** 15

**Status:** ready-for-agent

- [x] 같은 시드로 다시 생성하면 sha256까지 같고, 모든 예시가 렌더러와 파서로 round-trip된다.
- [x] 함수별, 종류별(한 번 호출, 여러 턴, 크로스앱) 개수 통계를 기록했다.
- [x] `r3-qat-int4`의 데모 테스트셋 정확 일치를 전체 기준과 "새 함수 8개 중 하나라도 정답에 있는 예시" 기준으로 기록했다. 함수별, 종류별 결과도 남겼다.
- [x] `r3-qat-int4`의 Mobile Actions 정확도를 데이터셋 자체 도구로 다시 측정해 기록했다(이전 89%와 조건이 다르다는 점 명시).
- [x] 판정: 전체 85% 미만이거나 새 함수 예시 70% 미만이면 19를 `ready-for-human`으로 올린다. 아니면 19를 `wontfix`로 닫는다. 판정 근거를 여기 Comments에 적었다.
- [x] 실패 예시를 유형별로 분류했다(함수 선택, 인자, ID 옮겨 적기, 일정과 할 일 혼동, 파싱).

## Comments

**결과 (ticket/18-demo-test-set-eval)**

- 생성: `compression/src/toolcall_slm/synthetic.py`를 새 계약용으로 다시 썼다. `scripts/make_synthetic_data.py --seed 0`은 이제 데모 테스트셋만 만든다(`data/synthetic/demo_test.jsonl`, 112행, 61 시나리오, sha256 `bdf1bafa…743f`). 두 번 생성해 sha256이 같았고, 112행 모두 렌더러·파서로 round-trip했다. 학습 데이터는 만들지 않는다. `data/final/stats.json`은 현재 최종 모델의 학습 데이터 기록이라 그대로 두었다. 15의 strict xfail 3개는 지웠다.
- 구성(`data/synthetic/stats.json`): single 28행(19 시나리오), multi_turn 55행(26), cross_app 29행(16). 함수별 행 수는 list_tasks 20, searchContacts 19, list_calendar_events 16, create_calendar_event 11, create_task 11, sendMessage 11, update_calendar_event 7, delete_calendar_event 6, complete_task 6, makeCall 5, update_task 4, delete_task 4, 텍스트 답변 12다. 새 함수 8개 중 하나라도 정답에 있는 행은 74개다.
  - 크로스앱 6종: 할 일 목록을 보고 일정 만들기, 메시지와 할 일 추가, 일정 시간 변경과 메시지, 일정 취소와 전화, 할 일 완료와 메시지, 일정과 할 일 한 번에 만들기.
  - 도구 결과는 골든과 같은 형식(`pc.to_json`, 키 순서 `event_id, title, datetime` / `task_id, title, due_date`, 8자리 16진수 ID, 마감 없는 할 일은 `null`)이다. 골든 예시(Meeting with Mina, Dentist, Buy milk, Pay rent, Call the plumber)를 포함한 목록에서 2–5개를 뽑는다. PendingIntent 함수 뒤에는 모델 턴이 없다(테스트로 보장). 이전 결과가 필요 없는 호출은 마지막 호출과 같은 턴에 함께 낸다.
  - 넣지 않은 것: "오늘 일정을 조회해 ChatApp으로 보내기"처럼 조회 결과를 메시지 본문으로 요약하는 시나리오. `messageBody`의 표현이 정해지지 않아 정확 일치로 채점할 수 없다. 대신 조회한 ID로 일정을 바꾸고 메시지를 보내는 시나리오를 넣었다.
- 채점: 결과 JSON에 `per_category`와 `per_subset.new_functions`를 추가했다. 결과는 교체 이전 파일을 덮지 않도록 `evaluation/results/adr-0004/r3-qat-int4/`에 두었다(`results/README.md`).
- `r3-qat-int4`(r3-qat + `dynamic_wi4b32_afp32` fake-quant, PC, greedy) 데모 테스트셋 정확 일치:
  - 전체 **30/112 = 26.8%**, 새 함수 예시 **2/74 = 2.7%**
  - 종류별: single 12/28(42.9%), multi_turn 15/55(27.3%), cross_app 3/29(10.3%)
  - 시나리오 종류별: send_message 9/9, make_call 6/6, search_contact 6/6, create_calendar_event 4/5, cross_message_and_task 3/6, list_tasks 2/6이고 나머지 12종은 0이다.
  - 함수별(행 기준): searchContacts 12/19, sendMessage 3/11, makeCall 3/5, create_calendar_event 4/11, list_tasks 2/20, 텍스트 답변 6/12. 나머지 새 함수 7개는 모두 0이다.
- Mobile Actions(행마다 데이터셋 자체 도구 7개): **523/961 = 54.4%**(앞 100개 52/100). 이전 92.5%(PC)와 89/100(기기)은 계약(도구 10개, 고정된 순서) 프롬프트로 잰 것이라 조건이 다르다. 떨어진 원인은 데이터셋 행마다 다른 parameters 속성 순서다. 정답 함수의 속성 순서가 이전 계약과 같은 행은 413/452(91.4%)로 이전과 비슷하다. 순서가 다른 행은 110/509(21.6%)다. 오답 437개는 거의 모두 인자를 빠뜨린 mismatch다(예: `create_calendar_event`에서 `title` 누락). parse 오류는 1개다.
- 실패 82행 분류(파싱 → 일정/할 일 혼동 → 함수 선택 → ID → 인자 순서로 판정):
  - 함수 선택 56: 학습한 함수로 쏠린다. 조회·수정·삭제 지시에 `create_calendar_event`를 부르고, 할 일 완료·수정 지시에 `searchContacts`를 부른다. 조회 결과를 받은 뒤 텍스트로 답해야 할 때 다시 `list_tasks`를 부르거나, 크로스앱에서 `update/delete_calendar_event` 대신 `create_calendar_event`를 낸다.
  - 일정과 할 일 혼동 22: `create_task` 지시 5개가 모두 `create_calendar_event`(시각 19:00)로 나갔다. 할 일 수정·완료·삭제도 일정 생성으로 나갔다.
  - 인자 4: 날짜 계산 오류 1개, `create_task`의 `due_date`에 datetime을 쓴 경우 1개, 할 일 목록에서 다른 할 일 제목을 고른 경우 2개.
  - ID 옮겨 적기 0, 파싱 0: 모델이 ID를 받는 함수를 한 번도 고르지 않아서 ID 옮겨 적기는 판단할 수 없다. 크로스앱 2번째 턴의 `endpointValue`는 모두 맞게 옮겼다.

**판정: 19를 `ready-for-human`으로 올린다.** 전체 26.8%가 기준 85%에 못 미치고, 새 함수 예시 2.7%가 기준 70%에 못 미친다. 두 기준 모두 크게 미달한다. ChatApp 흐름(send_message, make_call, search_contact 21/21)은 학습한 대로 유지되지만 새 함수 8개는 사실상 쓰지 못한다. 19에서 함께 볼 점:
  - 다시 학습하려면 새 함수의 함수 선택부터 배워야 한다. 특히 일정과 할 일의 구분, 그리고 조회 → ID 호출 흐름이 필요하다.
  - Mobile Actions를 섞는다면 데이터셋 자체 도구로 렌더링한다. 이때 속성 순서가 행마다 다르므로, 지금 모델이 속성 순서에 기대는 문제도 함께 고쳐야 한다.
