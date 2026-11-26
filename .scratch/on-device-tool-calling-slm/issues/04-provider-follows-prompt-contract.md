# 04: Android provider가 프롬프트 계약을 따름

**What to build:** 02의 최소 LiteRT-LM provider를 03의 프롬프트 계약에 맞춘다. provider가 해야 할 일은 네 가지다.
- 기기에서 받은 AppFunctionMetadata로 golden과 똑같은 tool 정의를 만든다. 함수 이름과 AppFunction 사이의 매핑도 포함한다.
- golden과 같은 Qwen3 프롬프트를 직접 렌더링한다. 현재 날짜와 요일을 포함하고, LiteRT-LM의 자동 tool calling은 쓰지 않는다.
- 모델 출력의 `<tool_call>`을 golden과 같은 규칙으로 파싱해 orchestrator의 도구 호출로 돌려준다.
- 도구 결과를 대화 기록에 넣어 다음 턴을 이어간다.

완료되면 학습 때 본 프롬프트와 기기에서 실제로 쓰는 프롬프트가 같다는 것이 테스트로 보장된다.

**Blocked by:** 02, 03

**Status:** ready-for-agent

- [x] JVM 테스트: 데모 함수 10개의 metadata(테스트용으로 구성)를 변환한 tool 정의가 golden과 일치한다.
- [x] JVM 테스트: 대표 대화의 렌더링 결과가 golden 프롬프트와 바이트 단위로 일치한다.
- [x] JVM 테스트: golden 모델 출력을 파싱한 결과가 Python 파서 결과와 같다. 잘못된 출력은 오류로 처리되고 agent가 죽지 않는다.
- [x] 함수 이름이 해당 패키지의 AppFunction ID로 정확히 되돌려진다.
- [x] 기기에서 ChatApp 함수 지시로 다중 턴(도구 결과 반영)이 동작한다(02의 공식 모델 사용).
- [x] CPU와 GPU 백엔드를 설정에서 고를 수 있다.

## Comments

**2026-11-27 (implementer, branch `ticket/04-provider-contract`)**

- 코드: `android/agent/.../data/litertlm/`의 `PromptContract.kt`(golden tool 목록 로드, 이름↔AppFunction 매핑, metadata→tool 정의 변환, 도구 결과 정규화), `Qwen3PromptFormat.kt`(Python `render_prompt`/`parse_tool_calls`와 같은 렌더러와 파서, `json.dumps(ensure_ascii=False)` 형식의 JSON writer), `LiteRtLmProvider.kt`(위 둘을 사용). provider는 더 이상 `GeminiToolConverter`를 쓰지 않는다.
- golden 파일은 복사하지 않는다. APK에는 `app/build.gradle.kts`에서 `contract/`를 Java resource 디렉터리로 추가해서 넣고, JVM 테스트는 `contract/prompt_contract.json`을 그 자리에서 읽는다.
- 프롬프트에는 설치된 앱과 관계없이 항상 데모 함수 10개를 golden 순서대로 넣는다. 약 1.1k 토큰이라 02의 6.3k 토큰 문제도 풀린다. 매핑 규칙은 함수 ID가 `#<이름>`으로 끝나고 패키지가 맞는 AppFunction이다(Mobile Actions 7개는 `com.example.demoapp`, ChatApp 3개는 `com.example.chatapp`). 설치되지 않은 함수를 호출하면 `UnknownToolCall`로 돌려준다. 그러면 agent가 오류 결과를 모델에 넘기고 계속 진행한다. 파싱 실패나 계약에 없는 이름은 `LlmResponse.Error`로 처리되고 agent는 죽지 않는다.
- 도구 결과: agent가 주는 pretty-print JSON(객체, 리스트)은 Python `json.dumps` 형식으로 다시 쓰고, 문자열 결과는 JSON 문자열로 감싼다. 05의 합성 데이터와 같은 형식이다. 날짜(`now`)는 대화 첫 턴에 고정해서 이후 턴에도 그대로 쓴다.
- 기기 metadata를 `toTool`로 변환해 보니 10개 모두 golden과 같았다(drift 경고 없음). 단, `imageUris`는 기기에서 `android.net.Uri` 객체 배열이라 변환기에서 문자열로 바꾼다.
- litertlm JVM 테스트 16개와 전체 unit test가 통과한다. 다루는 내용: 10개 함수 metadata 변환 결과 = golden, golden case 4개의 렌더링 바이트 일치, golden 출력 파싱 일치, 잘못된 출력 7종의 오류 처리, golden ChatApp 대화를 provider로 재생했을 때 프롬프트 바이트 일치와 함수 ID 복원.
- 기기 확인(S24 Ultra, 공식 Qwen3-1.7B int8):
  - GPU: "Search ChatApp contacts for Alice, then message her that I am running late." → searchContacts → 결과 반영 → sendMessage{"1"} → "Message sent to: Alice Smith." → 텍스트 답변까지 동작했다. 턴당 약 2.6~2.9초.
  - CPU: 캘린더 지시 → demoapp `create_calendar_event`가 33초 만에 나왔다(이전 173초) → PendingIntent 버튼이 표시됐다.
  - CPU/GPU는 Agent Demo의 모델 드롭다운(`[CPU]`/`[GPU]`)에서 고른다.
- 주의: Progressive tool disclosure는 꺼야 한다. 크로스앱 지시에는 `@ChatApp` 접두어를 붙이지 않는다. 자세한 내용은 공유 노트 `notes/04-provider.md`에 있다.
