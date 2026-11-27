# 23: Pruning 라운드 1~3 + KD + QAT, int4 export와 라운드별 평가

**What to build:** 22의 튜닝된 원본을 teacher로 Pruning 라운드 3번을 돌린다(ADR-0005). 각 라운드는 08·09와 같은 방식(현재 모델에서 MLP 채널·레이어 중요도를 다시 계산, 균일한 모양 유지)으로 자르고 KD한다. 마지막 KD에는 10과 같은 int4 block32 fake-quant QAT를 넣는다.

| 라운드 | 레이어 | MLP 폭 | 크기 | KD |
|---|---|---|---|---|
| r1 | 36 → 30 | 9728 → 7168 | 약 2.83B | 1 epoch |
| r2 | 30 → 25 | 7168 → 4864 | 약 1.98B | 1 epoch |
| r3 | 25 → 20 | 4864 → 3072 | 약 1.39B | 2 epoch, QAT |

**Blocked by:** 22

**Status:** ready-for-agent

- [ ] r1~r3의 pruned·KD 변형과 r3-qat이 이름 붙은 변형으로 저장되어 있고, 파라미터 수와 모양, 걸린 시간, GPU 사용량이 기록되어 있다.
- [ ] 모든 변형의 데모 테스트셋 정확 일치(전체, 새 함수 예시)가 기록되어 있고, 새 `size_vs_accuracy.csv`가 있다.
- [ ] r3-qat가 `litert-torch export_hf` int4 block32로 `.litertlm`으로 변환되고, 그 PC fake-quant 결과가 기록되어 있다. 20레이어 모델이 변환되지 않으면 Comments에 원인을 적는다.
