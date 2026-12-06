# Inference-Optimizer Console

사내 서버 한 대에 설치하는 단일 워크스페이스. GPU가 있는 추론 호스트와 콘솔 호스트는 분리 가능. 콘솔은 등록한 주소에 관측 요청을 보내고, SQLite에 연결 정보·표본·모델별 정책·변경 이력을 보관. 작업 디렉터리에 엔진 비교 로그와 판정서를 기록.

![합성 데모 서버의 GPU 사용률과 서빙 모델을 표시한 관제 개요](img/console.jpg)

**먼저 볼 대상**은 모델 목록 응답 실패, 일부 수집 항목의 오류, 대기 요청 순으로 표시. 같은 우선순위에서는 대기 요청이 많은 대상부터 배치. **상세**에서 해당 서버의 수집 시각과 리소스 확인. 성능 그래프는 선택한 대상의 최근 60회 수집값을 사용. 모델 API는 목록 응답 시간, 추론 서버는 GPU 사용률·KV 캐시·대기 요청도 선택 가능.

![프리픽스 캐시의 기준·후보 엔진 인자와 평가 조건](img/experiment-plan.jpg)

**최적화 파이프라인 → 계획 추가 → 설정 검토**에서 기법을 선택하면 기준·후보 프로필, 모델, 변경되는 엔진 옵션, 평가 지표와 기본 부하를 한 화면에서 비교. 데모 모델이 해당 프로필을 지원하면 **이 설정으로 비교 실행**으로 CPU 리허설 시작. **설정 비교 이력 → 결과 비교**에서는 종료된 실행의 판정서로부터 반복별 기준값·후보값·개선율·QA 쌍 수와 판정 사유를 조회. CPU 리허설과 GPU 실측을 결과 상단에 구분 표기.

## 운영 메뉴와 성능 리포트

[여섯 메뉴의 기획·화면 설계](design/console-navigation.md)

| 메뉴 | 첫 화면에서 수행할 작업 |
|---|---|
| Dashboard | 선택한 서버의 성능 추이, 서빙 현황, 진행 단계와 최근 활동 확인 |
| Pipeline | 대상에 적용할 기법을 19개 가설에서 선택해 계획으로 저장. 카드에서 기준·후보 프로필과 실행 조건 확인. 실행 후 판정 완료 또는 확인 필요 단계에서 리포트 열기 |
| Activity | 계획 등록, 비교 시작, 게이트웨이 정책 변경, 관측 상태 전환, 운영 메모를 유형별로 조회. 메모는 선택한 대상에 저장 |
| Reports | 대상 → 비교 실행 → 반복 회차 선택. 후보의 TTFT P95·TPOT P95·E2E P95·출력 토큰/초를 같은 회차 기준값과 비교. 품질 통과율·회귀 건수·판정 사유 확인 후 판정서 다운로드 |
| Integrations | 추론 서버·모델 API 등록, 기존 대상 관리, MCP 클라이언트 연결 정보 조회 |
| Settings | 브라우저별 시작 화면과 자동 갱신 변경, 운영 토큰 입력, 서버 수집 주기 조회 |

![반복 회차의 기준·후보 속도와 품질 판정을 함께 보여주는 성능 리포트](img/performance-report.jpg)

리포트의 변화율은 (후보 − 기준) / 기준. 지연은 감소, 처리량은 증가가 개선 방향. 품질은 동일 QA의 정답·근거 통과율과 %p 차이로 표시. 두 환경의 시간 지표는 동일 실행 내부에서만 비교. CPU 리허설에서 클라이언트 E2E는 기록되며 엔진 TTFT·TPOT·출력 토큰/초는 미측정일 수 있음. 대시보드·활동·리포트의 비교 이력은 선택 대상 최근 20회 기준.

오른쪽 아래 진단 버튼은 모든 메뉴에서 동일한 대상·모델 대화로 연결. 질문을 선택하면 관측 근거를 조회하고, 정책 적용과 비교 실행은 별도 버튼에서 확인.

## 모델 벤치마크와 기술 백서

**모델 비교 → 공개 벤치마크**에서 DeepSeek-R1 공개 평가에 함께 수록된 6개 모델을 비교. 지표를 바꾸면 순위와 점수 표, 기준·비교 모델 간 차이(%p)가 함께 갱신. 원본의 Pass@1 점수를 사용. **내 서빙 모델**에서는 선택한 서버를 경유한 사용량, 기준·후보 비교 판정과 출력 정책을 확인. [공개 평가 원자료](https://huggingface.co/deepseek-ai/DeepSeek-R1#distilled-model-evaluation)

![동일한 GPQA 평가에서 기준·비교 모델의 점수와 순위를 조회하는 화면](img/model-benchmark.jpg)

**기술 백서**에서 이론 4편, 적용 가이드 2편, CPU 리허설 기록 1편으로 시작. 제안된 적용 조건과 실행 후 판정 근거를 문서 분류로 구분. 프리픽스 캐시 실습은 원리 → 반복 문서 QA → 판정 보류 사유 순서로 열람. 검색은 제목과 본문에 적용되고 각 문서는 고유 링크를 제공.

**문서 등록**에서 분류와 UTF-8 Markdown 파일(최대 256 KiB)을 선택. 첫 줄은 `# 제목`, 이어지는 문단은 목록 요약, `##` 제목은 본문 차례로 표시. 등록 글은 이 워크스페이스의 SQLite에 보관되며 콘솔 사용자들이 함께 열람. 내장 원고는 `console/whitepaper`에서 관리.

![이론·실습·검증 기록을 찾고 새 문서를 등록하는 기술 백서](img/study-wiki.jpg)

[레퍼런스 4종의 화면별 측정값과 디자인 적용 근거](design/ui-reference.md)

## 설치하고 첫 연결 만들기

**Docker Compose**에서는 저장소 루트에서 다음을 실행. 생성한 값을 현재 탭의 ‘접속 설정’에 입력. 사내 사용자를 받으려면 내부 HTTPS 프록시에서 8787로 전달. 콘솔은 한 프로세스로 운용.

~~~bash
export INFERENCE_OPTIMIZER_ADMIN_TOKEN="$(openssl rand -hex 32)"
docker compose up -d --build
printf '%s\n' "$INFERENCE_OPTIMIZER_ADMIN_TOKEN"
~~~

브라우저에서 **http://127.0.0.1:8787** 열기. 기본 포트는 호스트의 루프백에 바인딩. 컨테이너에서 바라보는 `localhost`는 컨테이너 자신이므로 원격 GPU는 사내 DNS 이름이나 접근 가능한 IP로 등록. `optimizer-data` 볼륨에 상태를 유지. 망 분리 환경은 외부 빌드 환경에서 `docker compose build` 후 이미지를 사내 레지스트리로 반입하고 해당 이미지로 실행. UI의 스크립트·스타일·이미지는 이미지 안에 포함.

기존 설치를 이전할 때는 이전 Compose 서비스를 중지하고, 사용하던 데이터 볼륨의 실제 이름을 `INFERENCE_OPTIMIZER_DATA_VOLUME`으로 지정. 기존 설정의 `PIT_` 접두사를 `INFERENCE_OPTIMIZER_`로 바꾸고 동일한 토큰과 자격 증명을 사용. 기존 볼륨의 SQLite 파일은 그대로 읽음.

**Python으로 직접 실행**할 때는 Python 3.12 환경에서 아래 명령을 사용. 기본 데이터 경로는 `runs/console`. 토큰 미설정 시 서버는 클라이언트와 Host가 모두 루프백인 요청만 수신.

~~~bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r console/requirements.txt
.venv/bin/python -m uvicorn console.app:create --factory --host 127.0.0.1 --port 8787 --no-proxy-headers
~~~

**데모 연결 → 진단 대화 → 병목 진단 → CPU 비교 실행** 순으로 눌러 확인. 데모는 합성 A100과 Qwen 모델 두 개를 제공. 콘솔은 실제 수집기·진단·비교 경로를 이용. CPU 비교의 품질·성능 판정은 보류하고, 최적화 화면에 판정서를 기록.

## 무엇을 등록하고 무엇을 읽는가

| 대상 | 자동 수집 | 관측 해석 |
|---|---|---|
| OpenAI 호환 모델 API, LiteLLM gateway | Base URL의 `/models`, 모델 ID, HTTP 상태, 목록 응답 시간 | 카탈로그 응답과 실제 생성 지연은 별개. 생성 요청 지표와 정책은 Inference-Optimizer 게이트웨이를 통과하는 요청에서 수집. |
| Anthropic API | `/v1/models`, 커서 기반 모델 목록과 연결 상태 | 인증 별칭에서 x-api-key와 API 버전 헤더를 구성. 기본 어댑터의 생성 중계는 OpenAI Chat Completions용. |
| vLLM·SGLang | OpenAI 호환 모델 목록, Prometheus의 프레임워크별 시계열, 제공되는 경우 버전·활성·대기 요청·KV 점유 | 수집 실패 항목을 개별 표시. 버전 또는 엔진 식별 근거가 없으면 미확인으로 표시. |
| Ollama | OpenAI 호환 모델 카탈로그, `/api/ps` 상주 모델, `/api/version` | 사용 가능한 모델과 현재 메모리에 적재된 모델을 구분. |
| 추론 호스트 | 등록 시 같은 호스트의 Node Exporter(9100), DCGM Exporter(9400)를 탐색. 등록 창에서 주소를 바꾸거나 자동 수집을 끌 수 있음. | CPU 논리 코어 수·두 표본 사이의 CPU 사용률·RAM 총량/가용량, GPU 종류·사용률·사용 VRAM을 해당 exporter가 제공할 때 표시. |

예를 들어 `http://gpu-01:8000`을 등록하면 `/v1/models`와 엔진 계측 경로를 조회. CPU·GPU 수집기는 해당 호스트나 클러스터에 사전 설치 필요. 콘솔이 exporter 설치나 SSH 로그인을 수행할 필요는 없음. 최근 240회 표본을 보존하며 기본 수집 간격은 30초. [vLLM Metrics](https://docs.vllm.ai/en/stable/usage/metrics/) · [Node Exporter](https://github.com/prometheus/node_exporter) · [DCGM Exporter](https://github.com/NVIDIA/dcgm-exporter) · [Ollama 상주 모델](https://docs.ollama.com/api/ps)

인증이 필요한 API는 콘솔 프로세스의 `INFERENCE_OPTIMIZER_CREDENTIALS`에 JSON으로 구성. 예를 들어 `{"provider-a":{"base":"https://api.openai.com/v1","key":"YOUR_PROVIDER_KEY"}}`를 설정하고 등록 창에는 별칭 `provider-a`만 입력. 별칭은 지정한 Base URL에만 사용 가능. 별도 exporter에는 모델 API 키를 전송하지 않음.

## 진단 대화에서 변경을 적용하는 두 경로

**1. 게이트웨이 정책.** 모델을 선택한 뒤 “출력 한도 512 적용”을 입력하고 제안 버튼을 선택. 애플리케이션은 OpenAI 호환 클라이언트의 base URL을 `http://콘솔:8787/v1/<대상 ID>`로 지정. 대상 ID는 MCP의 `list_targets` 또는 `GET /api/inventory`에서 확인 가능. 실제 호출 경로는 `POST /v1/<대상 ID>/chat/completions`. 요청에서 더 작은 한도를 지정하면 그 값을 유지. 모델에 맞춰 등록 창에서 `max_tokens`와 `max_completion_tokens` 중 하나를 선택. “출력 한도 해제”로 되돌릴 수 있음. 게이트웨이는 비스트리밍 요청의 건수·오류 수·출력 토큰·최근 완료 지연을 기록. 제공사에 직접 보낸 요청은 집계 불가.

**2. 서빙 설정 A/B.** 진단 대화가 제시하는 가설은 기존 `tune` 엔진을 사용. GPU에서 실행할 때는 **전용 GPU가 있는 Linux 호스트**에서 콘솔을 네이티브로 시작. 기존 프로젝트와 동일한 vLLM 버전(0.32.0), 모델 가중치 접근, 여유 VRAM이 필요. 콘솔 시작 전에 다음 값을 지정.

~~~bash
export INFERENCE_OPTIMIZER_TUNING_BASE=http://gpu-01:8000/v1
export INFERENCE_OPTIMIZER_TUNING_DEVICE=A100-80GB
export INFERENCE_OPTIMIZER_TUNING_GPU=1
~~~

`INFERENCE_OPTIMIZER_TUNING_BASE`는 등록한 주소와 일치 필요. `INFERENCE_OPTIMIZER_TUNING_GPU`는 **이 호스트에서 비교 전용으로 확보한 CUDA 장치**. 해당 서버와 지원 모델을 선택하면 채팅에 “전용 GPU에 두 설정 적용·비교” 버튼이 생성. 버튼을 누르면 현재 콘솔 호스트에서 격리된 포트에 기준·후보 서버를 교대로 띄우고 2회 반복. 결과는 최적화 화면에서 다운로드. 실측을 통과한 경우 Autobuild 파일도 제공. 모델 프로필의 체크포인트와 실행 계획은 실행 전 ‘비교 계획 보기’에서 확인. 운영 트래픽의 승격·배포는 [Autobuild 적용 절차](autobuild.md)를 따름. 일반 Compose 설치에서는 원격 서버의 프로세스를 재시작하거나 GPU를 점유하지 않음.

연결 상태, 서버 지표와 가설 추천은 기본 내장 규칙으로 사용 가능. 자유 대화에는 `INFERENCE_OPTIMIZER_AGENT_BASE`, `INFERENCE_OPTIMIZER_AGENT_MODEL`, 필요시 `INFERENCE_OPTIMIZER_AGENT_KEY`로 별도 OpenAI 호환 운영 LLM을 연결. 질문·대화 이력·선택 대상 관측값이 이 주소로 전달. 폐쇄망이면 사내 모델 주소를 사용. 대화에서 제안한 변경은 대상·모델에 연결된 적용 버튼을 거쳐 실행.


![데모 모델의 진단 대화](img/diagnostics.jpg)

## MCP 연결

공식 Python MCP SDK로 Streamable HTTP와 stdio를 제공. MCP가 반환하는 값도 웹 콘솔과 같은 레지스트리와 판정 코드를 확인.

| 도구 | 반환값 |
|---|---|
| `list_targets` | 대상 ID, 모델 목록, 최근 연결 상태 |
| `inspect_target` | 관측 표본, 모델별 게이트웨이 사용량·정책, 실행기와 최근 비교 이력 |
| `diagnose_target` | 특정 대상·모델의 관측 근거, 비교 가설 및 목표 지표 |
| `plan_optimization` | 가설의 기준·후보별 고정 인자 또는 외부 엔진 준비 조건 |

**Claude Desktop 등 로컬 stdio 클라이언트**는 아래처럼 프로젝트의 가상환경을 지정. `PYTHONPATH`에 저장소 절대경로를 지정해 어떤 작업 폴더에서도 모듈을 탐색 가능.

~~~json
{"mcpServers":{"inference-optimizer":{"command":"/absolute/path/Inference-Optimizer/.venv/bin/python","args":["-m","console.mcp_tools"],"env":{"PYTHONPATH":"/absolute/path/Inference-Optimizer","INFERENCE_OPTIMIZER_CONSOLE_URL":"http://127.0.0.1:8787","INFERENCE_OPTIMIZER_ADMIN_TOKEN":"YOUR_LOCAL_CONSOLE_TOKEN"}}}}
~~~

**원격 MCP** 경로는 `/mcp`. 직접 HTTP 클라이언트에서는 `INFERENCE_OPTIMIZER_MCP_TOKEN`을 별도로 정해 Bearer 헤더로 전달. 공개 호스트 이름을 사용할 때 `INFERENCE_OPTIMIZER_MCP_HOSTS`에 프록시가 전달하는 실제 Host(필요시 포트 포함)를 등록. HTTP SDK로 직접 연결하거나, ChatGPT에서는 조직에서 지원하는 Secure MCP Tunnel 또는 인증된 HTTPS 경로를 사용. Claude의 원격 커넥터도 클라이언트가 접근 가능한 경로와 지원 인증 방식을 준비 필요. 서비스에는 OAuth 발급기가 내장돼 있지 않음. OAuth를 요구하는 클라이언트에는 기존 사내 OAuth 게이트웨이에서 토큰을 검증하고 허가된 `/mcp` 요청만 내부 Bearer로 전달. 운영 토큰에는 등록·삭제 권한이 있어 원격 커넥터에 전달할 때는 분리된 MCP 토큰을 사용. [ChatGPT 연결](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt) · [Claude 연결](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)

## 설계에 반영한 제품과 구현

| 참고 | 가져온 방식 | Inference-Optimizer에서 이어지는 작업 |
|---|---|---|
| [Open WebUI](https://github.com/open-webui/docs/blob/main/docs/ecosystem/computer/ai/connect-a-model.md) | 연결별 API 규격·주소·모델 발견, 현재 모델을 유지하는 대화 | 질문할 때마다 대상과 모델을 전달하고 대상별 대화 이력을 분리 |
| [LiteLLM](https://docs.litellm.ai/docs/proxy/health) | 게이트웨이에서 제공사 연결 상태와 추론 요청을 관측 | 목록 조회와 실제 호출 지연을 구분하고 모델별 출력 정책 적용 |
| [Prometheus Python client](https://github.com/prometheus/client_python) · [공식 MCP SDK](https://github.com/modelcontextprotocol/python-sdk) | 메트릭 파서와 MCP 프로토콜·전송 구현을 라이브러리로 사용 | 같은 관측에서 앱 품질 기준이 포함된 Inference-Optimizer 비교 계획을 도출 |

초기 버전은 사내 단일 운영팀용. 여러 조직의 데이터 격리·사용자별 RBAC·외부 과금과 장기 시계열 저장은 별도 운영 설계가 필요. 운영팀과 추론 호출 클라이언트를 나눌 때는 `INFERENCE_OPTIMIZER_GATEWAY_TOKEN`을 별도로 지정. SQLite DB와 판정서 디렉터리를 함께 백업.
