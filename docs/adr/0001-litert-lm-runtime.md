# 기기 런타임은 LiteRT-LM, 양자화는 변환기 recipe에 맞춘 QAT로 한다

최종 모델은 S24 Ultra에서 LiteRT-LM(`.litertlm`)으로 실행한다. LiteRT-LM 변환기(`litert-torch export_hf`)는 GPTQ/AWQ처럼 미리 양자화된 체크포인트를 받지 않고, 변환 시 recipe(int8, int4 block32 등)로만 양자화한다. 그래서 우리가 직접 적용하는 양자화 기법은 변환기의 int4 block32 형식에 맞춘 QAT(fake-quant)로 하고, 실제 반올림은 변환기에 맡긴다. 또 레이어마다 폭이 다른 non-uniform pruning은 커스텀 모델 클래스가 필요하므로, pruning은 레이어 간 균일한 모양을 유지한다.

## Considered Options

- llama.cpp(GGUF): 미리 양자화한 가중치와 커스텀 모양을 다루기 쉽지만, 사용자 결정으로 LiteRT-LM을 택했다.
- GPTQ/AWQ 모델은 PC에서만 평가하고 기기에는 recipe 양자화본을 올리는 방식: 보고서 수치와 기기 모델이 달라져서 기각했다.
