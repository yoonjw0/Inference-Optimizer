# 업무 Agent 두 개와 모델 호출 추적

[7개 업무 Agent 실행 · 질문 API와 공유 모델 교체 검사](holdout/office-v3/README.md)


출장 규정 Agent와 설비 점검 Agent가 Qwen 텍스트 모델을 공유. 설비 점검은 SmolVLM으로 사진을 먼저 읽고, 텍스트 모델이 근거를 인용해 답. 출장 규정 Agent도 이미지가 첨부된 요청에서는 같은 비전 단계를 실행. 입력은 저장소의 합성 문서와 PNG. 각 요청에는 agent, trace ID, 단계별 모델과 revision, 호출 시간, 토큰 사용량, 출처와 답변이 기록.

## 실행한 두 가지 변경

각 조건은 **질문 3개 × 반복 2회**. 두 반복의 조건 순서는 반대로 변경. 각 실험 전 문서·이미지 요청을 한 번씩 예열하고 응용 캐시는 조건마다 초기화. 점수는 답과 출처가 모두 맞은 건수. 이미지 문항은 orange와 gray/grey 모두를 요구.

| 바꾼 변수 | AS-IS → TO-BE | 문항 채점 | 관측과 결정 |
|---|---|---|---|
| 비전 지시문 | “두 색을 나열” → “왼쪽과 오른쪽 색을 설명” | 2/6 → 6/6 | 누락된 회색을 확인. 전체 요청 중앙 지연은 245.9 → 301.1ms. 이 샘플에서는 품질 때문에 채택 |
| 비전 결과 재사용 | 공간 지시문을 양쪽에 고정. 같은 사진을 다시 분석 → 같은 입력의 판독 결과 사용 | 6/6 → 6/6 | 비전 호출 4 → 2회, 텍스트 호출 양쪽 6회. 전체 요청 중앙 지연 336.3 → 330.5ms. 확인된 이득은 중복 호출 감소 |

첫 비교의 기존 답은 `Orange` 또는 `UNKNOWN`, 수정 후 답은 `orange, gray` 또는 `orange and gray`. 출장 규정 질문의 답과 근거는 `80000원`, `TRV00V0.md`. 파일 지문·고정 지시문·서빙 모델·revision이 일치할 때만 이미지 판독을 재사용. 새로운 질문에 대한 최종 답은 매번 생성. 파일럿은 한 조직의 한 프로세스 안에서 동작. 조직 공유 캐시를 도입할 때는 테넌트·문서 접근권·만료까지 키와 검증에 포함 필요.

두 변경은 같은 작은 질문 세트에서 탐색·측정. 새 규정·사진의 [공유 모델 교체 회귀 검사](holdout/README.md)는 별도 실행. GPU 비교는 미측정. 운영비, GPU 절감률, 일반적인 속도 향상은 이 기록으로 추정 불가. [지시문 전후 요청](evidence/caption-prompt/requests.jsonl) · [재사용 전후 요청](evidence/caption-cache/requests.jsonl) · [측정 환경](evidence/environment.json)

## 재현

1. 서버 두 개를 실행할 호스트에 [llama.cpp b13024](https://github.com/ggml-org/llama.cpp/releases/tag/b13024)의 `llama-server`를 준비. [Qwen 가중치](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/tree/9217f5db79a29953eb74d5343926648285ec7e67)에서 Q4_K_M, [SmolVLM 가중치](https://huggingface.co/ggml-org/SmolVLM-256M-Instruct-GGUF/tree/b9e4379657e1450d04d02eec8e345667265b0a00)에서 Q8_0과 f16 projector를 같은 폴더에 수신. 모델 파일은 저장소에서 제외.
2. 가중치 폴더에서 아래 명령을 별도 터미널에서 실행. 측정 당시 Apple Silicon CPU 설정.

```bash
llama-server -m qwen2.5-0.5b-instruct-q4_k_m.gguf -a qwen-policy --host 127.0.0.1 --port 8791 \
  --device none --fit off --no-op-offload -ngl 0 -t 4 -c 4096 -np 1
```

```bash
llama-server -m SmolVLM-256M-Instruct-Q8_0.gguf --mmproj mmproj-SmolVLM-256M-Instruct-f16.gguf \
  --no-mmproj-offload -a smolvlm-inspection --host 127.0.0.1 --port 8792 \
  --device none --fit off --no-op-offload -ngl 0 -t 4 -c 4096 -np 1
```

3. 저장소 루트에서 실행. 다른 OpenAI 호환 엔드포인트는 [설정](config.json)을 복사해 `--config FILE`을 하위 명령 앞에 지정. 인증에는 각 모델의 `key_env`에 환경변수 이름을 지정.

```bash
python3 -m samples.enterprise ask policy-qa "What is the lodging allowance for TRV00?" --query TRV00V0
python3 -m samples.enterprise ask inspection "Which colors are visible?" --query tray --image tray.png
python3 -m samples.enterprise compare --change caption-prompt --out runs/spatial-prompt
python3 -m samples.enterprise compare --change caption-cache --out runs/reuse-caption
```

각 비교 디렉터리의 `report.md`에서 전후 지표와 회귀 건수, 다음 검증 후보를 확인. 모델 호출에 실패한 요청도 trace에 기록. `hold`는 비교가 완료되었지만 후보가 샘플 판정 기준을 충족하지 못했다는 뜻. 비교 밖에서 모델을 교체하면 모델 파일·revision·장비와 서빙 설정도 새 측정에 기록.

### HTTP로 질문하기

콘솔 의존성이 설치된 환경에서 `.venv/bin/python -m uvicorn samples.enterprise.api:app --host 127.0.0.1 --port 8793`으로 샘플 API 기동. `GET /agents`는 호출 구조를, `POST /agents/{name}/ask`는 답변·출처·모델별 span을 반환. 브라우저에서 `http://127.0.0.1:8793/docs`로 두 Agent에 직접 질문 가능.

```bash
curl -s http://127.0.0.1:8793/agents/inspection/ask -H 'Content-Type: application/json' \
  -d '{"question":"Which colors are visible on the tray?","query":"tray","image":"tray.png"}'
```
