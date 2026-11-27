# 평가 결과

## 프롬프트 계약 교체 이전(도구 10개) 결과

이 디렉터리에 지금 있는 `mobile_actions.json`과 `demo_test.json`(그리고 각 `.predictions.jsonl`)은 모두 **프롬프트 계약 교체 이전(도구 10개) 결과**다. 프롬프트에 Mobile Actions 함수 7개와 ChatApp 함수 3개를 넣고 측정했다.

ticket 15(ADR-0004) 이후로는 다음처럼 바뀐다.
- `mobile_actions`: 프롬프트에 계약 대신 행마다 데이터셋 자체의 도구 목록(`tools`)을 넣고, 그 도구 목록으로 파싱하고 채점한다.
- `demo_test`: 계약이 CalendarApp/TodoApp/ChatApp 함수 12개로 바뀌었다. 데모 테스트셋은 ticket 18에서 새로 만든다.

따라서 이전 수치는 같은 조건에서 다시 측정하지 않으면 새 수치와 바로 비교할 수 없다. 결과 파일의 `data_sha256`으로 구분할 수 있다.

| 평가셋 | 교체 이전 `data_sha256` | 교체 이후 |
|---|---|---|
| `mobile_actions` | `e6a3b4aa0a631c4b29d3426a653e9a586386e9248fb80aa39b48c43c2895ee47` | `d54c779bd7c8d64e1948672f6b92bfb73824fdd82f7729888dcbf629f3c1eb69` |
| `demo_test` | `7045b9e3419e3170259f7e3b0616ee2aa2af8c278543b84d6df20a4de4cac8a0` | `bdf1bafa348407305855bb56fa706ce28f7af506b873def43d80a7ef0846743f` (ticket 18, 112행) |

`bfcl_simple`과 `bfcl_multiple`은 원래 BFCL 자체의 도구 목록을 써서 계약 교체의 영향을 받지 않는다. `size_vs_accuracy.csv`의 Mobile Actions와 데모 테스트셋 열도 교체 이전 결과다.

## 프롬프트 계약 교체 이후 결과 (`adr-0004/`)

ticket 18부터 교체 이후 조건의 결과는 `adr-0004/<variant>/<eval_set>.json`에 둔다. 위의 교체 이전 결과 파일을 덮어쓰지 않기 위해서다.
- `adr-0004/r3-qat-int4/demo_test.json`: 새 데모 테스트셋(112행). `per_category`(single, multi_turn, cross_app)와 `per_subset.new_functions`(최종 모델이 학습하지 않은 CalendarApp/TodoApp 함수 8개 중 하나라도 정답에 있는 행)가 추가됐다.
- `adr-0004/r3-qat-int4/mobile_actions.json`: 행마다 데이터셋 자체의 도구 목록으로 렌더링한 Mobile Actions eval.
