# 20: 1차 시도 아카이브 + 평가 하네스에서 Mobile Actions·BFCL 제거

**What to build:** ADR-0005에 따라 1차 시도의 결과와 모델을 아카이브하고, 평가 하네스와 데이터 준비에서 Mobile Actions와 BFCL 경로를 걷어낸다. 아무것도 지우지 않고 옮기기만 한다.

**Blocked by:** —

**Status:** ready-for-agent

- [ ] `evaluation/results/` 아래의 기존 결과 전부(변형 디렉터리, `adr-0004/`, `size_vs_accuracy.csv`)를 `evaluation/results/archive/adr-0003/`으로 옮겼다. `README.md`에 이것이 1차 시도라는 점과 옮긴 경로를 적었다.
- [ ] `~/models/term-project/`의 1차 체크포인트와 `.litertlm`을 `~/models/term-project/archive/adr-0003/`으로 옮겼고, `compression/runs/`의 1차 기록(`*.train_record.json`, `*.prune_report.json`, `*.gpu.csv`, `*.export_record.json`, `device/`)도 `compression/runs/archive/adr-0003/`으로 옮겼다.
- [ ] 평가 하네스에서 `mobile_actions`, `bfcl_simple`, `bfcl_multiple` 평가셋과 관련 렌더링·채점 코드, 테스트를 지웠다. 남는 평가셋은 `demo_test` 하나다.
- [ ] 학습 데이터 준비에서 Mobile Actions를 읽는 경로를 지웠다. 학습 데이터는 합성 데이터만으로 만든다(21).
- [ ] 테스트가 모두 통과한다.
- [ ] 14(사용자 담당)에 영향을 주는 경로와 형식 변화를 Comments에 정리했다.
