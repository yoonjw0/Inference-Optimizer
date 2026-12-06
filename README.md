# Inference-Optimizer

Inference-Optimizer는 AI 모델과 서빙 인프라의 추론 성능을 모니터링하고 병목을 진단해 서빙 구성을 최적화하는 온프레미스 도구입니다.

[설치](docs/console.md) · [성능 리포트](docs/console.md#운영-메뉴와-성능-리포트) · [아키텍처](docs/design/architecture.md) · [최적화 기법](docs/catalog.md) · [MCP 연결](docs/console.md#mcp-연결)

## 시작하기

Docker Compose가 있는 호스트에서 실행.

```bash
git clone https://github.com/yoonjw0/Inference-Optimizer.git
cd Inference-Optimizer
export INFERENCE_OPTIMIZER_ADMIN_TOKEN="$(openssl rand -hex 32)"
docker compose up -d --build
```

브라우저에서 `http://127.0.0.1:8787`을 열고 **접속 설정**에 생성한 토큰을 입력. **대상 등록**으로 서버나 모델 API를 연결하거나, **데모 연결**로 GPU 없이 수집·진단·판정서 작성을 확인 가능. [설치 및 인증 설정](docs/console.md)

## 내 워크로드에서 설정 비교하기

같은 문서를 두고 대화가 이어질 때 prefix caching이 후속 질문의 첫 토큰 대기 시간을 줄이는지 확인하는 예.

```bash
python3 inference_optimizer.py tune prefix-cache                       # 설정 차이와 판정 기준 확인
python3 inference_optimizer.py tune prefix-cache --start --device A100-80GB \
  --repeats 2 --out runs/prefix                              # 준비한 GPU에서 실행
```

판정은 `runs/prefix/decision.md`에 기록. 실서버에서 개선이 확인되고 품질·지연 기준을 통과하면 `autobuild.json`이 생성. 이 파일에서 모델 revision과 엔진 인자를 복원하고, 다른 GPU나 새 문서에서 두 설정을 다시 비교 가능. [GPU 준비와 지원 범위](docs/cli.md) · [Autobuild](docs/autobuild.md)

모델 API의 내부 GPU 상태는 제공사가 공개하는 범위에 따름. 자체 서버에서는 엔진·호스트·GPU 수집기를 연결하고, 외부 API는 모델 목록의 연결 상태와 Inference-Optimizer를 경유한 실제 요청의 오류·출력 토큰·완료 지연을 구분해 확인. [수집 항목](docs/console.md)

## 적용 사례 · 설비 사진의 중복 판독 줄이기

출장 규정 Agent와 설비 점검 Agent가 텍스트 모델을 공유. 설비 점검은 사진을 비전 모델에 보낸 뒤 판독 결과를 인용해 답변 생성.

![출장 규정과 설비 점검이 답변 모델을 공유하는 구조](docs/design/agent-paths.png)

같은 트레이에서 두 가지 색을 물었는데 기존 모델의 답변은 주황색 한 가지. 판독 지시문을 바꿔 회색까지 읽게 한 뒤, 같은 사진을 다시 받았을 때 판독 결과를 재사용.

| 한 번에 바꾼 조건 | 기준 | 후보 |
|---|---:|---:|
| 비전 지시문 변경 · 답과 출처가 맞은 요청 | 2 / 6 | **6 / 6** |
| 지시문 고정 후 같은 사진의 판독 결과 재사용 · 비전 호출 | 4회 | **2회** |
| 재사용 전후 · 답과 출처가 맞은 요청 | 6 / 6 | **6 / 6** |

Qwen과 SmolVLM을 Apple Silicon CPU에서 실제 호출한 결과. 질문 3개를 두 번 재생. 재사용 전후 전체 요청의 중앙 지연은 336.3ms → 330.5ms. 정답·출처 일치 건수를 유지하며 비전 호출 두 번 절약. [지시문 변경 보고서](samples/enterprise/evidence/caption-prompt/report.md) · [판독 재사용 보고서](samples/enterprise/evidence/caption-cache/report.md)

공유 답변 모델의 양자화 설정을 바꾼 독립 평가에서는 출장 규정의 답변 값은 맞았지만 인용한 파일명 형식이 달라져 기존 정답 1건이 회귀했다. [문항과 판정 근거](samples/enterprise/holdout/README.md)
