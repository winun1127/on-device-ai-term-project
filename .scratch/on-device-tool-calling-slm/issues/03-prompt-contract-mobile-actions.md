# 03: 프롬프트 계약 golden 파일 + Mobile Actions 변환

**What to build:** 학습과 배포가 같은 프롬프트를 쓰도록 "프롬프트 계약"을 코드와 golden 파일로 고정하고, Mobile Actions를 그 형식으로 변환한다.
- **데모 함수 10개의 tool 정의**: Mobile Actions 7개는 원래 스키마에서 대문자 타입만 소문자 JSON Schema로 정규화한다. ChatApp 3개는 샘플 ChatApp의 AppFunction 선언에서 이름, 설명, 인자를 가져온다. 순서는 고정한다.
- **Qwen3 chat 템플릿 렌더링**: system 메시지에 tool 정의 목록과 날짜·요일을 넣는다. thinking은 끄고 빈 think 블록을 둔다.
- **`<tool_call>` JSON 파서**를 만든다.
- **변환**: Mobile Actions train 8,693개와 eval 961개를 이 형식으로 변환한다. 행마다 원래 7개 대신 데모 함수 10개 전체를 tool 목록으로 쓴다.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 데모 함수 10개의 tool 정의가 고정된 순서로 golden 파일에 있다.
- [ ] 대표 대화 몇 개(단일 호출, 다중 호출, 도구 결과가 있는 턴)를 렌더링한 프롬프트 문자열과 모델 출력을 파싱한 결과가 golden 파일에 있다.
- [ ] pytest: Python 렌더러가 golden 프롬프트와 바이트 단위로 일치한다.
- [ ] pytest: 파서가 golden 모델 출력을 기대한 도구 호출 목록으로 파싱한다. 잘못된 JSON이나 모르는 함수는 명시적인 오류가 난다.
- [ ] Mobile Actions 변환 결과가 train과 eval로 나뉘어 저장되고, 개수가 원본과 같다.
- [ ] 변환된 예시를 다시 파싱하면 원래 정답 도구 호출과 같다(전 행 round-trip 검사).
- [ ] Mobile Actions developer 턴의 날짜와 요일이 system 메시지로 옮겨진다.
- [ ] 데이터 출처(CC-BY-4.0)와 다운로드 리비전을 기록했다.
