# 01: Pruning한 Qwen3를 `.litertlm`으로 변환해 기기에서 실행

**What to build:** ADR-0002가 걸어 둔 위험을 가장 먼저 검증한다. 바꿀 위험은 "pruning으로 모양이 바뀐 Qwen3가 LiteRT-LM으로 변환되어 S24 Ultra에서 돌아가는가"이다. compression 영역의 Python 환경(uv, Python 3.11)에 `litert-torch`를 설치하고 버전을 고정한다. Qwen3-4B에서 레이어 일부와 MLP 채널 일부를 단순히 잘라내 표준 Qwen3 config로 저장한다. 중요도 계산 없이, 레이어마다 같은 폭을 남기는 방식이면 된다. 이것을 `export_hf`의 int4 recipe로 `.litertlm`으로 변환하고, Tailscale 무선 adb로 연결한 S24 Ultra에서 LiteRT-LM 명령줄 도구로 실행해 텍스트를 생성한다. 그러면 스펙의 순서 1단계 중 변환 위험 부분이 검증된다.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] S24 Ultra의 Android 버전과 API 레벨을 확인해 기록했다. AppFunctions에 필요한 Android 16 이상인지도 기록했다.
- [ ] uv 환경(Python 3.11)과 `litert-torch`, transformers, torch 버전이 고정되어 있다.
- [ ] MLP 폭과 레이어 수를 줄인 Qwen3 체크포인트가 transformers로 로드되고 forward가 돈다.
- [ ] 그 체크포인트가 `export_hf`(int4)로 `.litertlm`으로 변환된다. 변환 명령, 걸린 시간, 최대 RAM을 기록했다.
- [ ] 변환된 모델이 S24 Ultra에서 CPU 백엔드로 의미 있는 텍스트를 생성한다. GPU 백엔드 결과도 기록했다.
- [ ] Qwen3 템플릿과 tool call 처리기가 적용된 상태로 변환되었는지 확인했다(메타데이터나 실행 로그로).
- [ ] 실패했다면 원인과 대안(예: 다른 모양, Gemma3)을 기록하고 사용자에게 ADR-0002를 다시 열 것을 알렸다.
