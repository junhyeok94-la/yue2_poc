# 한 소절 · Gemma 4 12B 도구 선택 실험

`comparison.html`을 브라우저로 열면 32개 디렉의 정답, 학습 전후 판단, 이전 Ollama 측정을 볼 수 있습니다. 작업실 규칙을 적용한 결과는 상단에서 전환합니다. 오프라인에서 열 수 있습니다.

## 측정 범위

- 모델은 작사 레퍼런스 검색(lyrics), 프로듀싱 교재 검색(production), 두 가지 검색(both), 검색 생략(none) 중 하나를 고릅니다. 정답과 정확히 일치해야 점수를 줍니다. 잘못된 형식은 모델 오답으로 처리합니다.
- 도구 실행과 답변 작성은 측정 범위 밖입니다. 업무별 비율을 동일하게 맞춘 소규모 고정 평가이므로 실제 사용 빈도에서의 정확도와 다를 수 있습니다.
- 기존 Ollama 결과는 `music-tools-v2/baseline.jsonl`에서 읽었습니다. 이번에는 로컬 llama-server 한 프로세스에서 같은 32문항을 두 번 생성했습니다. 어댑터 강도 0과 1에서 각각 JSON 스키마, temperature 0, seed 124, 최대 48토큰, 비추론 모드, 문맥 길이 12288을 사용했습니다.
- 규칙 포함 점수는 당시 작업실의 모델 호출 여부를 기준으로 합니다. 기존 규칙이 먼저 답을 정한 문항에서는 예측값이 무시됩니다. 현재 작업실은 모델 우선으로 바뀌었으므로 재현할 때는 baseline.jsonl에 기록된 판단 주체와 규칙 결과를 사용합니다.

## 학습 기록

로컬 Ollama의 `gemma4:12b` GGUF 텍스트 가중치를 고정했습니다. 마지막 블록(47)의 attn_output, ffn_down에만 LoRA를 학습했습니다. RANK 8, alpha 16, 학습 파라미터 249,856개입니다. JSON에서 네 경로를 구분하는 토큰의 조건부 교차 엔트로피를 사용했습니다. 앞부분의 고정된 계산을 캐시한 뒤 배치 32, AdamW, 학습률 0.00035, label smoothing 0.03, seed 124로 20회 학습했습니다.

학습 224건, 검증 32건, 평가 32건은 기존 분할을 유지했습니다. 각 경로별로 56건, 8건, 8건입니다. 학습 전 입력의 시작 토큰 누락을 검증 단계에서 수정하고 다시 학습했습니다. 검증 손실이 최소인 14번째 결과를 선택한 뒤 평가했습니다. `training.json`의 학습 및 검증 수치는 PyTorch에서 정답 접두사 다음의 네 후보를 채점한 값입니다. `evaluation.json`은 추론 서버가 전체 JSON을 생성한 결과입니다.

- 원본 모델 파일명은 `sha256-bb722270d54346adc198f213851dbe0207e87c3ecf2a0aff4d92262726215391`입니다.
- `music-tools-v2.gguf`는 이 모델과 함께 사용하는 FP16 어댑터입니다. 독립 실행 모델은 포함하지 않습니다. `route-lora.safetensors`는 학습 스크립트의 FP32 파라미터로 전용 키를 사용합니다.
- `training.json`에 원본 및 데이터 식별자와 전체 학습 이력, `evaluation.json`에 어댑터 체크섬과 문항별 결과, `scores.json`에 집계가 있습니다.

## 로컬 프로젝트에서 재현

Windows, NVIDIA CUDA, 기존 프로젝트의 Python 환경(torch 2.5.1+cu124, numpy, requests, safetensors), `runtime/gemma-tools`의 gguf 0.19.0, Ollama 로컬 API와 동봉된 llama-server를 사용합니다. 포트 17962는 실험 중에만 사용합니다. 실행하면 같은 출력 경로에 다시 기록됩니다. 기존 결과를 보존하려면 먼저 ZIP을 별도로 보관하세요.

```powershell
$python = "runtime/voice-env/Scripts/python.exe"
$dir = "studio/training/gemma_route"
foreach ($step in "common","features","train","evaluate","report","verify") {
    & $python -X utf8 "$dir/$step.py"
    if ($LASTEXITCODE -ne 0) { throw $step }
}
```

이미 학습한 어댑터를 다시 평가하려면 evaluate와 report만 실행합니다. 전체 프로젝트의 `outputs/training/music-tools-v2` 원본 분할과 이전 측정이 필요합니다. 모델 일부를 포함하는 캐시 파일 frozen.pt는 ZIP에서 제외했습니다.

구현 참고 자료는 [llama.cpp의 Gemma 4 구현](https://github.com/ggml-org/llama.cpp/blob/master/src/models/gemma4.cpp)과 [서버 API 문서](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)입니다.
