# 16: CalendarApp

**What to build:** CalendarApp을 독립 Gradle 프로젝트 `android/CalendarApp/`으로 만든다. 15의 CalendarApp 함수 4개를 AppFunctions로 노출한다. 설정은 지금 DemoApp과 같은 방식(AppFunctions 1.0.0-rc01, KDoc 설명, 골든 비교 테스트)을 따르고, 필요한 코드는 DemoApp에서 복사한다.
- **일정 저장소**: 앱 안에 둔다. 처음 실행할 때 고정된 예시 일정 5개를 넣는다. 날짜는 데모 당일 기준으로 상대 배치한다(오늘, 내일 등).
- **화면**: 일정 목록. 생성, 수정, 삭제는 이 화면을 여는 PendingIntent를 반환한다.
- **`list_calendar_events`**: 화면을 열지 않고 JSON 문자열을 반환한다.
- **초기화**: 앱 버튼과 adb 인텐트로 예시 데이터 상태로 되돌린다.
- **잘못된 ID**: 없는 `event_id`가 오면 AppFunction 오류로 실패하고, 앱이 죽지 않는다.

**Blocked by:** 15

**Status:** ready-for-agent

- [ ] JVM/Robolectric 테스트: 저장소, 함수 4개 동작, 초기화, 컴파일러가 생성한 AppFunctions XML이 `contract/prompt_contract.json`과 일치한다.
- [ ] S24 Ultra에서 `list-app-functions`에 함수 4개가 보이고, adb `execute-app-function`으로 4개를 실행하면 기대 동작을 한다(검증 스크립트).
- [ ] `list_calendar_events`의 반환 문자열이 15의 골든 도구 결과 형식과 바이트 단위로 같다.

## Comments
