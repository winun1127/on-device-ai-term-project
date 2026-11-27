# 15: 프롬프트 계약을 CalendarApp/TodoApp 데모 함수로 교체

**What to build:** ADR-0004에 따라 `contract/prompt_contract.json`을 데모 함수 12개로 바꾼다. 계약은 최신 하나만 둔다. 계약 교체와 함께 바뀌어야 하는 쪽도 고친다.
- **Python 쪽**: `prompt_contract.py`, 골든, 테스트
- **agent 쪽**: `PromptContract`, `LiteRtLmProvider`
- **Mobile Actions 평가**: 계약 대신 데이터셋 자체의 도구 목록(행마다 들어 있는 `tools`)으로 프롬프트를 만든다. BFCL과 같은 방식이다.

| 앱 | 함수 | 반환 |
|---|---|---|
| CalendarApp | `create_calendar_event(title, datetime)` (Mobile Actions 스키마 그대로) | 일정 화면 PendingIntent |
| | `list_calendar_events(date)` `date`: `YYYY-MM-DD`, 필수 | `[{event_id, title, datetime}]` JSON |
| | `update_calendar_event(event_id, title?, datetime?)` | 일정 화면 PendingIntent |
| | `delete_calendar_event(event_id)` | 일정 화면 PendingIntent |
| TodoApp | `create_task(title, due_date?)` `due_date`: `YYYY-MM-DD` | 할 일 화면 PendingIntent |
| | `list_tasks()` 완료되지 않은 할 일만 | `[{task_id, title, due_date}]` JSON |
| | `update_task(task_id, title?, due_date?)` | 할 일 화면 PendingIntent |
| | `complete_task(task_id)` | 할 일 화면 PendingIntent |
| | `delete_task(task_id)` | 할 일 화면 PendingIntent |
| ChatApp | `searchContacts`, `sendMessage`, `makeCall` (지금 그대로) | |

- `event_id`와 `task_id`는 8자리 16진수 문자열이다(짧은 UUID). `update_*`는 바꿀 필드만 넘긴다.
- 함수 설명(description)은 일정과 할 일의 경계(GLOSSARY: 일정, 할 일)를 모델이 구분할 수 있게 쓴다.
- 도구 결과 문자열은 골든 규칙(반환값의 JSON 문자열)을 따른다. 16, 17의 앱이 이 형식 그대로 반환해야 한다.

**Blocked by:** 없음

**Status:** ready-for-agent

- [x] `contract/prompt_contract.json`에 위 12개 함수만 있고, Python 렌더러와 파서로 round-trip하는 골든 케이스가 새 함수를 포함한다(조회 → 도구 결과 → ID로 수정/삭제/완료하는 여러 턴 포함).
- [x] agent JVM 테스트: 12개 함수의 metadata를 변환한 tool 정의, 렌더링, 파싱이 골든과 일치한다.
- [x] Mobile Actions 평가가 데이터셋 자체의 도구 목록으로 프롬프트를 만들고, 그 정답이 그 도구 목록으로 파싱·채점된다(테스트로 보장).
- [x] 기존 `evaluation/results/*`는 지우지 않는다. 결과 JSON 또는 README에 "프롬프트 계약 교체 이전(도구 10개) 결과"임을 표시한다.

## Comments

- 골든 도구 결과 형식(16, 17): `contract/prompt_contract.json`의 `cases` 중 `update_calendar_event_after_list`(일정), `complete_task_after_list`(할 일)의 `role: tool` 메시지 `content`. 생성 코드는 `compression/scripts/make_golden.py`의 `EVENTS_RESULT`, `TASKS_RESULT`. Python `json.dumps(list, ensure_ascii=False)` 형식(`, `와 `: ` 구분자, 키 순서 `event_id, title, datetime` / `task_id, title, due_date`)이고, 마감이 없는 할 일은 `"due_date": null`이다. 앱은 이 텍스트를 String 결과로 그대로 반환한다.
- 패키지: CalendarApp `com.example.calendarapp`, TodoApp `com.example.todoapp`(`PromptContract.PACKAGES`). 함수 ID는 `#<함수 이름>`으로 끝나야 한다.
- 남은 일: `synthetic.py`의 크로스앱 시나리오가 빠진 함수(send_email 등)를 써서 `make_synthetic_data.py`가 지금 실패한다. 관련 테스트 2개와 `demo_test` gold 테스트는 strict xfail로 두었다(18에서 고친다). DemoApp의 `FunctionSchemaGoldenTest`도 계약에서 7개 함수가 빠져 실패한다.
