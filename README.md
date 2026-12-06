# Inference-Optimizer

Inference-Optimizer는 AI 모델과 서빙 인프라의 추론 성능을 모니터링하고 병목을 진단해 서빙 구성을 최적화하는 온프레미스 도구입니다.

[시작 가이드](docs/README.md) · [성능 리포트](docs/console.md#운영-메뉴와-성능-리포트) · [아키텍처](docs/architecture.md) · [최적화 기법](docs/catalog.md) · [MCP 연결](docs/console.md#mcp-연결) · [저장소 구조](#저장소-구조)

## 시작하기

Docker Compose가 있는 호스트에서 실행.

```bash
git clone https://github.com/yoonjw0/Inference-Optimizer.git
cd Inference-Optimizer
export INFERENCE_OPTIMIZER_ADMIN_TOKEN="$(openssl rand -hex 32)"
docker compose up -d --build --wait
```

[로컬 콘솔](http://127.0.0.1:8787)을 열고 **Settings → Access**에서 토큰을 입력하세요. **데모 연결**을 누르면 GPU 없이 프리픽스 캐시 비교와 판정서 다운로드까지 진행할 수 있습니다. [첫 비교 실행하기](docs/README.md)

## CLI로 비교하기

저장소 루트에서 CPU로 검색·채점·판정서 생성을 확인하는 예입니다.

```bash
python3 inference_optimizer.py tune prefix-cache --rehearse --count 6 --qps 20 --out runs/prefix-demo
```

결과는 `runs/prefix-demo/decision.md`에 기록됩니다. 실제 GPU에서 같은 비교를 반복하고 채택한 설정을 복원하는 절차는 CLI 가이드에 있습니다. [GPU 측정과 설정 복원](docs/cli.md)

## 적용 사례 · 설비 사진의 중복 판독 줄이기

출장 규정 Agent와 설비 점검 Agent가 텍스트 모델을 공유. 설비 점검은 사진을 비전 모델에 보낸 뒤 판독 결과를 인용해 답변 생성.

![출장 규정과 설비 점검이 답변 모델을 공유하는 구조](docs/img/agent-paths.svg)

같은 트레이에서 두 가지 색을 물었는데 기존 모델의 답변은 주황색 한 가지. 판독 지시문을 바꿔 회색까지 읽게 한 뒤, 같은 사진을 다시 받았을 때 판독 결과를 재사용.

| 한 번에 바꾼 조건 | 기준 | 후보 |
|---|---:|---:|
| 비전 지시문 변경 · 답과 출처가 맞은 요청 | 2 / 6 | **6 / 6** |
| 지시문 고정 후 같은 사진의 판독 결과 재사용 · 비전 호출 | 4회 | **2회** |
| 재사용 전후 · 답과 출처가 맞은 요청 | 6 / 6 | **6 / 6** |

Qwen과 SmolVLM을 Apple Silicon CPU에서 실제 호출한 결과. 질문 3개를 두 번 재생. 재사용 전후 전체 요청의 중앙 지연은 336.3ms → 330.5ms. 정답·출처 일치 건수를 유지하며 비전 호출 두 번 절약. [지시문 변경 보고서](samples/enterprise/evidence/caption-prompt/report.md) · [판독 재사용 보고서](samples/enterprise/evidence/caption-cache/report.md)

공유 답변 모델의 양자화 설정을 바꾼 독립 평가에서는 출장 규정의 답변 값은 맞았지만 인용한 파일명 형식이 달라져 기존 정답 1건이 회귀했다. [문항과 판정 근거](samples/enterprise/holdout/README.md)

## 저장소 구조

| 찾는 항목 | 위치 |
|---|---|
| 공식 CLI와 최적화 엔진 | [CLI 진입점](inference_optimizer.py) · [비교 실행·채점·판정 코드](optimizer/) · [기법 정의](optimizer/recipes.json) |
| 웹 콘솔 | [API·수집기·MCP](console/) · [화면 코드](console/static/) |
| 워크로드와 예제 | [벤치마크 문서·문항·노트북](samples/benchmark/) · [업무 Agent와 회귀 평가셋](samples/enterprise/) |
| 독립 실행 도구 | [Colab 실행기](tools/colab/) · [vLLM 엔진 벤치마크](tools/engine_bench.py) |
| 설치와 연동 설정 | [Compose](compose.yaml) · [이미지 빌드](Dockerfile) · [OpenTelemetry 수집기](deploy/collector.yaml) |
| 판정 규격과 검증 | [JSON Schema와 예시](contracts/v1/) · [엔진·샘플 테스트](tests/) · [콘솔 테스트](console/tests/) |
| 사용 설명서 | [설치부터 첫 비교까지](docs/README.md) |

기존 스크립트용 진입점 `lab.py`와 `divergence.py`도 공식 CLI를 실행합니다. 새 명령은 `inference_optimizer.py`를 사용하세요.
