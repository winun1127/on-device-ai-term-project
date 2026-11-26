# 02: Agent 포크 + LiteRT-LM provider로 ChatApp 함수 호출

**What to build:** `android/appfunctions`를 이 레포의 android 영역으로 가져온다. submodule로 붙이지 않고 소스를 복사하며, upstream 커밋 해시를 기록한다. agent의 `LlmProvider` 자리에 LiteRT-LM Kotlin API로 만든 최소 provider를 추가하고 provider 목록, 팩토리, DI에 등록한다. 이 단계의 provider는 공식 Qwen3 `.litertlm`(예: litert-community의 Qwen3 0.6B나 1.7B)을 기기 저장소에서 읽어 쓴다. 프롬프트 형식이 아직 정교하지 않아도 된다. 완료되면 Tailscale 무선 adb로 연결한 S24 Ultra에서 `run_privileged.sh`로 agent를 실행하고, 지시 하나로 ChatApp 함수 하나(예: 연락처 검색)가 실제로 함수 실행까지 이어진다.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [x] android 영역에 agent와 ChatApp 소스가 있고, upstream 커밋 해시가 기록되어 있다.
- [x] agent와 ChatApp이 빌드되고 S24 Ultra에 설치된다.
- [x] LiteRT-LM Android 의존성 버전이 고정되어 있다. GPU 백엔드를 위한 manifest 선언이 있다.
- [x] 설정에서 LiteRT-LM provider를 고를 수 있고, Gemini API 키 없이도 orchestrator가 진행된다.
- [x] provider가 기기 저장소 경로의 `.litertlm` 파일을 로드한다. 모델은 adb push로 넣는다.
- [x] provider가 interaction ID별 대화 기록을 로컬에 유지해서, 도구 결과를 넣고 다음 턴을 이어간다.
- [x] 무선 adb(Tailscale)로 `run_privileged.sh`가 동작한다. 동작하지 않으면 우회 방법을 기록했다.
- [x] 지시 하나로 ChatApp 함수 하나가 실제로 실행되는 것을 화면이나 로그로 확인했다.
- [x] agent가 PendingIntent 결과를 자동으로 여는지, 버튼으로 보여주는지 확인해 기록했다.

## Comments

**2026-11-27 (ticket/02-agent-litertlm-provider)**

- 소스: `android/agent`, `android/ChatApp` = android/appfunctions `8340c0c9` 복사본. 변경 내역은 `android/UPSTREAM.md`.
- 의존성: `com.google.ai.edge.litertlm:litertlm-android:0.20.0` (Google Maven, `agent/gradle/libs.versions.toml`). GPU용으로 manifest에 `libOpenCL.so`, `libOpenCL-car.so`, `libOpenCL-pixel.so`를 `uses-native-library`(required=false)로 선언했다.
- provider: `agent/.../data/litertlm/`. `LiteRtLmProvider`는 interaction ID별 대화 기록을 메모리에 두고, 매 턴 전체 대화를 Qwen3 형식으로 렌더링해서 새 Session으로 raw 생성한다. `<tool_call>` 파싱은 직접 한다. 프롬프트 형식은 `Qwen3PromptFormat` 한 파일에 모아 두었으니 티켓 04에서 이 파일을 golden 계약으로 교체하면 된다. tool 정의는 당분간 `GeminiToolConverter`를 재사용한다.
- provider 선택: Settings 화면이 아니라 Agent Demo 상단의 모델 드롭다운에서 `<file> [CPU]`나 `<file> [GPU]`를 고른다. API 키 검사는 LITERTLM일 때 빈 키로 통과한다.
- 모델: `/sdcard/Android/data/com.example.appfunctions.agent/files/models/*.litertlm`. 이 디렉터리는 앱이 직접 만들어야 하고, push한 파일은 `chmod 666`이 필요하다. 전체 과정은 `android/scripts/device_run.sh`에 있다.
- run_privileged.sh: Tailscale로 포워딩한 adb(`127.0.0.1:38721`)에서 그대로 동작한다. 단, agent 실행 중에 `uiautomator dump`를 돌리면 UiAutomation을 빼앗겨서 권한을 잃는다.
- 기기 확인(S24 Ultra, Qwen3-1.7B int8): `@ChatApp search contacts for Alice`를 보내면 `searchContacts` 실행 후 Alice Smith 답변까지 나온다(CPU에서 턴당 약 3분, 프롬프트 약 6.3k 토큰). GPU에서는 같은 크기 프롬프트 한 턴이 9초다. Progressive tool disclosure는 꺼야 한다. 켜 두면 1.7B 모델이 discovery tool을 반복 호출한다.
- PendingIntent: 텍스트 agent는 결과 화면을 자동으로 열지 않는다. 루프를 멈추고 "Yes, go ahead" 버튼을 보여 주며, 버튼을 누르면 ChatApp 통화 화면이 열린다(`makeCall`로 확인). 음성(Live) agent는 자동으로 연다.
- 빌드와 테스트는 JDK 21로 해야 한다(JDK 17에서는 Robolectric 테스트 4개가 SDK 37 때문에 실패한다). 자세한 내용은 공유 노트 `notes/02-android.md`에 있다.

