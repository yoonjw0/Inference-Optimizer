# Inference-Optimizer의 비교 기준

LLM 서빙을 튜닝할 때 처리량 개선이 사용자 답변의 개선과 일치하는지를 판단 필요. 예를 들어 speculative decoding이 빨라졌어도 이전에 맞히던 규정 번호를 틀린다면 같은 문항의 두 trace를 확인 필요. Inference-Optimizer는 **가설 하나에 목표 지표, 보존해야 할 품질, 반례가 된 요청을 함께 기록**하는 제품.

| 참고한 프로젝트 | 공식 문서에서 확인한 강점 | Inference-Optimizer에 반영한 기능 |
|---|---|---|
| GuideLLM | 일정 부하·동시성·sweep 등 여러 트래픽 패턴과 JSON/CSV 결과 | sweep 한 번으로 QA-only 기준과 여러 FAQ 동시성을 재생. 가장 높은 유효 FAQ/분과 후보별 탈락 이유를 저장. [GuideLLM](https://github.com/vllm-project/guidellm) |
| NVIDIA AIPerf | SLO를 만족한 요청의 goodput, 다회 실행 통계, 서빙 지표 | 가설마다 TTFT·TPOT·E2E·유효 작업량 중 목표를 지정. 반복 결과가 모두 같은 방향일 때 별도 판정. 여기서 반복 일치는 관측 결과이며 통계적 유의성 추정은 AIPerf의 별도 기능. [Goodput](https://docs.nvidia.com/aiperf/latest/tutorials/metrics-analysis/benchmark-goodput-with-ai-perf) · [반복 측정](https://docs.nvidia.com/aiperf/latest/tutorials/metrics-analysis/multi-run-confidence-reporting) |
| Langfuse | 데이터셋 실험, 문항별 evaluator, trace와 결과 비교 | 기준과 후보를 동일 문항·도착 순서로 쌍지어, 맞았다가 틀린 문항 및 두 trace ID를 판정서에 기록. [Langfuse Experiments](https://langfuse.com/docs/evaluation/experiments/experiments-via-sdk) |
| NVIDIA Dynamo Profiler | TTFT·ITL 목표와 입력·출력 길이를 바탕으로 prefill/decode의 tensor parallel 크기를 추천하고 배포 명세를 생성. [Dynamo Profiler](https://docs.nvidia.com/dynamo/v-0-9-0/components/profiler) | Inference-Optimizer의 복원 단위에는 서빙 구성과 함께 실제 질문 세트의 해시, 기존 정답이 유지됐는지 확인한 판정서 해시가 포함. 새 자료에 적용하면 그 자료로 기준과 후보를 다시 평가. |

## 실제로 구분되는 판정

100문항 중 두 실행이 모두 92문항을 맞혔다고 하자. 후보가 기존 오답 하나를 고치고 기존 정답 하나를 틀렸다면 전체 정확도는 유지. Inference-Optimizer는 두 요청을 따로 대조해 두 번째 문항을 회귀로 기록하고, 목표 지연이 개선됐어도 해당 후보를 기각. 이 정책은 보수적인 기본값. 골든셋에서는 단일 문자열·출처 쌍으로 채점하므로 의미상 동등한 답을 허용해야 하는 데이터는 도메인 평가 규칙을 조정 필요.

실험은 관측된 구성에 대한 결론만 출력. 같은 모델의 캐시 설정을 바꾼 결과, 다른 체크포인트를 비교한 결과, TPU와 GPU처럼 서빙 스택까지 달라진 결과의 귀속 범위를 axis로 구분. 대형 벤치마크·관측 플랫폼과의 속도 우위는 주장하지 않음.

## 채택한 설정을 다시 기동하는 과정

GuideLLM의 트래픽 재생, AIPerf의 지연 예산, Langfuse의 문항별 비교에서 가져온 생각을 하나의 결정에 연결. 예를 들어 KV 캐시를 FP8로 바꿨을 때 Inference-Optimizer는 같은 GPU에 두 서버를 교대로 띄우고 같은 규정 질의를 전송. 빨라졌어도 기준 모델이 맞힌 규정 번호를 틀리면 그 요청의 두 trace를 판정서에 기록. 통과하면 모델 revision과 엔진 인자를 Autobuild에 보관. 다음 GPU에서는 같은 파일로 서버를 복원하거나, 새 문서 세트에 양쪽 설정을 재생해 다른 판정을 남길 수 있음. [Autobuild 동작](autobuild.md)
