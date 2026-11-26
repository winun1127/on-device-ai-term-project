# 06: 평가 하네스 + 원본 모델 평가

**What to build:** 모든 변형을 같은 기준으로 재는 평가 하네스를 eval 영역에 만들고, 원본 모델(Qwen3-4B)을 평가해 결과 표의 첫 줄을 만든다.
- **채점기**: (모델 출력 텍스트, 정답 도구 호출 목록)을 받아 정확 일치 여부를 낸다. 도구 호출은 순서를 무시한 집합으로, 인자는 키 순서를 무시하고 문자열 앞뒤 공백을 정규화해서 비교한다.
- **하네스**: 변형(HF 체크포인트) 하나와 평가셋 하나를 받아 결과 파일을 만든다. 평가셋은 Mobile Actions eval, 데모 테스트셋, BFCL non-live simple·multiple이다.

**Blocked by:** 03, 05

**Status:** ready-for-agent

- [x] pytest: 정답을 그대로 돌려주는 가짜 모델로 세 평가셋 모두 100%가 나온다.
- [x] pytest: 함수 이름 오류, 인자 오류, 호출 누락, 잘못된 JSON 출력을 실패로 센다. 인자 정규화 규칙이 지켜진다.
- [x] 결과 파일에 변형 이름, 평가셋, 전체 정확도, 함수별 정확도, 호출 수별 정확도가 들어 있다.
- [x] BFCL 평가는 공식 `bfcl-eval` 도구나 그와 같은 채점 기준으로 실행되고, 사용한 버전이 기록되어 있다.
- [x] 원본 모델의 세 평가셋 결과가 저장되어 있다.
- [x] 이후 양자화 변형을 위해 fake-quant 평가 옵션을 받을 수 있는 자리가 있다(실제 구현은 10에서 한다).

## Comments

**결과 (ticket/06-eval-harness):**

- 위치: 레포 루트의 `evaluation/`(별도 uv 프로젝트 `toolcall-eval`). 스펙은 `eval/`이지만 에이전트 sandbox가 셸 명령에 `eval` 경로 조각이 있으면 거부해서 이름을 바꿨다. `compression`(toolcall_slm)을 editable path 의존성으로 받아 `parse_tool_calls`·`render_prompt`를 그대로 쓴다(새 파서 없음).
- 채점기 `scoring.score_output`: 호출은 multiset 비교(순서 무시), 인자 키 순서 무시, 모든 깊이의 문자열 `strip()`. 날짜·대소문자·내부 공백은 정규화하지 않는다. 정답 `[]`(텍스트 답) 행은 호출이 0개일 때만 정답.
- BFCL: `bfcl-eval==2026.3.23`(BFCL v4 데이터)의 공식 `ast_checker`로 채점. simple = `simple_python` 400개, multiple = 200개. BFCL 함수 문서(공식 언어 힌트 추가)를 우리 Qwen3 렌더러로 tool 목록에 넣어 렌더링한다(날짜 system 줄·빈 think 블록 포함). 그래서 리더보드 수치와 직접 비교할 수는 없다.
- fake-quant: `toolcall_eval.model.FAKE_QUANT`에 스킴을 등록하면 `--fake-quant <name>`으로 적용된다. 실제 스킴은 ticket 10.
- 테스트: `cd evaluation && CUDA_VISIBLE_DEVICES="" uv run pytest -q` → 30 passed(가짜 모델 4개 평가셋 100%, 실패 유형·정규화, 결과 분해, tiny Qwen3 CLI end-to-end).
- 원본 모델(Qwen/Qwen3-4B @ 1cfa9a7, greedy, HF generate bf16, A6000 1장) 결과 `evaluation/results/base/`:
  - Mobile Actions eval: 823/961 = **85.6%** (255 s)
  - 데모 테스트셋: 68/102 = **66.7%** (32 s)
  - BFCL simple_python: 378/400 = **94.5%** (42 s)
  - BFCL multiple: 187/200 = **93.5%** (43 s)
- CLI 사용법, 결과 파일 스키마, 실행 시간은 공유 노트 `notes/06-eval.md` 참고.
