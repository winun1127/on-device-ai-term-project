# 13: 기기 측정 (최종 모델 vs 튜닝된 원본, CPU/GPU)

**What to build:** 튜닝된 원본을 `.litertlm`(int4)으로 변환한다. 최종 모델과 튜닝된 원본을 S24 Ultra의 CPU와 GPU 백엔드에서 각각 측정한다. 측정은 데모 함수 10개가 들어간 실제 데모 프롬프트로 10회 반복하고 중앙값을 쓴다. 지표는 TTFT, prefill 속도, decode 속도, 최대 메모리, 파일 크기다. 결과는 PC에 파일로 저장한다.

**Blocked by:** 22, 24

**Status:** ready-for-agent

- [x] 튜닝된 원본이 `.litertlm`으로 변환되어 기기에서 실행된다.
- [x] 측정 스크립트가 무선 adb로 측정을 실행하고 결과를 PC에 파일로 가져온다.
- [x] 2개 모델 × 2개 백엔드에 대해 TTFT, prefill tokens/s, decode tokens/s, 최대 메모리, 파일 크기의 10회 중앙값이 저장되어 있다.
- [x] 측정 조건(프롬프트 길이, 출력 길이, 온도, 기기 상태)이 기록되어 있다.
- [x] 10의 int8, int4, int4+QAT 중 기기에 올릴 수 있는 것들의 파일 크기와 decode 속도도 측정했다.

- [ ] (ADR-0005) 새 튜닝된 원본(22)과 새 최종 모델(24)로, 데모 함수 12개가 들어간 현재 데모 프롬프트에서 위 측정을 다시 했다. 1차 측정은 `compression/runs/archive/adr-0003/device/`에 있다.

## Comments

- 2026-11-27 (agent): All 8 configurations were measured on the S24 Ultra: tuned-base-int4, r3-qat-int4 (final), r3-kd-int4 and r3-kd-int8, each on CPU and GPU, 10 runs each, medians. Results are in `compression/runs/device/` (`summary.md`, `<name>.<backend>.json`, `logs/`). Each configuration started after cool-down (battery <= 33 C, thermal 0) with the demo agent app stopped. The hot phase A tuned-base records are in `runs/device/phase-a-hot/` and are not used. Compared with tuned-base, the final model is 1.91x smaller (1190 vs 2270 MB). On CPU: TTFT 33.4 vs 54.2 s, decode 9.3 vs 6.1 tok/s. On GPU: TTFT 11.8 vs 25.5 s, decode 11.8 vs 6.9 tok/s. Peak RAM on GPU is process RSS only and does not include GPU memory.
