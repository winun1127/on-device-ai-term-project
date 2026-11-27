# 평가 결과

결과 파일은 `<variant>/demo_test.json`(요약)과 `<variant>/demo_test.predictions.jsonl`(예시별 출력)이다. ADR-0005부터 평가셋은 데모 테스트셋(`demo_test`) 하나다.

## 1차 시도 아카이브 (`archive/adr-0003/`)

ADR-0003 학습 데이터(Mobile Actions + 합성 데이터)로 만든 튜닝된 원본과 그 변형 전부의 결과다. ADR-0005에 따라 아카이브했고, 새 변형과 비교하지 않는다. 아무것도 지우지 않고 아래처럼 옮기기만 했다(ticket 20).

| 무엇 | 이전 경로 | 아카이브 경로 |
|---|---|---|
| 평가 결과(변형 디렉터리, `adr-0004/`, `size_vs_accuracy.csv`) | `evaluation/results/` | `evaluation/results/archive/adr-0003/` |
| 이전 README(계약 교체 전후 `data_sha256` 표) | `evaluation/results/README.md` | `evaluation/results/archive/adr-0003/README.md` |
| 학습·pruning·export 기록, 기기 측정(`device/`) | `compression/runs/` | `compression/runs/archive/adr-0003/` |
| 체크포인트, `.litertlm`, 실행 로그(git 밖) | `~/models/term-project/` | `~/models/term-project/archive/adr-0003/` |

아카이브 안의 `mobile_actions`, `bfcl_simple`, `bfcl_multiple` 결과는 지금의 평가 하네스로는 다시 만들 수 없다(ticket 20에서 지웠다). 다시 만들려면 ticket 20 이전 커밋의 하네스를 쓴다.
