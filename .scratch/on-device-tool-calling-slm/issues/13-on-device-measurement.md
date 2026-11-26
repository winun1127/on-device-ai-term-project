# 13: 기기 측정 (최종 모델 vs 튜닝된 원본, CPU/GPU)

**What to build:** 튜닝된 원본을 `.litertlm`(int4)으로 변환한다. 최종 모델과 튜닝된 원본을 S24 Ultra의 CPU와 GPU 백엔드에서 각각 측정한다. 측정은 데모 함수 10개가 들어간 실제 데모 프롬프트로 10회 반복하고 중앙값을 쓴다. 지표는 TTFT, prefill 속도, decode 속도, 최대 메모리, 파일 크기다. 결과는 PC에 파일로 저장한다.

**Blocked by:** 07, 10

**Status:** ready-for-agent

- [ ] 튜닝된 원본이 `.litertlm`으로 변환되어 기기에서 실행된다.
- [ ] 측정 스크립트가 무선 adb로 측정을 실행하고 결과를 PC에 파일로 가져온다.
- [ ] 2개 모델 × 2개 백엔드에 대해 TTFT, prefill tokens/s, decode tokens/s, 최대 메모리, 파일 크기의 10회 중앙값이 저장되어 있다.
- [ ] 측정 조건(프롬프트 길이, 출력 길이, 온도, 기기 상태)이 기록되어 있다.
- [ ] 10의 int8, int4, int4+QAT 중 기기에 올릴 수 있는 것들의 파일 크기와 decode 속도도 측정했다.
