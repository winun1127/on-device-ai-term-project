# 20: 1차 시도 아카이브 + 평가 하네스에서 Mobile Actions·BFCL 제거

**What to build:** ADR-0005에 따라 1차 시도의 결과와 모델을 아카이브하고, 평가 하네스와 데이터 준비에서 Mobile Actions와 BFCL 경로를 걷어낸다. 아무것도 지우지 않고 옮기기만 한다.

**Blocked by:** —

**Status:** ready-for-agent

- [x] `evaluation/results/` 아래의 기존 결과 전부(변형 디렉터리, `adr-0004/`, `size_vs_accuracy.csv`)를 `evaluation/results/archive/adr-0003/`으로 옮겼다. `README.md`에 이것이 1차 시도라는 점과 옮긴 경로를 적었다.
- [x] `~/models/term-project/`의 1차 체크포인트와 `.litertlm`을 `~/models/term-project/archive/adr-0003/`으로 옮겼고, `compression/runs/`의 1차 기록(`*.train_record.json`, `*.prune_report.json`, `*.gpu.csv`, `*.export_record.json`, `device/`)도 `compression/runs/archive/adr-0003/`으로 옮겼다.
- [x] 평가 하네스에서 `mobile_actions`, `bfcl_simple`, `bfcl_multiple` 평가셋과 관련 렌더링·채점 코드, 테스트를 지웠다. 남는 평가셋은 `demo_test` 하나다.
- [x] 학습 데이터 준비에서 Mobile Actions를 읽는 경로를 지웠다. 학습 데이터는 합성 데이터만으로 만든다(21).
- [x] 테스트가 모두 통과한다.
- [x] 14(사용자 담당)에 영향을 주는 경로와 형식 변화를 Comments에 정리했다.

## Comments

**결과 (ticket/20-archive-attempt-1)**

- 아카이브(지운 파일 없음, 옮기기만 함):
  - `evaluation/results/*` → `evaluation/results/archive/adr-0003/`(변형 디렉터리 14개, `adr-0004/`, `size_vs_accuracy.csv`, 이전 `README.md`). 새 `evaluation/results/README.md`에 1차 시도라는 점과 옮긴 경로 표를 적었다.
  - `compression/runs/*`(`*.train_record.json`, `*.prune_report.json`, `*.gpu.csv`, `*.export_record.json`, `device/`) → `compression/runs/archive/adr-0003/`.
  - `~/models/term-project/` → `~/models/term-project/archive/adr-0003/`: `tuned-base`, `tuned-base-int4`, `r{1,2,3}-{pruned,kd}`, `r3-qat`, `export-r3-{kd-int4,kd-int8,qat-int4}`, `dryrun/`와 이들의 로그(`*.log`, `*.eval*.log`, `*.gpu.csv`, `eval-tb-*.log`).
  - `~/models/term-project/`에 그대로 둔 것: ticket 01 스파이크 산출물(`qwen3-4b-trunc-l{27,33}-*`, `export-l{27,33}-*`, `device-runs/`, `Qwen3_1.7B.litertlm`), `tools/`, `dl.log`(Qwen3-4B 다운로드 경로). 1차 시도의 변형이 아니고, `tools/`와 `Qwen3_1.7B.litertlm`은 스크립트 기본 경로가 가리킨다.
- 평가 하네스: `eval_sets.py`에서 `mobile_actions`, `bfcl_simple`, `bfcl_multiple`과 `BfclExample`·BFCL 로딩·채점을 지웠다. `EVAL_SETS == ["demo_test"]`. 의존성 `bfcl-eval`, `soundfile`도 `pyproject.toml`과 `uv.lock`에서 뺐다(다른 패키지 버전은 그대로). `device.py`는 이제 `demo_test`를 기기에서 돌린다. `size_table.py`의 정확도 열은 `demo_test` 하나다.
- 학습 데이터 준비: `scripts/convert_mobile_actions.py`, `src/toolcall_slm/mobile_actions.py`, `tests/test_mobile_actions.py`를 지웠다. `data/mobile_actions/stats.json`과 `data/final/stats.json`(1차 학습 데이터 기록)은 커밋된 기록으로 그대로 두었다. 새 학습 데이터는 21에서 만든다.
- 리뷰 후 정리: `device.py`의 `--limit` 기본값을 100(Mobile Actions용)에서 전체로 바꿨다. `docs/demo.md`의 최종 모델 경로를 아카이브 경로로, 기기 eval 절을 `demo_test`로 고쳤다.
- 그대로 둔 것(다음 티켓 몫): `notebooks/01_datasets.ipynb`는 지운 `convert_mobile_actions.py`와 `data/mobile_actions/`를 쓴다. git 밖의 `compression/data/mobile_actions/*.jsonl`은 디스크에 남아 있다. `prune.py` 예시의 `--calib-data data/final/train.jsonl`과 `synthetic.py`의 `NEW_FUNCTIONS` 주석은 21에서 바뀐다. `android/`의 DemoApp Mobile Actions 함수는 앱 쪽이라 이 티켓 범위 밖이다.
- 테스트: evaluation 36 passed, compression 79 passed.

**14(사용자 담당)에 영향을 주는 경로와 형식 변화**

- 경로:
  - `evaluation/results/size_vs_accuracy.csv` → `evaluation/results/archive/adr-0003/size_vs_accuracy.csv`. `evaluation/results/<variant>/…`, `adr-0004/…`도 같은 아카이브 아래로 옮겼다.
  - `compression/runs/*.json`, `compression/runs/device/*.json` → `compression/runs/archive/adr-0003/…`. ticket/14-report 브랜치의 `report/src/toolcall_report/build.py` 기본 입력 경로와 `notebooks/02_training.ipynb`, `03_evaluation.ipynb`, `04_device.ipynb`의 경로가 이제 빈 디렉터리를 가리킨다. 노트북은 메인 작업 트리에 커밋 안 된 수정이 있어 건드리지 않았다.
  - 최종 모델 파일: `~/models/term-project/export-r3-qat-int4/model.litertlm` → `~/models/term-project/archive/adr-0003/export-r3-qat-int4/model.litertlm`.
- 형식:
  - 앞으로 나오는 결과는 변형마다 `demo_test.json`(+ `.predictions.jsonl`) 하나다. `mobile_actions`, `bfcl_simple`, `bfcl_multiple` 결과는 새로 생기지 않는다.
  - 새 `size_vs_accuracy.csv` 열: `variant, round, stage, num_layers, mlp_width, params, params_ratio, demo_test, quant, litertlm_bytes`(`mobile_actions`, `bfcl_simple`, `bfcl_multiple` 열이 빠짐).
  - 결과 JSON에서 `bfcl_category`와 `versions.bfcl_eval`이 없어지고, `data_sha256`은 항상 있다.
  - 기기 정확도 결과: `<variant>-device-<backend>/mobile_actions.json` → `<variant>-device-<backend>/demo_test.json`. `--limit` 기본값은 이제 전체 행이다.
  - `notebooks/01_datasets.ipynb`도 Mobile Actions 데이터를 읽는다(위 02~04와 함께 갱신 필요).
  - 보고서의 "세 평가셋 정확도"와 Mobile Actions 출처 표기는 ADR-0005 기준으로 다시 정해야 한다(1차 수치는 아카이브에 "1차 시도"로만 남는다).
