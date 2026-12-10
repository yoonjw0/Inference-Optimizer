# 콘솔 연결과 운영

처음 실행한다면 [데모로 첫 리포트 만들기](README.md)부터 시작하세요. 운영 환경에서는 **콘솔이 접근할 수 있는 주소**를 등록합니다. Docker 컨테이너 안의 `localhost`는 콘솔 컨테이너 자신을 가리킵니다.

## 엔드포인트 연결

**Integrations → Connections**에서 **서버 연결** 또는 **API 연결**을 선택하세요. 예를 들어 사내 vLLM 서버의 주소가 `http://gpu-01:8000`이면 등록 후 **Endpoints**에서 모델 이름과 최근 수집 시각을 확인합니다.

| 대상 | 확인할 값 | 값이 비어 있을 때 |
|---|---|---|
| vLLM · SGLang | 모델 목록, 대기 요청, KV 캐시 점유율 | 엔진의 메트릭 주소와 응답 확인 |
| 추론 호스트 | CPU·RAM, GPU 종류·사용률·VRAM | 호스트의 Node Exporter(9100), DCGM Exporter(9400) 주소 확인 |
| Ollama | 모델 목록과 현재 메모리에 적재된 모델 | `/api/ps` 응답 확인 |
| OpenAI 호환 · Anthropic API | 모델 ID, 목록 조회 상태와 응답 시간 | Base URL, 인증 별칭, 모델 목록 접근 권한 확인 |

인증 키는 콘솔 서버의 `INFERENCE_OPTIMIZER_CREDENTIALS`에 설정하고, 등록 화면에는 별칭만 입력합니다. 다음 예시의 별칭은 `provider-a`입니다.

~~~json
{"provider-a": {"base": "https://api.openai.com/v1", "key": "YOUR_PROVIDER_KEY"}}
~~~

기본 수집 간격은 30초이고 최근 240회 표본을 보관합니다. 모델 목록 조회 시간은 연결 상태를 보여줍니다. 실제 요청의 지연·오류는 게이트웨이로 보낸 트래픽에서 확인하세요.

## 느린 요청에서 비교 판정까지

1. **Dashboard → Overview**의 **응답 시간이 긴 요청**에서 완료 시간이 긴 요청을 선택합니다. 데스크톱은 표 오른쪽에 **구간별 소요 시간**을 표시합니다. 모바일은 상세를 열고 **목록**으로 돌아갑니다. GPU 사용률과 KV 캐시 추이는 **Serving Health**에서 확인합니다. 검색·프롬프트 구성·모델 호출은 구간 소요 시간이며 첫 토큰과 완료는 요청 시작부터 잰 값입니다. 게이트웨이를 경유한 호출은 별도로 최근 100건 중 왕복 시간이 긴 5건을 표시합니다.
2. **비교 조건 보기**로 이동하면 같은 문서를 검색한 요청 수, 후속 질문 수와 측정된 TTFT를 확인할 수 있습니다. 문서 재사용은 캐시 검증 후보를 고르는 근거입니다. 실제 캐시 효과는 동일 모델·입력·동시성에서 비교합니다.
3. **이 회차 리포트 → 질문별 응답 확인**에서 속도 지표를 읽은 회차의 원 질문, 두 응답과 인용 출처를 대조합니다. 질문 원문이 없는 이전 기록은 입력 세트 지문이 일치할 때 복원합니다. 측정되지 않은 시간은 미측정으로 표시합니다.

## 운영 메뉴와 성능 리포트

| 확인할 내용 | 화면 |
|---|---|
| 어느 서버에 대기 요청이 쌓였는지 | **Dashboard → Serving Health** |
| 어떤 설정을 비교할지 | **Pipeline → Run Board**에서 계획 추가, **Configuration**에서 기준·후보 확인 |
| 언제 정책을 바꿨는지 | **Activity → Timeline**에서 대상별 이력 조회 |
| 빨라진 설정에서 기존 정답이 깨졌는지 | **Reports → Performance**에서 같은 회차의 지연·처리량·회귀 문항 대조 |
| 출장·설비 샘플에서 출처가 바뀐 이유 | **Reports → Quality Reviews**에서 회귀 문항 선택. 기준·후보 답변, 출처, trace와 재시험 조건 확인 |

**Model Benchmarks**는 공개 평가 점수를, **Technical Library**는 기법 설명과 적용 가이드를 제공합니다. 내 서버의 실측은 **Performance**에서 확인하세요.

## 게이트웨이와 서빙 설정

**출력 토큰 한도.** OpenAI 호환 클라이언트의 Base URL을 `http://콘솔:8787/v1/<대상 ID>`로 지정합니다. ID는 `GET /api/inventory`에서 확인할 수 있습니다. 진단 대화에서 ‘출력 한도 512 적용’을 제안받고 적용 버튼을 누르면 이후 경유 요청에 반영됩니다. ‘출력 한도 해제’로 되돌립니다. 호출 클라이언트에는 `INFERENCE_OPTIMIZER_GATEWAY_TOKEN`을 별도로 지정하세요.

모델 목록 조회가 네트워크 오류나 HTTP 408·429·5xx로 실패해도, 마지막 정상 조회 후 120초 동안은 당시 목록에 있던 모델을 호출할 수 있습니다. 실패가 반복돼도 기한은 연장되지 않습니다. 인증 거절이나 새 목록 수신 즉시 기존 목록의 사용을 종료합니다.

**전용 GPU에서 설정 비교.** 콘솔을 전용 Linux GPU 호스트에서 Python으로 실행할 때 사용하는 설정입니다. 등록한 Base URL, 장비 이름, 비교 전용 CUDA 장치 번호를 콘솔 시작 전에 지정하세요.

~~~bash
export INFERENCE_OPTIMIZER_TUNING_BASE=http://gpu-01:8000/v1
export INFERENCE_OPTIMIZER_TUNING_DEVICE=A100-80GB
export INFERENCE_OPTIMIZER_TUNING_GPU=1
~~~

해당 호스트에 프로필과 호환되는 vLLM·모델 가중치가 필요합니다. 지원 모델의 진단 대화에서 비교를 시작하면 기준·후보 서버를 격리된 포트에서 교대로 띄웁니다. [채택된 설정 다시 쓰기](cli.md#채택한-설정-다시-쓰기)

## MCP 연결

**Integrations → MCP**에서 연결 정보를 확인하세요. 조회 도구는 `list_targets`(대상 목록), `inspect_target`(관측값), `diagnose_target`(진단 근거), `plan_optimization`(비교 계획)입니다.

- **HTTP** — `/mcp`에 `INFERENCE_OPTIMIZER_MCP_TOKEN`을 Bearer 토큰으로 전달합니다. 프록시 뒤에서는 `INFERENCE_OPTIMIZER_MCP_HOSTS`에 실제 Host를 등록하세요. OAuth가 필요한 클라이언트는 사내 인증 게이트웨이에서 검증한 뒤 연결합니다.
- **stdio** — 로컬 클라이언트의 실행 명령은 가상환경의 `python -m console.mcp_tools`입니다. `PYTHONPATH`에 저장소 절대경로를, `INFERENCE_OPTIMIZER_CONSOLE_URL`과 `INFERENCE_OPTIMIZER_ADMIN_TOKEN`에 콘솔 주소와 접속 토큰을 지정합니다.

## 설치와 보관

| 환경 | 설정 |
|---|---|
| Compose | 기본 포트는 `127.0.0.1:8787`. 사내 접속은 HTTPS 프록시를 통해 전달 |
| 폐쇄망 | 외부 빌드 환경에서 이미지를 만든 뒤 사내 레지스트리로 반입 |
| 백업·이전 | 콘솔을 중지하고 데이터 볼륨 전체를 백업. SQLite와 판정서가 함께 들어 있음. 기존 볼륨은 `INFERENCE_OPTIMIZER_DATA_VOLUME`에 실제 이름 지정 |
| 진단용 LLM | `INFERENCE_OPTIMIZER_AGENT_BASE`, `INFERENCE_OPTIMIZER_AGENT_MODEL`, 필요 시 `INFERENCE_OPTIMIZER_AGENT_KEY` 설정. 질문·대화 이력·관측값을 이 주소로 전송 |

Python으로 직접 실행할 때는 저장소 루트에서 다음 명령을 사용합니다. 기본 데이터 경로는 `runs/console`입니다.

~~~bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r console/requirements.txt
.venv/bin/python -m uvicorn console.app:create --factory --host 127.0.0.1 --port 8787 --no-proxy-headers
~~~
