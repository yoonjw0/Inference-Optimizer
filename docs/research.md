# 공개 구현 조사와 채택 근거

2026년 12월 6일 기준으로 원문과 공식 배포 문서를 확인했다. 외부 코드를 복사해 유지하는 범위를 줄이기 위해 엔진과 UI는 공개 배포판을 호출하고, 이 프로젝트에는 시나리오·비교 규칙·샘플 데이터와 연결 코드만 둔다.

| 살펴본 사례 | 프로젝트에 적용한 결정 |
|---|---|
| [KAIDOS 클러스터 평가](https://kaidos.click/posts/llm-cluster-observability-evaluation) | 운영 작업의 품질·준비된 서버의 속도·첫 실제 응답 완료를 따로 보는 방법을 채택했다. cold probe, 별도의 warm benchmark, 정답과 trace가 연결된 사례 카드로 구현했다. 원문의 장비별 점수와 비용은 전용하지 않았다. |
| [vLLM × AgentX, 2026-09](https://vllm-project.github.io/2026/09/08/vllm-agentx.html) | 실제 에이전트의 다중 턴과 prefix 재사용에 맞춰 고정 대화 이력, 문서 유지/교체의 두 workload를 만들었다. 합성 규정 데이터는 여기서 직접 구성했다. |
| [vLLM 0.32.0 릴리스](https://github.com/vllm-project/vllm/releases/tag/v0.32.0), [벤치 CLI](https://docs.vllm.ai/en/v0.32.0/cli/bench/serve/), [엔진 지표](https://docs.vllm.ai/en/v0.32.0/usage/metrics/) | 토큰 길이·arrival·TTFT/TPOT/ITL 실험은 공식 부하 생성기로 실행한다. 앱 쪽에서는 검색과 재시도를 포함한 시간, 유효 작업량을 추가한다. |
| [GuideLLM](https://github.com/vllm-project/guidellm) | 다양한 제공 부하에서 서빙을 평가하는 도구를 비교했다. 단일 엔진 부하는 vLLM CLI로 충족하고, QA/FAQ 혼합 부하에서 필요한 사용자 정의 채점과 두 부하의 동시 재생만 로컬 하네스로 구현했다. |
| [Docling](https://github.com/docling-project/docling), [Streamlit 채팅 입력](https://docs.streamlit.io/develop/api-reference/chat/st.chat_input) | 문서 파싱은 기존 Docling CLI로 위임할 수 있다. 웹 채팅과 첨부창은 Streamlit 위젯을 사용한다. Markdown·이미지 입력만으로 핵심 실험을 재현할 수 있다. |
| [OpenTelemetry OTLP](https://opentelemetry.io/docs/specs/otlp/), [Arize Phoenix](https://arize.com/phoenix/) | trace ID, 부모 span, 상태와 타임스탬프를 표준 형식으로 남긴 뒤 수집기로 재생한다. 원격 tracing 또는 UI 응답 속도가 벤치 시간을 오염시키지 않게 했다. |
| [NVIDIA Dynamo](https://docs.nvidia.com/dynamo/components/router/disaggregated-serving) | prefill/decode 분리와 KV 전송에 별도 worker pool이 필요하다. 단일 GPU에서는 phase별 부하를 재현하고, 여러 GPU를 확보하면 동일 QA를 분리 서빙 endpoint로 재생하도록 설계했다. |
| [Qwen3-32B-AWQ](https://huggingface.co/Qwen/Qwen3-32B-AWQ), [Qwen3-32B config](https://huggingface.co/Qwen/Qwen3-32B/blob/main/config.json), [Qwen2.5-VL-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct) | 텍스트 양자화 비교용 모델과 이미지 근거 판독용 모델을 따로 고정했다. 각 모델의 이미지 입력 지원과 revision을 명시하고, 시각 정답을 검색 캡션에 노출하지 않는다. |

## 교재의 6부를 어떻게 실험하는가

[LLM Inference Engineering 원본 목차](https://github.com/amitshekhariitbhu/llm-inference-engineering)를 기준으로 나눴다. ‘실행’은 키트의 명령·입력이 있고 GPU를 연결하면 측정할 수 있다는 뜻이다. ‘관찰’은 엔진이 이미 쓰는 동작, ‘확장’은 별도 모델·런타임·장비가 필요한 주제다.

| 교재 | 지금 실행하거나 관찰할 것 | 확장 실험과 필요한 조건 |
|---|---|---|
| 1. 자기회귀·prefill/decode·분리 | `engine_bench.py prefill/decode`로 입력 8192/출력 64와 입력 128/출력 768 비교. TTFT·TPOT·ITL의 차이를 기록 | prefill/decode disaggregation은 Dynamo의 별도 GPU pool과 KV 전송을 구성한 뒤 동일 워크로드 재생 |
| 2. KV·압축·GPU 메모리·Paged/FlashAttention·GQA/MLA | `lab.py kv`로 GQA head 수, 토큰 수, 원소 바이트를 바꿔 예측. `fp8-kv` 비교. vLLM 메트릭과 기동 로그에서 KV 점유와 선택된 attention backend 확인 | 페이지 할당/FlashAttention은 엔진 내부. 단순 ON/OFF로 개선을 귀속하지 않는다. MLA/MQA·KV eviction과 sparse/sliding-window는 해당 아키텍처와 커널이 지원되는 모델 필요 |
| 3. 연속 배치·speculation·streaming·prompt cache | 혼합 부하와 배치 토큰 예산, `ngram`, `apc`, SSE 계측. prefix 유지/교체와 낮은 QPS/높은 QPS를 각각 비교 | Medusa/EAGLE는 호환 target/draft head가 필요. [vLLM speculation](https://docs.vllm.ai/en/v0.32.0/features/speculative_decoding/)에서 방식과 지원 모델 조합 확인 |
| 4. Model serving·vLLM·SGLang·TensorRT-LLM·GGUF/Ollama | 고정 vLLM 서버와 공식 벤치 실행. 동일한 chat/completions SSE·usage 응답을 제공하는 다른 서버는 `--base --model --engine --revision`으로 개별 측정 가능 | SGLang/TensorRT-LLM/GGUF/Ollama는 각 엔진에서 같은 모델과 chat template을 먼저 확인. 엔진 비교는 investigate runtime으로 판정하며 vLLM 전용 gauge는 빈 값이 될 수 있다 |
| 5. MoE·SLM·모델 라우팅·증류 | `--axis model`에서 동일 입력의 모델 크기/양자화와 품질·지연 trade-off 평가. 이미지 유무에 따라 실험용 서버를 사람이 선택 | MoE expert 부하, fast/smart 라우터 또는 증류 체크포인트는 후속 주제. 독립 모델을 준비하고 같은 holdout을 재생. 증류 학습과 자동 모델 라우팅은 이 배포본의 범위 밖 |
| 6. GPU·CUDA kernel·TPU·LPU | GPU 환경/드라이버, 메모리와 이용률, 엔진 지표를 실행별로 저장. 동일 GPU에서 한 변수씩 변경 | CUDA kernel별 시간은 Nsight 등 별도 profiler 필요. TPU/LPU는 그 장비에서 실측하고 모델·정밀도·API 타이밍 차이를 기록 |

## 수치 재현 시 주의할 설계 선택

- 추론 설정은 동일 엔진 안에서 독립 변수 하나를 중심으로 바꾼다. `apc`는 캐시만, `small-batch`는 토큰 예산만, `ngram`은 proposer만 변경한다. `vision`은 별도의 작업이다.
- 샘플 벤치는 source ID를 찾는 검색어를 고정할 수 있다. 이는 추론 설정이 달라졌을 때 동일 근거를 공급하기 위한 실험 통제다. 실제 검색 성능을 평가하려면 사용자 질문만 담은 별도 cases를 만들고 `query`를 생략한다.
- FAQ 채점은 요청한 대상과 필드, 정확한 값, 근거 ID를 검증하는 결정적 규칙이다. 새 도메인에서는 질문의 의미·표현 다양성과 다중 근거 충실도를 별도 샘플링 평가한다.
- GPU 커널·VLM 실측값은 아직 없다. 특히 FP8 KV는 장비와 attention backend 조합에 따라 지원 여부와 정확도가 달라진다. 지원 실패도 엔진 로그와 함께 사례로 남긴다.
