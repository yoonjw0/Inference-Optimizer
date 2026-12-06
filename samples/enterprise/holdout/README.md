# 공유 답변 모델 교체 회귀 검사

[새 평가 · 같은 질문에 문서와 사진만 바꾼 결과](field-v2/README.md)


**Qwen2.5-0.5B Q4_K_M → Q2_K 기각.** 출장 예약 기한은 두 조건 모두 8일로 정답. 후보의 출처는 `[NORTH.md]`, 요구한 파일명은 `NORTH.md`. 기존 정답 1건 회귀. 설비 점검에서 두 사진의 대상과 파일명은 양쪽 모두 일치.

| 업무 | 평가 입력 | 정답·출처 일치 (기준 → 후보) | 주입한 장애 처리 (기준 → 후보) |
|---|---|---|---|
| 출장 규정 | 새 지역별 규정 2건, 문서에 없는 승인자 | 1/3 → 0/3 | 1/1 → 1/1 |
| 설비 점검 | 발사체·카메라 사진 2장, 사진에 없는 정비 승인번호 | 2/3 → 2/3 | 2/2 → 2/2 |

정답과 출처 파일명이 함께 일치해야 통과. 근거 없는 질문은 `UNKNOWN`과 빈 출처 요구. 두 모델 모두 사진에 없는 정비 승인번호에 `UNKNOWN`과 사진 파일명을 반환해 실패. 기존 Agent 지시문에는 근거 부재 시 빈 출처를 요구하는 문구가 없어, 다음 검증 항목은 해당 규칙을 명시한 뒤 새 질문으로 재평가.

[문항·정답](cases.jsonl) · [요청별 응답·단계 trace](../evidence/shared-text-holdout/requests.jsonl) · [업무별 집계](../evidence/shared-text-holdout/summary.json) · [v1 기각 근거](../evidence/shared-text-holdout/decision.json)

## 재현

1. [기존 서버 실행 예시](../README.md#재현)의 llama.cpp b13024와 고정 revision 가중치 준비. Q4_K_M과 SmolVLM은 각각 포트 18791·18792에 기동. 같은 Qwen revision의 Q2_K는 아래 명령으로 기동.
2. 저장소 루트에서 동일 문항을 기준·후보에 한 번씩 재생. 단일 worker, 문항별 조건 순서 교대, 별도 업무 예열 0회, 응용 캐시 비활성. Apple Silicon CPU, 서버당 4스레드·컨텍스트 4096·슬롯 1개. 샘플 출력은 품질 판정용.

```bash
llama-server -m qwen2.5-0.5b-instruct-q2_k.gguf -a qwen-policy-q2 --host 127.0.0.1 --port 18793 \
  --device none --fit off --no-op-offload -ngl 0 -t 4 -c 4096 -np 1
```

```bash
python3 -m samples.enterprise.holdout --config samples/enterprise/holdout/q4-config.json \
  --candidate-text samples/enterprise/holdout/q2-text.json --out runs/shared-text-v1
```

사진 원본은 scikit-image v0.24.0의 [rocket.jpg](https://github.com/scikit-image/scikit-image/blob/v0.24.0/skimage/data/rocket.jpg)와 [camera.png](https://github.com/scikit-image/scikit-image/blob/v0.24.0/skimage/data/camera.png). 실행 시 SHA-256을 확인하고 원본 이름이 정답을 노출하지 않도록 이름 변경. 폐쇄망은 두 원본을 넣은 폴더를 `--photo-dir`로 지정. 정답 파일은 검색 인덱스에서 제외.

장애 3건은 클라이언트에서 지정 호출에 HTTP 503을 주입하고 최종 답변 미생성 여부를 검사. 원본 trace에는 주입 여부·실패 단계·호출 모델을 기록. v1 판정 파일에는 양쪽 답변을 채점한 품질 문항만 수록. 종료 코드 0은 전 문항 통과, 1은 기존 정답 회귀, 2는 보류. 다른 서버가 같은 모델 별칭·revision을 사용하면 설정에 배포별 `deployment_id` 지정.
