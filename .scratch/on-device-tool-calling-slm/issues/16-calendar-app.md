# 16: CalendarApp

**What to build:** CalendarApp을 독립 Gradle 프로젝트 `android/CalendarApp/`으로 만든다. 15의 CalendarApp 함수 4개를 AppFunctions로 노출한다. 설정은 지금 DemoApp과 같은 방식(AppFunctions 1.0.0-rc01, KDoc 설명, 골든 비교 테스트)을 따르고, 필요한 코드는 DemoApp에서 복사한다.
- **일정 저장소**: 앱 안에 둔다. 처음 실행할 때 고정된 예시 일정 5개를 넣는다. 날짜는 데모 당일 기준으로 상대 배치한다(오늘, 내일 등).
- **화면**: 일정 목록. 생성, 수정, 삭제는 이 화면을 여는 PendingIntent를 반환한다.
- **`list_calendar_events`**: 화면을 열지 않고 JSON 문자열을 반환한다.
- **초기화**: 앱 버튼과 adb 인텐트로 예시 데이터 상태로 되돌린다.
- **잘못된 ID**: 없는 `event_id`가 오면 AppFunction 오류로 실패하고, 앱이 죽지 않는다.

**Blocked by:** 15

**Status:** ready-for-agent

- [x] JVM/Robolectric 테스트: 저장소, 함수 4개 동작, 초기화, 컴파일러가 생성한 AppFunctions XML이 `contract/prompt_contract.json`과 일치한다.
- [x] S24 Ultra에서 `list-app-functions`에 함수 4개가 보이고, adb `execute-app-function`으로 4개를 실행하면 기대 동작을 한다(검증 스크립트).
- [x] `list_calendar_events`의 반환 문자열이 15의 골든 도구 결과 형식과 바이트 단위로 같다.

## Comments

- 구현: `android/CalendarApp/` (패키지 `com.example.calendarapp`, 함수 클래스 `com.example.calendarapp.appfunctions.CalendarFunctions`, 생성 서비스 `CalendarAppFunctionService`). 테스트 `cd android/CalendarApp && ./gradlew testDebugUnitTest` 21개 통과.
- 예시 일정 5개는 ID가 고정이다. 오늘 09:30 Team standup(`a1c4e702`), 12:30 Lunch with Jisoo(`6e2b9f14`), 내일 14:00 Meeting with Mina(`3f9a1c2e`), 17:30 Dentist(`b07d4e81`), 모레 19:00 Movie night(`d58c3a96`). 내일 두 개는 15의 골든 도구 결과와 같다. 날짜는 처음 실행하거나 초기화한 날 기준이므로 데모 당일에는 초기화를 한 번 해야 한다.
- 초기화: 앱의 "Reset to sample events" 버튼, 또는 `adb shell am start -a com.example.calendarapp.action.RESET -n com.example.calendarapp/.MainActivity`.
- 없는 `event_id`: `AppFunctionElementNotFoundException`(기기에서 code 1500)으로 실패하고 앱은 계속 돈다. 오류 문구는 KDoc에 넣지 않았다(설명이 계약 문자열과 정확히 같아야 하므로).
- 기기 검증: `android/scripts/verify_calendar_app.sh -s 127.0.0.1:38721 [--no-build] [--no-launch]`, S24 Ultra에서 13개 PASS(2026-11-27). `list_calendar_events(내일)`이 골든 문자열(날짜만 내일로 바꿈)과 바이트 단위로 같다.
