# 01: Pruning한 Qwen3를 `.litertlm`으로 변환해 기기에서 실행

**What to build:** ADR-0002가 걸어 둔 위험을 가장 먼저 검증한다. 바꿀 위험은 "pruning으로 모양이 바뀐 Qwen3가 LiteRT-LM으로 변환되어 S24 Ultra에서 돌아가는가"이다. compression 영역의 Python 환경(uv, Python 3.11)에 `litert-torch`를 설치하고 버전을 고정한다. Qwen3-4B에서 레이어 일부와 MLP 채널 일부를 단순히 잘라내 표준 Qwen3 config로 저장한다. 중요도 계산 없이, 레이어마다 같은 폭을 남기는 방식이면 된다. 이것을 `export_hf`의 int4 recipe로 `.litertlm`으로 변환하고, Tailscale 무선 adb로 연결한 S24 Ultra에서 LiteRT-LM 명령줄 도구로 실행해 텍스트를 생성한다. 그러면 스펙의 순서 1단계 중 변환 위험 부분이 검증된다.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [x] S24 Ultra의 Android 버전과 API 레벨을 확인해 기록했다. AppFunctions에 필요한 Android 16 이상인지도 기록했다.
- [x] uv 환경(Python 3.11)과 `litert-torch`, transformers, torch 버전이 고정되어 있다.
- [x] MLP 폭과 레이어 수를 줄인 Qwen3 체크포인트가 transformers로 로드되고 forward가 돈다.
- [x] 그 체크포인트가 `export_hf`(int4)로 `.litertlm`으로 변환된다. 변환 명령, 걸린 시간, 최대 RAM을 기록했다.
- [x] 변환된 모델이 S24 Ultra에서 CPU 백엔드로 의미 있는 텍스트를 생성한다. GPU 백엔드 결과도 기록했다.
- [x] Qwen3 템플릿과 tool call 처리기가 적용된 상태로 변환되었는지 확인했다(메타데이터나 실행 로그로).
- [ ] 실패했다면 원인과 대안(예: 다른 모양, Gemma3)을 기록하고 사용자에게 ADR-0002를 다시 열 것을 알렸다.

## Comments

### 2026-11-27 구현 결과 (branch `ticket/01-pruned-qwen3-litertlm`)

결론: **pruning으로 모양이 바뀐 Qwen3(레이어 27, MLP 4864, 약 2.1B)가 `export_hf` int4로 `.litertlm`이 되고, S24 Ultra의 CPU/GPU 백엔드에서 모두 실행된다.** ADR-0002를 다시 열 필요는 없다. 자세한 재현 방법은 공유 노트 `notes/01-litertlm-conversion.md`.

- 기기: SM-S928N (SM8650), Android 17, API 37, build CP2A.260605.016.S928NKSS6EZJ1 → AppFunctions(Android 16+) 조건 충족.
- 환경(`compression/pyproject.toml`, `uv.lock`): Python 3.11, litert-torch 0.10.0, litert-lm-builder 0.18.1, transformers 5.24.1, torch 2.14.1, tensorflow 2.21.0.
  - 함정 1: litert-torch 0.10.0은 litert-lm-builder 0.19+/0.20.0과 호환되지 않는다(`TfLiteModelType` 없음, 패키징 단계에서 실패). 0.18.1로 고정.
  - 함정 2: litert-torch CLI가 tensorflow를 import하지만 의존성에 선언하지 않는다.
- 자르기: `compression/truncate_qwen3.py` (앞쪽 MLP 채널 유지, 마지막 레이어 직전의 연속 블록 제거, 중요도 계산 없음). 표준 Qwen3 config(`intermediate_size`, `num_hidden_layers`만 변경)로 transformers 로드와 forward 확인. 테스트: `compression/tests/test_truncate_qwen3.py` (tiny random Qwen3; export_hf 테스트는 `slow`).
- 변환 명령: `.venv/bin/litert-torch export_hf <ckpt> <out> --quantization_recipe=dynamic_wi4b32_afp32` (기본 prefill 128, cache 4096, jinja 템플릿, litertlm 번들)

| 체크포인트 | 파라미터 | 변환 시간 | 최대 RAM | .litertlm |
|---|---|---|---|---|
| L27 / I4864 (3라운드 모양) | 2,105,491,712 | 6분 10초 | 28.5 GiB | 1.19 GB |
| L33 / I8128 (1라운드 모양) | 3,314,171,648 | 9분 50초 | 42.4 GiB | 1.87 GB |

- 메타데이터(`litert-lm-peek`): `llm_model_type { qwen3 {} }`(Qwen3 tool call 처리기), Qwen3 `jinja_prompt_template`(`<tools>`, `<tool_call>` 포함), `thought` 채널 `<think>`/`</think>`, stop token `<|im_end|>`, max_num_tokens 4096.
- 기기 실행(LiteRT-LM v0.20.0 `litert_lm_advanced_main`, NDK r28b로 직접 빌드, `compression/device/run_litertlm.sh`), 프롬프트 "What is the capital of France? Answer in one sentence.", 출력 64토큰:
  - L27/I4864: CPU·GPU 모두 실행되지만 출력은 무의미한 토큰. PC의 HF bf16 추론도 같은 종류의 무의미한 출력이라(같은 토큰 `إنش` 반복), 원인은 healing 없는 단순 자르기이고 변환 문제가 아니다. 최대 RAM CPU 2.43 GB, GPU 1.36 GB.
  - L33/I8128: CPU·GPU 모두 문법적으로 맞는 영어를 생성(thinking 켜짐, `[thought]` 채널로 분리되어 나옴 → Qwen3 템플릿/채널 처리 적용 확인). 최대 RAM CPU 3.35 GB, GPU 1.71 GB.
  - 즉 "의미 있는 텍스트"는 덜 자른 모양에서 확인했고, 최종 모양은 KD 후(티켓 08/09) 다시 확인해야 한다.
- PC 실행: `pip install litert-lm==0.20.0`의 `litert-lm run`으로 L27 파일 실행 확인(무의미 출력이 4096토큰까지 이어져 7분 38초 소요).
- 산출물(깃 밖): `~/models/term-project/` (체크포인트, export-*, device-runs/ 로그, tools/ 아래 CLI 바이너리·NDK·LiteRT-LM 소스).
- 남은 위험: tool call 처리기가 실제 `<tool_call>` 출력을 파싱하는지는 모델이 tool call을 내지 못해 실행 로그로는 확인하지 못했다(메타데이터로만 확인). SFT 후 모델로 티켓 02/12에서 확인 필요.
