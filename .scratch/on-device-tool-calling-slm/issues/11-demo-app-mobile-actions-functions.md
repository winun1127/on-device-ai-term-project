# 11: 데모 앱 (Mobile Actions 7개 함수)

**What to build:** ADR-0003에 따라 Mobile Actions 7개 함수를 그 스키마(함수 이름, 인자 이름과 타입) 그대로 AppFunctions로 노출하는 데모 앱을 android 영역에 만든다.
- **캘린더 등록, 메일 보내기, 연락처 추가**: 앱 내부 저장소에 기록하고 결과 화면을 여는 PendingIntent를 반환한다.
- **손전등 켜기·끄기**: 카메라 torch를 직접 제어한다.
- **와이파이 설정 열기, 지도 검색**: 시스템 설정 화면과 지도 앱을 여는 PendingIntent를 반환한다.
- **앱 화면**: 기록된 일정, 메일, 연락처를 보여주고, 기록을 한 번에 초기화하는 기능을 둔다.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] 데모 앱이 빌드되어 S24 Ultra에 설치되고, `adb shell cmd app_function list-app-functions`에 7개 함수가 보인다.
- [ ] 노출된 함수의 이름, 인자 이름, 타입이 03의 golden tool 정의와 일치한다.
- [ ] adb `execute-app-function`으로 7개 함수를 하나씩 실행했을 때 각각 기대 동작을 한다. 기록이 생기거나, 손전등이 켜지고 꺼지거나, PendingIntent가 반환된다.
- [ ] 반환된 PendingIntent를 실행하면 실제 와이파이 설정 화면, 지도 앱(검색어 포함), 결과 화면이 열린다.
- [ ] 초기화 기능으로 기록이 모두 지워진다.
- [ ] 7개 함수를 차례로 실행하는 adb 검증 스크립트가 있다.
