# 19: 새 데모 함수로 다시 학습 (조건부)

**What to build:** 18의 판정에서 기준에 미달하면, 새 계약으로 합성 학습 데이터를 만들어 최종 모델을 다시 학습한다. 방식은 18의 실패 유형을 보고 정한다. 후보는 다음과 같다.
- 최종 모델(`r3-qat`)에 LoRA SFT를 붙이고 QAT int4로 다시 export
- 튜닝된 원본부터 파이프라인을 다시 돌리기

full SFT 대신 LoRA를 우선 검토한다. Mobile Actions 데이터를 섞을지(데이터셋 자체 도구로 렌더링)도 이때 정한다.

**Blocked by:** 18

**Status:** needs-triage

- [ ] (18 판정 후 채운다)

## Comments
