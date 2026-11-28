# 기기 런타임은 LiteRT-LM, 양자화는 변환기 recipe에 맞춘 QAT로 한다

최종 모델은 S24 Ultra에서 LiteRT-LM(`.litertlm`)으로 실행한다. LiteRT-LM 변환기(`litert-torch export_hf`)는 GPTQ/AWQ처럼 미리 양자화된 체크포인트를 받지 않고, 변환 시 recipe(int8, int4 block32 등)로만 양자화한다. 그래서 우리가 직접 적용하는 양자화 기법은 변환기의 int4 block32 형식에 맞춘 QAT(fake-quant)로 하고, 실제 반올림은 변환기에 맡긴다. 또 레이어마다 폭이 다른 non-uniform pruning은 커스텀 모델 클래스가 필요하므로, pruning은 레이어 간 균일한 모양을 유지한다.

## Considered Options

- llama.cpp(GGUF): 미리 양자화한 가중치와 커스텀 모양을 다루기 쉽지만, 사용자 결정으로 LiteRT-LM을 택했다.
- GPTQ/AWQ 모델은 PC에서만 평가하고 기기에는 recipe 양자화본을 올리는 방식: 보고서 수치와 기기 모델이 달라져서 기각했다.

## 메모 (2026-11-28): QAT 대신 변환기 int4 PTQ

ADR-0005 시도에서는 양자화를 QAT로 하지 않고 변환기 recipe(`dynamic_wi4b32_afp32`)의 PTQ로 한다(사용자 결정). 이 ADR의 런타임(LiteRT-LM)과 균일 pruning 결정은 그대로다.

- 변환기 int4 PTQ의 손실이 작다. r2-kd는 bf16 90.5%, int4 89.6%다(데모 테스트셋 1015행).
- QAT는 오히려 손해였다. r2-qat-int4는 85.9%다. r2-kd-int4와 행 단위로 비교하면 87행 대 50행이다(McNemar p ≈ 0.002). r3에서도 r3-kd 80.8%, r3-qat 79.9%로 이득이 없었다.
- 최종 모델은 `r2-kd-int4`다(ticket 24). 기기에는 같은 recipe에 prefill 128/512/1024, cache 2048로 export한 `r2-kd-int4-p1024-c2048`을 올린다. 기본값(prefill 128, cache 4096)보다 TTFT가 절반 가까이 짧고 RSS는 330 MB 작으며, 기기 정확도는 같다. QAT 변형과 결과는 `archive/adr-0005-qat/`에 있다(`evaluation/results/README.md`). r2-kd에서 이어 하던 QAT 학습(`r2-kd-qat`)은 201/317 스텝에서 중지했고, 로그만 같은 아카이브에 있다.
- fake-quant 코드(`fake_quant.py`, KD `--qat`, 평가 `--fake-quant`)는 남긴다. PC에서 int4 정확도를 재는 데 계속 쓴다.
