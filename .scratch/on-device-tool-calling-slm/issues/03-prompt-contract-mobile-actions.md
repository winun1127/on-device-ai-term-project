# 03: 프롬프트 계약 golden 파일 + Mobile Actions 변환

**What to build:** 학습과 배포가 같은 프롬프트를 쓰도록 "프롬프트 계약"을 코드와 golden 파일로 고정하고, Mobile Actions를 그 형식으로 변환한다.
- **데모 함수 10개의 tool 정의**: Mobile Actions 7개는 원래 스키마에서 대문자 타입만 소문자 JSON Schema로 정규화한다. ChatApp 3개는 샘플 ChatApp의 AppFunction 선언에서 이름, 설명, 인자를 가져온다. 순서는 고정한다.
- **Qwen3 chat 템플릿 렌더링**: system 메시지에 tool 정의 목록과 날짜·요일을 넣는다. thinking은 끄고 빈 think 블록을 둔다.
- **`<tool_call>` JSON 파서**를 만든다.
- **변환**: Mobile Actions train 8,693개와 eval 961개를 이 형식으로 변환한다. 행마다 원래 7개 대신 데모 함수 10개 전체를 tool 목록으로 쓴다.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [x] 데모 함수 10개의 tool 정의가 고정된 순서로 golden 파일에 있다.
- [x] 대표 대화 몇 개(단일 호출, 다중 호출, 도구 결과가 있는 턴)를 렌더링한 프롬프트 문자열과 모델 출력을 파싱한 결과가 golden 파일에 있다.
- [x] pytest: Python 렌더러가 golden 프롬프트와 바이트 단위로 일치한다.
- [x] pytest: 파서가 golden 모델 출력을 기대한 도구 호출 목록으로 파싱한다. 잘못된 JSON이나 모르는 함수는 명시적인 오류가 난다.
- [x] Mobile Actions 변환 결과가 train과 eval로 나뉘어 저장되고, 개수가 원본과 같다.
- [x] 변환된 예시를 다시 파싱하면 원래 정답 도구 호출과 같다(전 행 round-trip 검사).
- [x] Mobile Actions developer 턴의 날짜와 요일이 system 메시지로 옮겨진다.
- [x] 데이터 출처(CC-BY-4.0)와 다운로드 리비전을 기록했다.

## Comments

**2026-11-27 (implementer, branch `ticket/03-prompt-contract`)**

- Golden 파일: `contract/prompt_contract.json` (레포 루트). `tools`(데모 함수 10개, 고정 순서)와 `cases` 4개(`single_call`, `multi_call_non_ascii`, `after_tool_result`, `final_answer_after_tool_result`)가 있다. case의 프롬프트와 모델 출력은 우리 렌더러가 아니라 공식 Qwen3-4B chat 템플릿(`Qwen/Qwen3-4B` rev `1cfa9a72…`, `enable_thinking=False`)으로 생성했다(`compression/scripts/make_golden.py`). 그래서 Python과 Android 렌더러를 독립된 기준으로 검증할 수 있다.
- ChatApp 함수 3개(`searchContacts`, `sendMessage`, `makeCall`)는 upstream `android/appfunctions` 커밋 `8340c0c93197aa9ddd76dd773fef2ebc0b22c88f`의 KDoc과 인자에서 가져왔다.
- 코드: `compression/src/toolcall_slm/prompt_contract.py`(`render_prompt`, `render_tool_calls`, `parse_tool_calls`, `ToolCallParseError`/`UnknownFunctionError`), `mobile_actions.py`(`convert_row`). pytest 24개가 통과한다(`cd compression && uv run pytest`).
- 변환: `scripts/convert_mobile_actions.py`를 실행하면 train 8,693행과 eval 961행이 나온다. 전 행 round-trip이 일치했고 요일 불일치는 0건이었다. 출력 JSONL은 gitignore했다. `compression/data/mobile_actions/stats.json`에 HF 리비전 `e920309bc2acbc2e99a5e3201cf37df2b9fd9151`, sha256, CC-BY-4.0을 기록했다.
- 추가 확인: 각 split에서 300행을 샘플링해 비교했더니 `prompt + completion`이 HF `apply_chat_template` 결과와 같았다. 토큰 길이는 1,149~1,497이다(시스템 프롬프트만 약 1.1k 토큰이다).
- system 메시지는 Mobile Actions developer 턴의 앞 두 줄(날짜, 요일)만 쓴다. "You are a model that can do function calling…" 줄은 Qwen3 tool 블록과 겹쳐서 뺐다.
- 04에 대한 주의: JSON은 `json.dumps(ensure_ascii=False)`와 바이트 단위로 같아야 한다(구분자 `", "`/`": "`, 비ASCII 문자는 그대로). 이전 assistant 턴에는 think 블록이 없다.
