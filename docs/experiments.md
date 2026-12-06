# 가설 하나로 사례 한 건 만들기

## 첫 사례 · FAQ 생성이 QA를 얼마나 방해하는가

동일한 GPU에서 foreground QA가 1초에 한 번 도착하는 동안 FAQ 생성 worker 수만 0, 1, 2, 4로 변경. 각 worker는 이전 작업이 끝나야 다음 요청을 전송. 목표는 QA 제약을 통과한 후보 중 유효 FAQ/분 최대화. 기본 합격 기준은 QA P95 TTFT가 QA-only 기준의 1.2배 이하, 정답·출처 일치율이 기준 이상이면서 90% 이상, 요청 오류 0건. `--factor`와 `--min-quality`로 바꿀 수 있음. 품질이나 TTFT 표본이 부족하면 후보 선정을 보류.

1. [CLI 가이드의 혼합 부하 벤치마크](cli.md#gpu에서-벤치마크-실행)로 실행. 같은 머신·서버에서 다른 트래픽은 멈추고, QA 문항 순서·QPS·최대 클라이언트 동시성·워밍업·시드를 유지.
2. 첫 반복 순서를 0→1→2→4, 다음 두 반복은 역순이나 순환 순서로 변경. 비교할 때는 매번 0을 첫 인수로 추가. 실행 묶음별로 사례 카드를 생성하고 결과가 재현되는지 확인.
3. `telemetry.jsonl`의 waiting/running 및 KV 사용률과 QA P95를 맞춰 확인. 클라이언트 dispatch가 먼저 늘면 QA worker 한도가 병목일 수 있음. 클라이언트 원인과 서버 원인은 따로 재실험.
4. 예를 들어 worker 4에서 제약을 넘으면 같은 부하에서 `baseline`과 `small-batch`만 비교. 작은 prefill 예산이 긴 요청의 선점을 제한한다는 가설. FAQ 처리량 손실도 함께 판독.
5. 새 설정이 유망하면 **그 설정 자체의 QA-only 기준**을 다시 잰 뒤 0·1·2·4를 재실행. 같은 corpus·case·코드 해시와 실행 설정이 비교표에 기록.

## 다음 사례

| 시나리오 | 대조군 → 바꿀 것 | 판독할 증거 |
|---|---|---|
| 문서가 유지되는 3턴 대화 | `prefix`에서 baseline → apc. `rotated`에서 같은 실험 반복 | 턴별 TTFT 중앙값, prefix hit/query 토큰 증가량, 정답·인용. 문서 교체 시 효과가 줄어드는가 |
| prefill 비용과 decode 비용 | 엔진 벤치에서 `prefill`과 `decode` 입력/출력 길이 변경 | 공식 TTFT, TPOT, ITL, 총 처리량. 서로 다른 작업이므로 절대 우승 모델을 정하지 않음 |
| 긴 입력 중 배치 간섭 | `small-batch`의 스텝당 토큰 예산 1024와 기준 4096 | 고정 부하에서 TTFT P95 및 유효 FAQ/분을 함께 비교 |
| KV 메모리 압박 | 동일 모델의 기본 KV dtype → `fp8-kv` | 장비·커널 지원 확인 후 KV 사용률, 대기, 품질, 최대 유지 가능 동시성. `lab.py kv`로 논리 용량 예측 |
| speculative decoding | `baseline` → `ngram`, 반복 구절이 많은 문서와 자유 생성 문서를 분리 | TPOT/ITL, 제안·채택 토큰 카운터, 정확도. 짧은 답변은 개선 폭이 작을 수 있음 |
| 가중치 양자화 | `bf16`과 `baseline`의 같은 Qwen3-32B 계열 | `compare --axis model`, 동일 데이터·부하. VRAM, 정확도, TTFT, TPOT. BF16이 메모리에 맞는 장비 필요 |
| 시각 근거 | `vision`으로 같은 그림의 위·아랫줄을 각각 질의 | 정답 3과 2, 그림 인용, inspect_image trace. 캡션만 남긴 대조군에서는 해당 답을 추론할 수 없어야 함 |
| 온디맨드 기동 | 동일 프로필에서 비어 있는 캐시와 이미 적재한 캐시 조건을 명시해 각각 `--cold-log` | launch→health, launch→첫 실제 응답 완료, READY 정답 여부. 모델 다운로드·컴파일·외부 할당의 포함 범위 기록 |

**APC 실행 예시.** 한 조건마다 서버를 새로 기동하고 별도 워밍업 문서를 사용. `prefix`와 `rotated`도 독립 기동한 서버에서 실행. 턴 순서를 보존하려고 QA worker를 1개로 배치. P95 dispatch가 크면 QPS를 낮춰 두 조건 모두 다시 측정. 10개 문서 × 3턴을 한 바퀴만 돌며 같은 세션을 재사용한 다음 바퀴의 적중을 섞지 않음.

~~~bash
python3 inference_optimizer.py bench --backend live --plan baseline.json --device A100-80GB \
  --scenario prefix --count 30 --qps 0.5 --qa-workers 1 --out runs/prefix-off
# 새로 띄운 apc 프로필에서 동일 명령의 --plan과 --out만 교체
python3 inference_optimizer.py bench --backend live --plan apc.json --device A100-80GB \
  --scenario prefix --count 30 --qps 0.5 --qa-workers 1 --out runs/prefix-on
python3 inference_optimizer.py compare --axis profile runs/prefix-off runs/prefix-on \
  --hypothesis '같은 문서의 2·3턴에서 APC가 TTFT를 줄이는가?' --report runs/prefix.md
~~~

`summary.json`의 `qa_p50_ttft_by_turn`을 나란히 확인. `--axis profile`은 모델·revision·부하를 고정. `--axis model`은 장비·부하·입력을 고정하면서 모델 프로필과 revision 차이를 허용. 단일 반복의 백분위는 작은 표본에 민감. 최종 사례에는 세 반복의 P95 각각, 중앙값, 최솟값·최댓값과 실패 요청 수를 기록.

**엔진 자체 측정.** 공식 `vllm bench serve`에 합성 프롬프트를 전달. `shared-prefix`는 공통 4096 + 개별 256토큰, `unique-prefix`는 개별 4352토큰으로 총 입력 길이를 동일하게 설정. `--native`는 GPU 노트북 터미널용. 결과 JSON은 지정한 경로에 보관.

~~~bash
python3 engine_bench.py prefill --plan baseline.json --out runs/prefill.json --start
python3 engine_bench.py decode --plan baseline.json --out runs/decode.json --start
python3 engine_bench.py shared-prefix --plan apc.json --out runs/shared.json --start
python3 engine_bench.py unique-prefix --plan apc.json --out runs/unique.json --start
python3 inference_optimizer.py kv --tokens 32768 --sequences 4
~~~

마지막 명령은 Qwen3-32B의 GQA 차원에서 BF16 KV **32 GiB**를 예측. 식은 `2 × 레이어 × KV헤드 × 헤드차원 × 토큰 × 독립 시퀀스 × 원소 바이트`. 공유 prefix, 가중치·allocator·런타임 작업공간은 따로 계산. 위 32K는 계산 예시이며 기본 서버의 문맥 상한은 16K.

## 지표와 원자료

| 파일 또는 지표 | 측정 의미 |
|---|---|
| `manifest.json` | 모델, revision, GPU/드라이버 또는 수동 장비 라벨, 코드·코퍼스·정답 세트 해시, QPS, 동시성, 워밍업. `server-version.json`과 `models.json`은 서버가 보고한 별도 원본 |
| `requests.jsonl` | 각 요청의 답·인용·검색 후보·채점·오류·trace_id·토큰·지연. 원문 프롬프트와 이미지 바이트는 trace에 기록하지 않음 |
| `ttft_ms` / `llm_ttft_ms` | 예정된 QA 도착 → **최종 응답 스트림의 첫 비어 있지 않은 content 조각** / 최종 모델 HTTP 호출 → 같은 시점. 재검색과 앱 대기는 앞 지표에 포함. 구조화된 JSON의 첫 조각일 수 있음 |
| `dispatch_ms` / `e2e_ms` | 예정된 도착 → 클라이언트 실행 시작 / 예정된 도착 → 응답 파싱·근거 검증 완료. 웹 UI가 표시하는 응답은 완성 시점 기준 |
| `tpot_ms` / ITL | 최종 호출의 첫·마지막 content 시각 차이를 완료 토큰 수−1로 나눈 근사치. 숨은 추론 토큰 보고 시 빈 값으로 유지. 스트림 조각과 토큰은 다를 수 있어 ITL 분포는 공식 엔진 벤치로 수집 |
| `qa_quality` / 검색 적중 | gold 값·단일 출처 ID 동시 일치 / gold 출처가 검색 후보 중에 있었던 비율. qa_quality에는 오류도 실패로 포함. 문장 의미나 설명의 충실도는 사람 검토 대상으로 기록 |
| `valid_faq_per_minute` | 고정 측정창 안에서 완료한 유효 FAQ 수 ÷ 창 길이(분). 정답·인용·질문의 대상 코드와 필드명을 검사. 창 종료 뒤 완료한 FAQ는 `faq_drained`로 별도 기록 |
| `completed_output_tokens_per_s` | 창 내 완료 요청들의 출력 토큰 합/창 길이. 전송 중인 요청의 부분 토큰은 제외. 서버의 순간 decode 속도와 용도가 다름 |
| `before.prom`, `after.prom`, `telemetry.jsonl` | 누적 카운터 시작·종료 원본, 약 2초 주기 대기·실행·KV gauge와 로컬 nvidia-smi. 원격 API만 쓸 때 클라이언트의 nvidia-smi는 서버 GPU 증거가 아님 |
| `traces.jsonl` | 요청별 agent 루트 아래 retrieve, inspect_image, generate. 자료가 부족하면 재검색으로 두 번째 retrieve/generate가 생성. `eval.valid`와 사례 ID로 실패 trace부터 추적 |

OTLP/HTTP JSON을 받는 수집기에 결과를 재전송 가능. 기본 URL은 로컬 Collector의 4318이며 수집기와 UI는 선택 사항. Phoenix 등에서 protobuf를 요구할 때는 아래 Collector 예시를 사용. 수집기가 없어도 원본 JSONL과 Markdown 보고서를 열람 가능.

~~~bash
python3 inference_optimizer.py export-traces runs/r1/faq-2 --url http://127.0.0.1:4318/v1/traces
~~~

`collector.yaml`에는 OTLP/HTTP 수신과 Phoenix OTLP/gRPC 송신 경로가 있음. 서로 다른 컨테이너에 올릴 때는 같은 네트워크에서 `phoenix:4317`이 해석되도록 구성. 외부에 전송할 데이터가 있으면 결과 파일의 답변·문서명도 확인.
