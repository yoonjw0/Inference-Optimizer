# 최적화 기법 선택

같은 문서의 후속 답변이 느리면 `prefix-cache`부터, 긴 답변의 생성 속도가 문제면 `ngram`이나 `weight-precision`부터 살펴보세요. 아래 지표는 각 기법에서 **검증할 목표**입니다. 장비별 효과는 실측으로 판정합니다.

## 내장 프로필로 비교하는 기법 9개

`python3 inference_optimizer.py tune 기법ID`로 실행 전에 두 설정과 판정 기준을 확인하세요. 다음 표의 프로필은 기준 → 후보 순서입니다.

| 기법 ID | 비교할 설정 | 목표 지표 |
|---|---|---|
| `prefix-cache` | 같은 문서 재사용 · `baseline → apc` | 후속 턴 TTFT 중앙값 |
| `kv-precision` | KV 캐시 정밀도 · `baseline → fp8-kv` | E2E P95 |
| `page-size` | KV 페이지 크기 · `page16 → page32` | TTFT P95 |
| `attention-kernel` | 어텐션 커널 · `flash-attn → flashinfer` | TPOT P95 |
| `continuous-batching` | 배치 토큰 예산 · `baseline → small-batch` | 유효 FAQ/분 |
| `ngram` | n-gram 추측 디코딩 · `baseline → ngram` | TPOT P95 |
| `suffix` | suffix 추측 디코딩 · `baseline → suffix` | TPOT P95 |
| `weight-precision` | 가중치 정밀도 · `bf16 → baseline` | TPOT P95 |
| `execution-mode` | GPU 실행 모드 · `eager → baseline` | TPOT P95 |

커널과 정밀도는 같은 GPU에서 양쪽 설정이 모두 기동되어야 비교할 수 있습니다. [첫 비교 실행 절차](cli.md)

## 엔드포인트나 장비를 준비하는 기법 10개

| 기법 ID | 준비할 비교 대상 | 목표 지표 |
|---|---|---|
| `prefill` | 긴 합성 입력으로 엔진을 측정한 뒤 같은 긴 문서 QA 재생 | TTFT P95 |
| `disaggregated` | prefill·decode 분리 풀과 단일 풀 | TTFT P95 |
| `streaming` | 스트리밍 전달 설정이 다른 두 게이트웨이 | TTFT P95 |
| `attention-architecture` | GQA·MQA·MLA 계열 모델. 체크포인트 차이도 기록 | TPOT P95 |
| `draft-head` | 같은 target 모델에 호환되는 draft 모델 또는 head | TPOT P95 |
| `gguf` | 같은 런타임·토크나이저에서 정밀도가 다른 GGUF | TPOT P95 |
| `runtime` | 모델·정밀도·채팅 템플릿을 맞춘 두 서빙 엔진 | E2E P95 |
| `model-choice` | 각각 서빙한 소형·MoE·증류 모델 | E2E P95 |
| `routing` | 같은 모델 별칭을 쓰는 서로 다른 라우팅 정책 | E2E P95 |
| `accelerator` | 같은 엔진·가중치를 올린 두 장비 | E2E P95 |

`python3 inference_optimizer.py recipes 기법ID`에서 비교 축과 준비 조건을 확인하세요. [지표 정의](benchmarking.md#지표의-측정-구간) · [기법 원본](../optimizer/recipes.json) · [분류 참고 자료](https://github.com/amitshekhariitbhu/llm-inference-engineering)
