# Pit Droid

여러 업무 Agent가 모델을 공유하는 환경에서, **어느 호출을 먼저 바꿔야 하는지** 판단하는 온프레미스 추론 최적화 도구입니다. 같은 업무 요청을 두 설정에 재생해 답변·출처·지연을 비교하고, 채택하거나 기각한 이유를 요청 trace에 남깁니다.

[설치](docs/console.md) · [두 Agent 실행하기](samples/enterprise/README.md) · [최적화 기법](docs/catalog.md) · [MCP 연결](docs/console.md#mcp-연결)

## 같은 사진을 두 번 읽을 필요가 있을까?

출장 규정 Agent와 설비 점검 Agent가 텍스트 모델을 공유합니다. 설비 점검은 사진을 비전 모델에 보낸 뒤 그 결과로 답합니다.

```mermaid
flowchart LR
  P["출장 규정"] --> R["규정 검색"]
  R --> Q["Qwen · 답변 생성"]
  I["설비 점검"] --> V["SmolVLM · 사진 판독"]
  V --> Q
```

같은 트레이에서 두 가지 색을 물었는데 기존 모델은 주황색만 답했습니다. 판독 지시문을 바꿔 회색까지 읽게 한 뒤, 같은 사진을 다시 받았을 때 판독 결과를 재사용했습니다.

| 한 번에 바꾼 조건 | 기준 | 후보 |
|---|---:|---:|
| 비전 지시문 변경 · 답과 출처가 맞은 요청 | 2 / 6 | **6 / 6** |
| 지시문 고정 후 같은 사진의 판독 결과 재사용 · 비전 호출 | 4회 | **2회** |
| 재사용 전후 · 답과 출처가 맞은 요청 | 6 / 6 | **6 / 6** |

Qwen과 SmolVLM을 Apple Silicon CPU에서 실제 호출한 결과입니다. 질문 3개를 두 번 재생했습니다. 재사용 전후 전체 요청의 중앙 지연은 336.3ms와 330.5ms였습니다. 이 사례에서 확인한 효과는 답의 품질을 유지하면서 비전 호출 두 번을 생략한 것입니다. [지시문 변경 보고서](samples/enterprise/evidence/caption-prompt/report.md) · [판독 재사용 보고서](samples/enterprise/evidence/caption-cache/report.md)

## 시작하기

Docker Compose가 있는 호스트에서 실행합니다.

```bash
git clone https://github.com/yoonjw0/pit-droid.git
cd pit-droid
export PIT_ADMIN_TOKEN="$(openssl rand -hex 32)"
docker compose up -d --build
```

브라우저에서 `http://127.0.0.1:8787`을 열고 **접속 설정**에 생성한 토큰을 입력합니다. **대상 등록**으로 서버나 모델 API를 연결하거나, **데모 연결**로 GPU 없이 수집·진단·판정서 작성을 확인할 수 있습니다. [설치 및 인증 설정](docs/console.md)

## 내 워크로드에서 설정 비교하기

같은 문서를 두고 대화가 이어질 때 prefix caching이 후속 질문의 첫 토큰 대기 시간을 줄이는지 확인하는 예입니다.

```bash
python3 pitdroid.py tune prefix-cache                       # 설정 차이와 판정 기준 확인
python3 pitdroid.py tune prefix-cache --start --device A100-80GB \
  --repeats 2 --out runs/prefix                              # 준비한 GPU에서 실행
```

판정은 `runs/prefix/decision.md`에 기록됩니다. 실서버에서 개선이 확인되고 품질·지연 기준을 통과하면 `autobuild.json`이 생깁니다. 이 파일에서 모델 revision과 엔진 인자를 복원하고, 다른 GPU나 새 문서에서 두 설정을 다시 비교할 수 있습니다. [GPU 준비와 지원 범위](docs/cli.md) · [Autobuild](docs/autobuild.md)

모델 API의 내부 GPU 상태는 제공사가 공개하는 범위에 따릅니다. 자체 서버에서는 엔진·호스트·GPU 수집기를 연결하고, 외부 API는 모델 목록의 연결 상태와 Pit Droid를 경유한 실제 요청의 오류·출력 토큰·완료 지연을 구분해 확인합니다. [수집 항목](docs/console.md)
