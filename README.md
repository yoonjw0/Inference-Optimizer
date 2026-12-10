# Inference-Optimizer

AI 모델과 서빙 인프라의 추론 병목을 진단하고, 성능·품질을 검증하며 최적의 서빙 구성을 찾는 온프레미스 도구.

[Interactive Preview](https://yoonjw0.github.io/Inference-Optimizer/) · [Documentation](docs/README.md)

## Features

- **Observe** — 모델, Endpoint, GPU 상태와 요청 Trace
- **Optimize** — Batching, KV Cache, Quantization, Serving Engine 비교
- **Validate** — 동일 워크로드 기반 성능·품질 회귀 검증
- **Integrate** — OpenAI-compatible API, CLI, MCP

## Quick Start

Docker Compose 환경에서 실행.

```bash
git clone https://github.com/yoonjw0/Inference-Optimizer.git
cd Inference-Optimizer
export INFERENCE_OPTIMIZER_ADMIN_TOKEN="$(openssl rand -hex 32)"
docker compose up -d --build --wait
```

`http://localhost:8787` 접속 후 Settings → Access에서 토큰 입력. 데모 연결을 선택하면 GPU나 외부 API Key 없이 콘솔을 탐색할 수 있습니다.
