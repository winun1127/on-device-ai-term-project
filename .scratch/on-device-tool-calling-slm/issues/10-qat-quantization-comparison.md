# 10: QAT + 양자화 비교 변환

**What to build:** ADR-0001에 따라 변환기의 int4 block32 가중치 양자화를 흉내 내는 fake-quant(straight-through estimator)를 KD CLI의 옵션으로 추가한다. 이 옵션을 켜고 3라운드 KD를 다시 실행해 QAT 변형을 만든다. 블록 크기와 대칭 여부 등은 변환기 recipe와 일치시킨다. 그다음 세 가지 `.litertlm`을 만든다.
- 3라운드 KD 변형을 int8로
- 같은 변형을 int4로
- QAT 변형을 int4로

PC 평가 하네스에 fake-quant 평가 옵션을 추가해 양자화 변형을 평가하고, 최종 모델을 확정한다.

**Blocked by:** 01, 09

**Status:** ready-for-agent

- [x] pytest: fake-quant가 변환기 int4 block32와 같은 값으로 반올림한다. 같은 가중치를 변환기 쪽 양자화 결과와 비교하거나, 공개된 recipe 정의와 비교한다.
- [x] pytest: QAT 옵션을 켠 KD가 아주 작은 모델에서 돌고, 저장된 체크포인트는 fp/bf16이다.
- [x] QAT 변형이 저장되어 있고, 세 가지 `.litertlm` 파일이 만들어져 있다(변환 버전과 recipe 기록).
- [x] int8, int4, int4+QAT 세 가지의 PC 평가 결과(세 평가셋)가 저장되어 있다.
- [x] 최종 모델(어느 변형과 recipe인지)과 선택 이유가 기록되어 있다.

## Comments

- 2026-11-27 (Phase A, c33b329): `compression/src/toolcall_slm/fake_quant.py`가 ai-edge-quantizer 0.10.1의 `dynamic_wi8_afp32`(int8, 대칭, 출력 채널별, [-127, 127])와 `dynamic_wi4b32_afp32`(int4, 대칭, 입력 차원 32 블록, [-8, 7], scale bf16→fp16)를 비트 단위로 똑같이 재현한다(라이브러리와 작은 .tflite 내보내기 결과로 확인, `tests/test_fake_quant.py`). KD `--qat <recipe>`(STE), 평가 `--fake-quant <recipe>`.
- 2026-11-27 (Phase B, 스크립트 `notes/10-run-qat.sh`, 10:59–11:36 KST):
  - FSDP + QAT 스모크: 작은 Qwen3로 GPU 4장 torchrun, `--qat` 유무 둘 다 정상, 저장 가중치 bf16이고 미리 반올림되지 않음.
  - QAT 변형 `~/models/term-project/r3-qat`: r3-pruned에서 3라운드와 같은 KD 설정 + `--qat dynamic_wi4b32_afp32`. 300 스텝 1,883 s, GPU당 최대 22.0/25.7 GiB. 체크포인트 텐서 전부 BF16. 기록 `compression/runs/r3-qat.train_record.json`, `r3-qat.gpu.csv`.
  - 변환(CPU, 하나씩, litert-torch 0.10.0 / litert-lm-builder 0.18.1 / ai-edge-quantizer 0.10.1 / ai-edge-litert 2.3.0 / litert-converter 0.5.0): r3-kd int8 5m36s 2.13 GB, r3-kd int4 6m10s 1.19 GB, r3-qat int4 5m45s 1.19 GB, 최대 RSS 모두 28.5 GiB. 기록 `compression/runs/<name>.export_record.json`(새 파일 종류, recipe·명령·버전·크기·sha256·시간·RAM).
  - PC 평가(fake-quant, 네 평가셋, `evaluation/results/{r3-kd-int8,r3-kd-int4,r3-qat-int4,r3-qat}/`), Mobile Actions / demo_test / bfcl_simple / bfcl_multiple:
    - r3-kd bf16: 91.7 / 100 / 12.8 / 9.0%
    - r3-kd int8: 91.6 / 100 / 12.8 / 9.5%
    - r3-kd int4: 91.8 / 100 / 11.2 / 7.0%
    - r3-qat bf16: 92.4 / 100 / 14.5 / 12.0%
    - **r3-qat int4: 92.5 / 100 / 14.8 / 11.5%**
  - **최종 모델: r3-qat + `dynamic_wi4b32_afp32`, `~/models/term-project/export-r3-qat-int4/model.litertlm`(1,190,447,104 B).** 이유: 세 변환본 중 모든 평가셋에서 최고이거나 동률이고, int8보다 1.79배 작다. 다만 int4 손실 자체가 거의 없어서 QAT의 이득(Mobile Actions +0.7 pt, 불일치 행 15 대 8, McNemar p ≈ 0.2)은 유의하지 않다. 나빠지는 곳은 없다.
  - BFCL 회귀(사용자 승인, 기록만): 여전히 낮다. r3-qat-int4 bfcl_simple 오답 341개 중 117개가 parse 오류.
  - size-vs-accuracy 표에 `r3-qat`과 변환본 3개 행을 추가하고, 끝에 `quant`, `litertlm_bytes` 열을 붙였다.
  - 노트: `notes/10-qat.md`(티켓 12/13용 경로와 결과).
