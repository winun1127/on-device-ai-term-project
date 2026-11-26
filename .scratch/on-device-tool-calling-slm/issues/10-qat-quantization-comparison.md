# 10: QAT + 양자화 비교 변환

**What to build:** ADR-0001에 따라 변환기의 int4 block32 가중치 양자화를 흉내 내는 fake-quant(straight-through estimator)를 KD CLI의 옵션으로 추가한다. 이 옵션을 켜고 3라운드 KD를 다시 실행해 QAT 변형을 만든다. 블록 크기와 대칭 여부 등은 변환기 recipe와 일치시킨다. 그다음 세 가지 `.litertlm`을 만든다.
- 3라운드 KD 변형을 int8로
- 같은 변형을 int4로
- QAT 변형을 int4로

PC 평가 하네스에 fake-quant 평가 옵션을 추가해 양자화 변형을 평가하고, 최종 모델을 확정한다.

**Blocked by:** 01, 09

**Status:** ready-for-agent

- [ ] pytest: fake-quant가 변환기 int4 block32와 같은 값으로 반올림한다. 같은 가중치를 변환기 쪽 양자화 결과와 비교하거나, 공개된 recipe 정의와 비교한다.
- [ ] pytest: QAT 옵션을 켠 KD가 아주 작은 모델에서 돌고, 저장된 체크포인트는 fp/bf16이다.
- [ ] QAT 변형이 저장되어 있고, 세 가지 `.litertlm` 파일이 만들어져 있다(변환 버전과 recipe 기록).
- [ ] int8, int4, int4+QAT 세 가지의 PC 평가 결과(세 평가셋)가 저장되어 있다.
- [ ] 최종 모델(어느 변형과 recipe인지)과 선택 이유가 기록되어 있다.
