# 11: 데모 앱 (Mobile Actions 7개 함수)

**What to build:** ADR-0003에 따라 Mobile Actions 7개 함수를 그 스키마(함수 이름, 인자 이름과 타입) 그대로 AppFunctions로 노출하는 데모 앱을 android 영역에 만든다.
- **캘린더 등록, 메일 보내기, 연락처 추가**: 앱 내부 저장소에 기록하고 결과 화면을 여는 PendingIntent를 반환한다.
- **손전등 켜기·끄기**: 카메라 torch를 직접 제어한다.
- **와이파이 설정 열기, 지도 검색**: 시스템 설정 화면과 지도 앱을 여는 PendingIntent를 반환한다.
- **앱 화면**: 기록된 일정, 메일, 연락처를 보여주고, 기록을 한 번에 초기화하는 기능을 둔다.

**Blocked by:** 02

**Status:** wontfix (ADR-0004로 대체: DemoApp은 16 CalendarApp, 17 TodoApp으로 바뀌고 12에서 삭제)

- [x] 데모 앱이 빌드되어 S24 Ultra에 설치되고, `adb shell cmd app_function list-app-functions`에 7개 함수가 보인다.
- [x] 노출된 함수의 이름, 인자 이름, 타입이 03의 golden tool 정의와 일치한다.
- [x] adb `execute-app-function`으로 7개 함수를 하나씩 실행했을 때 각각 기대 동작을 한다. 기록이 생기거나, 손전등이 켜지고 꺼지거나, PendingIntent가 반환된다.
- [x] 반환된 PendingIntent를 실행하면 실제 와이파이 설정 화면, 지도 앱(검색어 포함), 결과 화면이 열린다.
- [x] 초기화 기능으로 기록이 모두 지워진다.
- [x] 7개 함수를 차례로 실행하는 adb 검증 스크립트가 있다.

## Comments

- 2026-11-27 (ticket/11-demo-app): `android/DemoApp/` 추가 (패키지 `com.example.demoapp`, AppFunctions 1.0.0-rc01, ChatApp과 같은 설정). 함수 ID는 `com.example.demoapp.appfunctions.MobileActionsFunctions#<golden 이름>`.
  - JVM/Robolectric 테스트 15개 통과: 저장소(RecordStoreTest), 함수 동작(MobileActionsTest), 결과 화면·초기화(MainActivityTest), 그리고 컴파일러가 생성한 AppFunctions XML을 `contract/prompt_contract.json`과 비교하는 FunctionSchemaGoldenTest(이름, 인자 이름, 타입, required, 설명).
  - S24 Ultra에서 `android/scripts/verify_demo_app.sh -s 127.0.0.1:38721` 결과 14 PASS / 0 FAIL: 기기의 `list-app-functions`도 golden과 일치, 기록 저장, torch on/off(`dumpsys media.camera`), PendingIntent를 `--pending-intent-path property/androidAppfunctionsReturnValue`로 실행하면 DemoApp 결과 화면, `WifiSettingsActivity`, Google Maps `MapsActivity`(`dat=geo:0,0?q=Seoul%20Station`)가 열린다. 초기화 후 기록 0건.
  - 지도: 기기에 지도 앱이 둘(Google Maps, TMAP)이라 geo: 인텐트가 선택창을 띄워서, Google Maps가 설치되어 있으면 그 앱으로 고정했다. 이 폰의 Google Maps는 아직 한 번도 실행되지 않아 첫 실행 약관 화면이 먼저 나온다. 약관 동의는 사용자가 직접 해야 하므로 손대지 않았다. 데모 전에 한 번 "동의 및 계속"을 눌러 둘 것.
  - 초기화: 앱의 "Reset records" 버튼, 또는 `adb shell am start -a com.example.demoapp.action.RESET -n com.example.demoapp/.MainActivity`.
  - 메모: 공유 notes의 `11-demo-app.md`(티켓 04/12용).
