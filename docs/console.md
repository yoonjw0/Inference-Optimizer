# Pit Droid Console

사내 서버 한 대에 설치하는 단일 워크스페이스다. GPU가 있는 추론 호스트와 콘솔 호스트는 분리할 수 있다. 콘솔은 등록한 주소에 관측 요청을 보내고, SQLite에 연결 정보·표본·모델별 정책·변경 이력을 보관한다. 작업 디렉터리에 엔진 비교 로그와 판정서를 남긴다.

## 설치하고 첫 연결 만들기

**Docker Compose**에서는 저장소 루트에서 다음을 실행한다. 생성한 값을 현재 탭의 ‘접속 설정’에 입력한다. 사내 사용자를 받으려면 내부 HTTPS 프록시에서 8787로 전달한다. 콘솔은 한 프로세스로 운용한다.

~~~bash
export PIT_ADMIN_TOKEN="$(openssl rand -hex 32)"
docker compose up -d --build
printf '%s\n' "$PIT_ADMIN_TOKEN"
~~~

브라우저에서 **http://127.0.0.1:8787**을 연다. 기본 포트는 호스트의 루프백에 바인딩한다. 컨테이너에서 바라보는 `localhost`는 컨테이너 자신이므로 원격 GPU는 사내 DNS 이름이나 접근 가능한 IP로 등록한다. `pit-data` 볼륨에 상태를 유지한다. 망 분리 환경은 외부 빌드 환경에서 `docker compose build` 후 이미지를 사내 레지스트리로 반입하고 해당 이미지로 실행한다. UI의 스크립트·스타일·이미지는 이미지 안에 포함된다.

**Python으로 직접 실행**할 때는 Python 3.12 환경에서 아래 명령을 사용한다. 기본 데이터 경로는 `runs/console`이다. 토큰 미설정 시 서버는 클라이언트와 Host가 모두 루프백인 요청만 받는다.

~~~bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r console/requirements.txt
.venv/bin/python -m uvicorn console.app:create --factory --host 127.0.0.1 --port 8787 --no-proxy-headers
~~~

**데모 연결 → Pit Crew → 병목 진단 → CPU 비교 실행** 순으로 눌러 본다. 데모는 합성 A100과 Qwen 모델 두 개를 제공한다. 콘솔은 실제 수집기·진단·비교 경로를 이용한다. CPU 비교의 품질·성능 판정은 보류하고, 최적화 화면에 판정서를 남긴다.

## 무엇을 등록하고 무엇을 읽는가

| 대상 | 자동 수집 | 관측 해석 |
|---|---|---|
| OpenAI 호환 모델 API, LiteLLM gateway | Base URL의 `/models`, 모델 ID, HTTP 상태, 목록 응답 시간 | 카탈로그 응답과 실제 생성 지연은 별개다. 생성 요청 지표와 정책은 Pit Droid 게이트웨이를 통과하는 요청에서 수집한다. |
| Anthropic API | `/v1/models`, 커서 기반 모델 목록과 연결 상태 | 인증 별칭에서 x-api-key와 API 버전 헤더를 구성한다. 기본 어댑터의 생성 중계는 OpenAI Chat Completions용이다. |
| vLLM·SGLang | OpenAI 호환 모델 목록, Prometheus의 프레임워크별 시계열, 제공되는 경우 버전·활성·대기 요청·KV 점유 | 수집 실패 항목을 개별 표시한다. 버전 또는 엔진 식별 근거가 없으면 미확인으로 표시한다. |
| Ollama | OpenAI 호환 모델 카탈로그, `/api/ps` 상주 모델, `/api/version` | 사용 가능한 모델과 현재 메모리에 적재된 모델을 구분한다. |
| 추론 호스트 | 등록 시 같은 호스트의 Node Exporter(9100), DCGM Exporter(9400)를 탐색한다. 등록 창에서 주소를 바꾸거나 자동 수집을 끌 수 있다. | CPU 논리 코어 수·두 표본 사이의 CPU 사용률·RAM 총량/가용량, GPU 종류·사용률·사용 VRAM을 해당 exporter가 제공할 때 표시한다. |

예를 들어 `http://gpu-01:8000`을 등록하면 `/v1/models`와 엔진 계측 경로를 조회한다. CPU·GPU 수집기는 해당 호스트나 클러스터에 먼저 설치돼 있어야 한다. 콘솔이 exporter 설치나 SSH 로그인을 수행할 필요는 없다. 최근 240회 표본을 보존하며 기본 수집 간격은 30초다. [vLLM Metrics](https://docs.vllm.ai/en/stable/usage/metrics/) · [Node Exporter](https://github.com/prometheus/node_exporter) · [DCGM Exporter](https://github.com/NVIDIA/dcgm-exporter) · [Ollama 상주 모델](https://docs.ollama.com/api/ps)

인증이 필요한 API는 콘솔 프로세스의 `PIT_CREDENTIALS`에 JSON으로 구성한다. 예를 들어 `{"provider-a":{"base":"https://api.openai.com/v1","key":"YOUR_PROVIDER_KEY"}}`를 설정하고 등록 창에는 별칭 `provider-a`만 입력한다. 별칭은 지정한 Base URL에만 사용할 수 있다. 별도 exporter에는 모델 API 키를 전송하지 않는다.

## Pit Crew에서 변경을 적용하는 두 경로

**1. 게이트웨이 정책.** 모델을 선택한 뒤 “출력 한도 512 적용”을 입력하고 제안 버튼을 누른다. 애플리케이션은 OpenAI 호환 클라이언트의 base URL을 `http://콘솔:8787/v1/<대상 ID>`로 지정한다. 대상 ID는 MCP의 `list_targets` 또는 `GET /api/inventory`에서 확인할 수 있다. 실제 호출 경로는 `POST /v1/<대상 ID>/chat/completions`다. 요청에서 더 작은 한도를 지정하면 그 값을 유지한다. 모델에 맞춰 등록 창에서 `max_tokens`와 `max_completion_tokens` 중 하나를 선택한다. “출력 한도 해제”로 되돌릴 수 있다. 게이트웨이는 비스트리밍 요청의 건수·오류 수·출력 토큰·최근 완료 지연을 기록한다. 제공사에 직접 보낸 요청은 집계할 수 없다.

**2. 서빙 설정 A/B.** Pit Crew가 제시하는 가설은 기존 `tune` 엔진을 사용한다. GPU에서 실행할 때는 **전용 GPU가 있는 Linux 호스트**에서 콘솔을 네이티브로 시작한다. 기존 프로젝트와 동일한 vLLM 버전(0.32.0), 모델 가중치 접근, 여유 VRAM이 필요하다. 콘솔 시작 전에 다음 값을 지정한다.

~~~bash
export PIT_TUNING_BASE=http://gpu-01:8000/v1
export PIT_TUNING_DEVICE=A100-80GB
export PIT_TUNING_GPU=1
~~~

`PIT_TUNING_BASE`는 등록한 주소와 일치해야 한다. `PIT_TUNING_GPU`는 **이 호스트에서 비교 전용으로 확보한 CUDA 장치**다. 해당 서버와 지원 모델을 선택하면 채팅에 “전용 GPU에 두 설정 적용·비교” 버튼이 생긴다. 버튼을 누르면 현재 콘솔 호스트에서 격리된 포트에 기준·후보 서버를 교대로 띄우고 2회 반복한다. 결과는 최적화 화면에서 다운로드한다. 실측을 통과한 경우 Autobuild 파일도 제공한다. 모델 프로필의 체크포인트와 실행 계획은 실행 전 ‘비교 계획 보기’에서 확인한다. 운영 트래픽의 승격·배포는 [Autobuild 적용 절차](autobuild.md)를 따른다. 일반 Compose 설치에서는 원격 서버의 프로세스를 재시작하거나 GPU를 점유하지 않는다.

연결 상태, 서버 지표와 가설 추천은 기본 내장 규칙으로 쓸 수 있다. 자유 대화에는 `PIT_AGENT_BASE`, `PIT_AGENT_MODEL`, 필요시 `PIT_AGENT_KEY`로 별도 OpenAI 호환 운영 LLM을 연결한다. 질문·대화 이력·선택 대상 관측값이 이 주소로 전달된다. 폐쇄망이면 사내 모델 주소를 쓴다. 대화에서 제안한 변경은 대상·모델에 연결된 적용 버튼을 거쳐 실행된다.

![데모 서버와 모델이 지정된 Pit Crew 대화](img/pit-crew.jpg)

## MCP 연결

공식 Python MCP SDK로 Streamable HTTP와 stdio를 제공한다. MCP가 반환하는 값도 웹 콘솔과 같은 레지스트리와 판정 코드를 읽는다.

| 도구 | 반환값 |
|---|---|
| `list_targets` | 대상 ID, 모델 목록, 최근 연결 상태 |
| `inspect_target` | 관측 표본, 모델별 게이트웨이 사용량·정책, 실행기와 최근 비교 이력 |
| `diagnose_target` | 특정 대상·모델의 관측 근거, 비교 가설 및 목표 지표 |
| `plan_optimization` | 가설의 기준·후보별 고정 인자 또는 외부 엔진 준비 조건 |

**Claude Desktop 등 로컬 stdio 클라이언트**는 아래처럼 프로젝트의 가상환경을 지정한다. `PYTHONPATH`에 저장소 절대경로를 지정해 어떤 작업 폴더에서도 모듈을 찾도록 한다.

~~~json
{"mcpServers":{"pit-droid":{"command":"/absolute/path/pit-droid/.venv/bin/python","args":["-m","console.mcp_tools"],"env":{"PYTHONPATH":"/absolute/path/pit-droid","PIT_CONSOLE_URL":"http://127.0.0.1:8787","PIT_ADMIN_TOKEN":"YOUR_LOCAL_CONSOLE_TOKEN"}}}}
~~~

**원격 MCP** 경로는 `/mcp`다. 직접 HTTP 클라이언트에서는 `PIT_MCP_TOKEN`을 별도로 정해 Bearer 헤더로 전달한다. 공개 호스트 이름을 사용할 때 `PIT_MCP_HOSTS`에 프록시가 전달하는 실제 Host(필요시 포트 포함)를 등록한다. HTTP SDK로 직접 연결하거나, ChatGPT에서는 조직에서 지원하는 Secure MCP Tunnel 또는 인증된 HTTPS 경로를 사용한다. Claude의 원격 커넥터도 클라이언트가 접근 가능한 경로와 지원 인증 방식을 준비해야 한다. 서비스에는 OAuth 발급기가 내장돼 있지 않다. OAuth를 요구하는 클라이언트에는 기존 사내 OAuth 게이트웨이에서 토큰을 검증하고 허가된 `/mcp` 요청만 내부 Bearer로 전달한다. 운영 토큰에는 등록·삭제 권한이 있어 원격 커넥터에 전달할 때는 분리된 MCP 토큰을 사용한다. [ChatGPT 연결](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt) · [Claude 연결](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)

## 설계에 반영한 제품과 구현

| 참고 | 가져온 방식 | Pit Droid에서 이어지는 작업 |
|---|---|---|
| [Open WebUI](https://github.com/open-webui/docs/blob/main/docs/ecosystem/computer/ai/connect-a-model.md) | 연결별 API 규격·주소·모델 발견, 현재 모델을 유지하는 대화 | 질문할 때마다 대상과 모델을 전달하고 대상별 대화 이력을 분리 |
| [LiteLLM](https://docs.litellm.ai/docs/proxy/health) | 게이트웨이에서 제공사 연결 상태와 추론 요청을 관측 | 목록 조회와 실제 호출 지연을 구분하고 모델별 출력 정책 적용 |
| [Prometheus Python client](https://github.com/prometheus/client_python) · [공식 MCP SDK](https://github.com/modelcontextprotocol/python-sdk) | 메트릭 파서와 MCP 프로토콜·전송 구현을 라이브러리로 사용 | 같은 관측에서 앱 품질 기준이 포함된 Pit Droid 비교 계획을 도출 |

초기 버전은 사내 단일 운영팀용이다. 여러 조직의 데이터 격리·사용자별 RBAC·외부 과금과 장기 시계열 저장은 별도 운영 설계가 필요하다. 운영팀과 추론 호출 클라이언트를 나눌 때는 `PIT_GATEWAY_TOKEN`을 별도로 지정한다. SQLite DB와 판정서 디렉터리를 함께 백업한다.
