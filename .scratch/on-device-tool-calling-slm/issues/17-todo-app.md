# 17: TodoApp

**What to build:** TodoApp을 독립 Gradle 프로젝트 `android/TodoApp/`으로 만든다. 15의 TodoApp 함수 5개를 AppFunctions로 노출한다. 구조는 16의 CalendarApp과 같다.
- **할 일 저장소**: 처음 실행할 때 고정된 예시 할 일 5개를 넣는다. 마감이 있는 것과 없는 것을 섞는다.
- **화면**: 할 일 목록. 생성, 수정, 완료, 삭제는 이 화면을 여는 PendingIntent를 반환한다.
- **`list_tasks`**: 완료되지 않은 할 일만 JSON 문자열로 반환한다.
- **초기화**: 앱 버튼과 adb 인텐트로 예시 데이터 상태로 되돌린다.
- **잘못된 ID**: 없는 `task_id`는 AppFunction 오류로 처리한다.

**Blocked by:** 15

**Status:** ready-for-agent

- [ ] JVM/Robolectric 테스트: 저장소, 함수 5개 동작(완료한 할 일이 `list_tasks`에서 빠지는 것 포함), 초기화, AppFunctions XML이 계약과 일치한다.
- [ ] S24 Ultra에서 `list-app-functions`에 함수 5개가 보이고, adb로 5개를 실행하면 기대 동작을 한다(검증 스크립트).
- [ ] `list_tasks`의 반환 문자열이 15의 골든 도구 결과 형식과 바이트 단위로 같다.

## Comments
