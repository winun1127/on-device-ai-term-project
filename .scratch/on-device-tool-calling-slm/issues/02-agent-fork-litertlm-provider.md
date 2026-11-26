# 02: Agent 포크 + LiteRT-LM provider로 ChatApp 함수 호출

**What to build:** `android/appfunctions`를 이 레포의 android 영역으로 가져온다. submodule로 붙이지 않고 소스를 복사하며, upstream 커밋 해시를 기록한다. agent의 `LlmProvider` 자리에 LiteRT-LM Kotlin API로 만든 최소 provider를 추가하고 provider 목록, 팩토리, DI에 등록한다. 이 단계의 provider는 공식 Qwen3 `.litertlm`(예: litert-community의 Qwen3 0.6B나 1.7B)을 기기 저장소에서 읽어 쓴다. 프롬프트 형식이 아직 정교하지 않아도 된다. 완료되면 Tailscale 무선 adb로 연결한 S24 Ultra에서 `run_privileged.sh`로 agent를 실행하고, 지시 하나로 ChatApp 함수 하나(예: 연락처 검색)가 실제로 함수 실행까지 이어진다.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] android 영역에 agent와 ChatApp 소스가 있고, upstream 커밋 해시가 기록되어 있다.
- [ ] agent와 ChatApp이 빌드되고 S24 Ultra에 설치된다.
- [ ] LiteRT-LM Android 의존성 버전이 고정되어 있다. GPU 백엔드를 위한 manifest 선언이 있다.
- [ ] 설정에서 LiteRT-LM provider를 고를 수 있고, Gemini API 키 없이도 orchestrator가 진행된다.
- [ ] provider가 기기 저장소 경로의 `.litertlm` 파일을 로드한다. 모델은 adb push로 넣는다.
- [ ] provider가 interaction ID별 대화 기록을 로컬에 유지해서, 도구 결과를 넣고 다음 턴을 이어간다.
- [ ] 무선 adb(Tailscale)로 `run_privileged.sh`가 동작한다. 동작하지 않으면 우회 방법을 기록했다.
- [ ] 지시 하나로 ChatApp 함수 하나가 실제로 실행되는 것을 화면이나 로그로 확인했다.
- [ ] agent가 PendingIntent 결과를 자동으로 여는지, 버튼으로 보여주는지 확인해 기록했다.
