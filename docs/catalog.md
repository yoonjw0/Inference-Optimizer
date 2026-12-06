# 추론 최적화 가설 목록

19개 모두 GPU 실측 전. `inference_optimizer.py recipes ID`에서 실행 경로와 실측 상태 확인. 내장 프로필 쌍 9개, 비교 endpoint 쌍 8개, 합성 prefill 및 QA 비교 1개, GPU 장비 쌍 1개. [Colab 준비 및 측정 절차](gpu/README.md). 외부 endpoint 비교는 동일 토크나이저·채팅 템플릿·데이터를 준비한 뒤 실행.

기법 분류 출처 · [LLM Inference Engineering](https://github.com/amitshekhariitbhu/llm-inference-engineering)

| 영역 | 가설 ID | 최적화 대상 | 목표 지표 | 실행 조건 |
|---|---|---|---|---|
| 1 · 추론 경로 | prefill | 긴 입력 prefill | ttft | engine_bench.py prefill; 긴 문서 QA를 동일하게 재생 |
| 1 · 추론 경로 | disaggregated | Prefill/decode 분리 | ttft | 별도 prefill/decode 풀과 비교용 단일 풀 endpoint 필요 |
| 2 · 메모리와 어텐션 | prefix-cache | 다중 턴 prefix caching | followup_ttft | baseline → apc. prefix 유지와 rotated 대조군은 각각 독립 비교 |
| 2 · 메모리와 어텐션 | kv-precision | KV cache 압축 | e2e | baseline → fp8-kv. KV gauge, preemption 카운터로 해석 |
| 2 · 메모리와 어텐션 | page-size | KV 페이지 크기 | ttft | page16 → page32. 같은 attention backend에서 기동 로그 확인 |
| 2 · 메모리와 어텐션 | attention-kernel | 어텐션 커널 | tpot | flash-attn → flashinfer. 양쪽이 지원하는 장비 필요 |
| 2 · 메모리와 어텐션 | attention-architecture | GQA·MQA·MLA 모델 비교 | tpot | 아키텍처별 체크포인트 endpoint 필요. 모델 간 차이를 KV 구조에만 귀속하지 않음. kv 명령의 dense 계산식은 MLA에 적용 제외 |
| 3 · 처리량과 지연 | continuous-batching | 혼합 부하·배치 토큰 예산 | faq_goodput | baseline → small-batch. 같은 양수 FAQ worker 수와 QA-only 대비 SLO를 sweep으로 추가 확인 |
| 3 · 처리량과 지연 | ngram | N-gram speculation | tpot | baseline → ngram. 수락 토큰과 제안 토큰을 함께 확인 |
| 3 · 처리량과 지연 | suffix | Suffix speculation | tpot | baseline → suffix. 해당 런타임의 suffix decoding 패키지 필요 |
| 3 · 처리량과 지연 | draft-head | Draft model·Medusa·EAGLE | tpot | 동일 target의 두 endpoint와 엔진·버전에 호환되는 draft/head 필요. acceptance rate 원본 보관 |
| 3 · 처리량과 지연 | streaming | 스트리밍 응답 경로 | ttft | 동일 모델·장비에서 스트리밍 전달 설정만 다른 gateway endpoint 필요 |
| 4 · 엔진과 형식 | runtime | 서빙 엔진 | e2e | 서로 다른 OpenAI 호환 endpoint. tokenizer, chat template, 정밀도, 생성 설정을 동일하게 유지 |
| 4 · 엔진과 형식 | weight-precision | 가중치 양자화 | tpot | bf16 → baseline. 두 모델이 들어가는 동일 GPU 필요 |
| 4 · 엔진과 형식 | gguf | GGUF 정밀도 | tpot | 동일 런타임과 토크나이저의 GGUF 두 개 및 usage를 제공하는 SSE endpoint 필요 |
| 5 · 모델 구조 | model-choice | SLM·MoE·증류 모델 | e2e | 각 체크포인트를 개별 서빙해 비교. 증류 학습과 MoE expert routing 내부 계측은 별도 |
| 5 · 모델 구조 | routing | 모델 라우팅 정책 | e2e | 동일한 논리 모델 별칭의 비교용 gateway 두 개 필요. 정책 버전은 profile에 기록 |
| 6 · 하드웨어 | execution-mode | GPU 실행 모드 | tpot | eager → baseline. 개별 kernel 귀속에는 외부 profiler 필요 |
| 6 · 하드웨어 | accelerator | 가속기 교체 | e2e | 동일 엔진·가중치를 보장하지 못하는 TPU/LPU 비교는 deployment 축의 시스템 비교로 수행 |

## 실행 경로

- **기동 프로필** · baseline, apc, small-batch, fp8-kv, ngram, suffix, bf16, vision, page16, page32, flash-attn, flashinfer, eager. 커널·정밀도 지원 범위는 장비별로 확인.
- **엔진 자체 분석** · engine_bench.py는 공식 vLLM 부하 생성기를 사용. phase별 합성 벤치 결과는 별도로 보관. investigate는 문항별 정답이 있는 bench 결과를 입력으로 수신.
- **계산** · kv는 GQA/MQA의 KV 헤드 수를 바꾸거나, MLA에서는 --layout mla --latent-rank R --rope-dim D로 레이어당 단일 압축 latent와 RoPE key 캐시의 이론 용량을 계산. 실제 allocator·페이지 정렬과 구현별 캐시 표현은 별도로 측정.
- **결론** · 하나의 가설에서 통제 변수가 다르면 비교를 거절. 표본 누락이나 fixture면 판정 보류, 정답 회귀·지연 초과·목표 악화면 기각. 복수 반복의 구성과 데이터가 같아야 같은 결과 묶음으로 인정.
