# 원본 모델은 Qwen3-4B, KD teacher는 튜닝된 원본

원본 모델로 Qwen3-4B를 쓴다. LiteRT-LM에 Qwen3 전용 tool call 처리기와 공식 4B 변환본이 있고, 약 2B까지 줄여도 "큰 모델을 경량화했다"는 이야기가 성립하기 때문이다. Knowledge distillation의 teacher는 원본 그대로가 아니라 학습 데이터로 SFT한 튜닝된 원본이다. 원본은 우리 함수 형식을 모르기 때문이다.

## Considered Options

- Gemma3-1B → 약 300M: FunctionGemma 270M과 직접 비교할 수 있지만 원본이 작아 경량화의 의미가 약하다.
- Qwen3-8B: 6일 안에 SFT와 3번의 pruning 라운드를 끝내기에 무겁다.

## Consequences

pruning으로 모양을 바꾼 Qwen3가 LiteRT-LM으로 변환되는지는 공식 사례가 없다. 그래서 첫 작업에서 처음부터 끝까지 이어지는 경로(pruned Qwen3 → `.litertlm` → S24 Ultra → AppFunction 호출)를 검증하고, 실패하면 이 결정을 다시 연다.
