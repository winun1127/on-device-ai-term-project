# 04: Android provider가 프롬프트 계약을 따름

**What to build:** 02의 최소 LiteRT-LM provider를 03의 프롬프트 계약에 맞춘다. provider가 해야 할 일은 네 가지다.
- 기기에서 받은 AppFunctionMetadata로 golden과 똑같은 tool 정의를 만든다. 함수 이름과 AppFunction 사이의 매핑도 포함한다.
- golden과 같은 Qwen3 프롬프트를 직접 렌더링한다. 현재 날짜와 요일을 포함하고, LiteRT-LM의 자동 tool calling은 쓰지 않는다.
- 모델 출력의 `<tool_call>`을 golden과 같은 규칙으로 파싱해 orchestrator의 도구 호출로 돌려준다.
- 도구 결과를 대화 기록에 넣어 다음 턴을 이어간다.

완료되면 학습 때 본 프롬프트와 기기에서 실제로 쓰는 프롬프트가 같다는 것이 테스트로 보장된다.

**Blocked by:** 02, 03

**Status:** ready-for-agent

- [ ] JVM 테스트: 데모 함수 10개의 metadata(테스트용으로 구성)를 변환한 tool 정의가 golden과 일치한다.
- [ ] JVM 테스트: 대표 대화의 렌더링 결과가 golden 프롬프트와 바이트 단위로 일치한다.
- [ ] JVM 테스트: golden 모델 출력을 파싱한 결과가 Python 파서 결과와 같다. 잘못된 출력은 오류로 처리되고 agent가 죽지 않는다.
- [ ] 함수 이름이 해당 패키지의 AppFunction ID로 정확히 되돌려진다.
- [ ] 기기에서 ChatApp 함수 지시로 다중 턴(도구 결과 반영)이 동작한다(02의 공식 모델 사용).
- [ ] CPU와 GPU 백엔드를 설정에서 고를 수 있다.
