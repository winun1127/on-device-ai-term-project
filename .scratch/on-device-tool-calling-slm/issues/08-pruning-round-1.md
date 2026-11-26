# 08: Pruning 라운드 1 (pruning CLI + KD CLI)

**What to build:** 파이프라인 단계 CLI 형태의 pruning CLI와 KD CLI를 만들고 첫 Pruning 라운드를 실행한다.
- **pruning CLI**: 현재 모델에서 중요도를 다시 계산한다. MLP 채널은 보정용 샘플에 대한 활성값 크기로, 레이어는 입력과 출력 hidden state의 1 − cos로 매긴다. 목표 MLP 폭과 레이어 수로 줄이되 레이어마다 같은 폭을 남기고, 표준 Qwen3 config로 저장한다.
- **KD CLI**: teacher는 튜닝된 원본이고 학습 중에 바로 추론한다. 손실은 응답 토큰에 대한 0.5·KL(T=1) + 0.5·CE이고, 전체 파라미터를 1 epoch 학습한다.
- **실행**: 튜닝된 원본을 MLP 폭 8128, 레이어 33으로 pruning한 뒤 KD한다. pruned 직후와 KD 후의 두 변형을 평가한다.

**Blocked by:** 07

**Status:** ready-for-agent

- [ ] pytest: 아주 작은 랜덤 Qwen3를 pruning CLI에 넣으면 출력 config의 MLP 폭과 레이어 수가 지정값과 같고, 파라미터 수가 기대값과 일치하고, transformers로 로드되어 forward가 돈다.
- [ ] pytest: 아주 작은 teacher와 student로 KD CLI를 몇 스텝 돌리면 손실이 준다.
- [ ] 1라운드 pruned 변형과 KD 후 변형이 저장되어 있고, 파라미터 수와 모양이 기록되어 있다.
- [ ] 두 변형의 세 평가셋 결과가 저장되어 있다.
- [ ] 제거된 레이어 번호와 중요도 값이 기록되어 있다(보고서용).
