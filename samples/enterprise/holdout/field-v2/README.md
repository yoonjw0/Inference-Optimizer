# 같은 질문, 다른 근거

| F17 · 착륙 다리와 회전날 | F29 · 바퀴 달린 차체 하부 |
|---|---|
| ![착륙 다리로 지지된 장비](inputs/F17.jpg) | ![여러 바퀴로 지지된 장비](inputs/F29.jpg) |

**확인할 결정** · 출장 문서와 현장 사진에 답하는 두 Agent가 Qwen 답변 모델을 공유. Q4_K_M에서 Q2_K로 교체할 때 기존에 맞힌 질문의 답과 출처를 유지하는지 확인.

| 고정한 업무 입력 | 같은 질문으로 기대하는 차이 | 근거 부족 문항 |
|---|---|---|
| [Delta 규정](inputs/R41.md) / [Cedar 규정](inputs/R58.md) | 택시비 36 / 52 USD, 영수증 기한 9 / 14일 | 예외 승인자 미기재 |
| F17 / F29 실사진 | 착륙 다리 / 바퀴, 회전날 보임 / 안 보임 | 정비 승인번호 식별 불가 |

두 자료마다 근거 있는 질문 2개와 근거 없는 질문 1개. 양쪽에 동일 문항·검색어·사진·판독 지시문·비전 배포 적용. 업무별 답변 장애와 사진 판독 장애를 포함한 503 주입 3건 별도. 자료·문항·정답·허용 표현을 실행 전 커밋 84b09cf에 고정. 기존 탐색 문항과 사진 미재사용. 문서는 가상 출장 규정. 사진은 NASA/JPL-Caltech의 [PIA24547](https://images.nasa.gov/details/PIA24547), [PIA24548](https://images.nasa.gov/details/PIA24548). 촬영 대상의 육안 식별용 자료.

**채점** · 답과 출처를 각각 기록. 두 값 모두 일치할 때 업무 통과. 근거가 없으면 UNKNOWN 및 빈 출처 요구. 숫자·단위와 허용한 동의어는 정답표에 명시. 질문에 있는 선택지를 그대로 반복하면 오답. 기존 통과가 실패로 바뀐 문항이 있으면 기각. 개별 지표는 '맞힌 금액의 출처를 잃은 경우'와 '사진을 틀리게 읽은 경우'를 구분.

## CPU 실측 결과

| 두 업무 | 답·출처 모두 통과 (기존 → 후보) | 기존 통과 중 회귀 |
|---|---:|---:|
| 출장 | 3/6 → 0/6 | 3 |
| 설비 | 0/6 → 2/6 | 0 |

**Q2_K 교체 기각.** 출장 금액·기한 4건은 두 모델 모두 정답. 후보는 출처를 4건 모두 틀려 기존 통과 3건 회귀. 설비에서 후보는 회전날이 보이는지 두 사진 모두 yes로 답해 F17만 우연히 기대값과 일치. 따라서 개별 점수 2/6을 두 사진의 판별 성공으로 해석할 수 없음. 근거 부재 4건은 양쪽 모두 답·출처 동시 통과 0건. 주입 장애는 양쪽 모두 3/3. 고정 사진 2장·규정 2건의 소규모 비교이며 비용·처리량은 미측정.

[요청별 실측](../../evidence/field-v2/requests.jsonl) · [업무별 집계](../../evidence/field-v2/summary.json) · [v1 판정](../../evidence/field-v2/decision.json)

## 재생

서버·revision·스레드·컨텍스트 설정은 [기존 재현 절차](../README.md#재현)와 동일. 저장소 루트에서 실행. 단일 worker, 업무 예열 0회, 응용 캐시 비활성, 조건 순서 교대. HTML은 기록된 run에서 재생성 가능.

```bash
python3 -m samples.enterprise.holdout --suite field-v2 --config samples/enterprise/holdout/q4-config.json \
  --candidate-text samples/enterprise/holdout/q2-text.json --out runs/field-v2
python3 -m samples.enterprise.holdout.field_report runs/field-v2 runs/field-v2/review.html
```
