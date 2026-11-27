# 21: 템플릿 확장, 합성 학습 데이터 약 1만 행 + 템플릿을 나눈 데모 테스트셋 약 300행

**What to build:** `synthetic.py`의 템플릿을 동작마다 8~10개로 직접 늘린다. 이것으로 데모 함수 12개만 쓰는 합성 학습 데이터 약 1만 행과 데모 테스트셋 약 300행을 만든다(ADR-0005). 데모 테스트셋은 학습 데이터와 지시 템플릿과 이름·제목 값이 겹치지 않게 나눈다. 테스트가 처음 보는 표현을 재게 하기 위해서다.

지켜야 할 점:
- 동작마다 템플릿 일부와 값(사람 이름, 일정·할 일 제목 등) 일부를 테스트 전용으로 남긴다.
- 학습 데이터와 데모 테스트셋의 시드가 다르다.
- 일정과 할 일 경계를 직접 다루는 예시를 넣는다. 지시에 "일정"/"할 일"이 명시된 경우와, 시각 유무로 갈리는 경우다(GLOSSARY의 일정·할 일 정의를 따른다).
- 데모 테스트셋 구성(한 번 호출, 여러 턴, 크로스앱)과 18의 규칙(도구 결과 형식, PendingIntent 뒤 멈춤, 애매한 지시 제외)을 그대로 따른다.

**Blocked by:** 20

**Status:** ready-for-agent

- [x] 같은 시드로 다시 생성하면 두 파일 모두 sha256까지 같고, 모든 예시가 렌더러와 파서로 round-trip된다.
- [x] 학습 데이터와 데모 테스트셋 사이에 겹치는 템플릿과 값이 없음을 검사하는 테스트가 있다.
- [x] 함수별, 종류별 행 수와 "새 함수 8개 중 하나라도 정답에 있는 행" 수를 두 split 모두 `stats.json`에 기록했다.
- [x] 학습 데이터가 Qwen3 chat 템플릿으로 SFT에 바로 쓸 수 있는 형식이다.

## Comments

**결과**

- `synthetic.py`: 템플릿·값 목록을 모두 `{"train": [...], "demo_test": [...]}`로 나눴다. 동작마다 템플릿이 8~10개이고 그중 2~3개가 테스트 전용이다(메시지 보내기는 quoted 10개 + "that" 8개). 사람 이름(이름·성), 그룹 이름, 일정·할 일 제목, rename에 쓰는 새 제목, 메시지 본문도 나눴다. 사용자 결정에 따라 골든 예시 값(Meeting with Mina, Dentist, Buy milk, Pay rent, Call the plumber)과 ChatApp 실제 연락처·그룹(Alice Smith 등, Work Friends, Family)은 **테스트 전용**이다. 학습 데이터에는 이 값이 없다.
- 일정·할 일 경계: `boundary_explicit`(지시에 calendar/to-do가 명시되어 제목 성격과 반대로 감: 할 일 같은 제목의 일정, 일정 같은 제목의 할 일)와 `boundary_time`(calendar/to-do가 없는 중립 표현에서 시각이 있으면 일정, 날짜만 있으면 할 일)을 single 종류로 추가했다. 명시어와 시각이 충돌하는 지시는 넣지 않았다.
- `scripts/make_synthetic_data.py --train-seed 1 --test-seed 0`: 두 시드가 같으면 거부한다. `data/synthetic/train.jsonl` 10150행(5880 시나리오, sha256 `fd50f4a9…9687`)과 `demo_test.jsonl` 290행(168 시나리오, sha256 `f90471f6…6d93`)을 만든다. 두 번 생성해 두 파일 sha256이 같았고, 모든 행이 렌더러·파서로 round-trip했다.
- `stats.json`은 이제 `{contract_tool_names, new_functions, train: {...}, demo_test: {...}}` 구조다. split마다 함수별·종류별·카테고리별 행 수, `rows_with_new_functions`(train 6676, demo_test 190), `max_tokens`(Qwen3-4B 토크나이저, train 1981, demo_test 1968)를 기록한다. 2048(`TrainConfig.max_seq_len`)을 넘는 행이 있으면 스크립트가 실패한다.
- demo_test 구성: single 82행, multi_turn 128행, cross_app 80행.
- SFT 형식: 행의 `prompt + completion`이 HF Qwen3-4B `apply_chat_template(..., enable_thinking=False)`와 바이트까지 같음을 테스트로 확인한다(로컬 캐시에 토크나이저가 없으면 skip).
- 겹침 검사 테스트: (1) 템플릿·값 목록마다 두 split이 공유하는 항목이 없다. (2) 한 split의 모든 지시가 다른 split의 어떤 템플릿 regex와도 fullmatch되지 않는다. 이 검사가 학습 템플릿 `Reschedule {ref} {day} to {time}`과 테스트 템플릿 "Reschedule the task for … to …"의 근접 중복을 잡아서 테스트 템플릿을 바꿨다. (3) 한 split의 이름·제목·본문이 다른 split 행의 텍스트(메시지, 도구 결과, completion)에 단어 단위로 나오지 않는다.
- 테스트: compression 103 passed(Qwen3 템플릿 비교 포함), evaluation 36 passed.
- 그대로 둔 것: 크로스앱에서 지시 속 두 동작의 순서와 상관없이 정답 호출 순서가 고정된 점(18과 같음). 데모 테스트셋 행 id가 `demo-000-0`에서 `demo-0000-0`으로 바뀌었다.

**14(사용자 담당)에 영향을 주는 변화**

- `compression/data/synthetic/stats.json` 구조가 split별로 바뀌었다(위 참고). 데모 테스트셋이 112행에서 290행으로 바뀌어 `data_sha256`이 달라졌다. 1차 시도 결과와 행 단위로 비교할 수 없다.
