# 17: TodoApp

**What to build:** TodoApp을 독립 Gradle 프로젝트 `android/TodoApp/`으로 만든다. 15의 TodoApp 함수 5개를 AppFunctions로 노출한다. 구조는 16의 CalendarApp과 같다.
- **할 일 저장소**: 처음 실행할 때 고정된 예시 할 일 5개를 넣는다. 마감이 있는 것과 없는 것을 섞는다.
- **화면**: 할 일 목록. 생성, 수정, 완료, 삭제는 이 화면을 여는 PendingIntent를 반환한다.
- **`list_tasks`**: 완료되지 않은 할 일만 JSON 문자열로 반환한다.
- **초기화**: 앱 버튼과 adb 인텐트로 예시 데이터 상태로 되돌린다.
- **잘못된 ID**: 없는 `task_id`는 AppFunction 오류로 처리한다.

**Blocked by:** 15

**Status:** ready-for-agent

- [x] JVM/Robolectric 테스트: 저장소, 함수 5개 동작(완료한 할 일이 `list_tasks`에서 빠지는 것 포함), 초기화, AppFunctions XML이 계약과 일치한다.
- [x] S24 Ultra에서 `list-app-functions`에 함수 5개가 보이고, adb로 5개를 실행하면 기대 동작을 한다(검증 스크립트).
- [x] `list_tasks`의 반환 문자열이 15의 골든 도구 결과 형식과 바이트 단위로 같다.

## Comments

- 구현: `android/TodoApp/` (`com.example.todoapp`, 함수 클래스 `com.example.todoapp.appfunctions.TodoFunctions`, 서비스 `TodoAppFunctionService`). 예시 할 일 5개 중 앞의 3개가 골든 `TASKS_RESULT`와 같고(ID 포함), 나머지 `b83d4c21`(마감 있음)과 `07fa62e8`(마감 없음)을 완료/삭제하면 `list_tasks`가 골든 도구 결과와 바이트 단위로 같다(JVM 테스트와 기기 스크립트 둘 다 확인). 없는 `task_id`는 `AppFunctionElementNotFoundException`(기기에서 code 1500)이다.
- 테스트: `cd android/TodoApp && ./gradlew testDebugUnitTest` (17개). 기기: `android/scripts/verify_todo_app.sh -s <SERIAL>` (S24 Ultra에서 13개 PASS).
- 설치: `cd android/TodoApp && ./gradlew installDebug` 또는 `adb install -r app/build/outputs/apk/debug/app-debug.apk`. 초기화: `adb shell am start -a com.example.todoapp.action.RESET -n com.example.todoapp/.MainActivity`.
