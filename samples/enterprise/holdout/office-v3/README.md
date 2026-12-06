# 7개 업무 Agent의 공유 모델 교체 검사

모델 엔드포인트 하나를 바꿀 때 어떤 업무 판단이 달라지는지 확인하는 로컬 샘플. 업무별 질문 API와 재생용 평가셋 제공. 입력은 가상 업무 기록과 공개 사진. 지급·출고·배포 등 실거래 연동은 범위 밖.

| 업무 | 실무자가 확인할 판단 | 근거의 차이 | 확인 불가 항목 |
|---|---|---|---|
| 출장 정산 | 택시비 상한·영수증 제출 기한 | Delta와 Cedar의 지역 규정 | 예외 승인자 |
| 설비 사진 점검 | 지면 지지 방식·회전날 유무 | 착륙 장비와 차륜 장비의 사진 | 정비 승인번호 |
| 매입 대금 지급 | 재무팀의 지급 검토 | 청구 48개, 검수 48개 또는 47개 | 실제 이체번호 |
| 창고 출고 | 물류팀의 출고 할당 | 60개 주문에 가용 재고 60개 또는 59개 | 운송장 번호 |
| 수리 보증 접수 | 서비스센터의 접수 분류 | 같은 구매 후 18개월이라도 사용 중 낙하 파손 여부가 다름 | 최종 수리비 |
| IT 장애 배정 | 서비스데스크의 초기 장애 등급 | 전체 지점 주문 불가 시 수기 주문 가능 여부 | 실제 복구 시각 |
| 운영 변경 심사 | 변경 관리자의 배포 창 진입 판단 | 승인 완료 후 롤백 검증 완료 또는 미완료 | 배포 후 실제 오류율 |

기존 출장·설비 15건은 동일 조건의 회귀 추적에 재사용. 신규 5개 업무는 업무별 별도 검색 인덱스, 처리 기준 문서 1건, 서로 반대 판정이 필요한 접수 기록 2건으로 구성. 각 기록에서 판정과 미기재 사항을 각각 질문. 유사 전표도 검색 후보에 포함될 수 있어 요청에 명시된 건의 근거를 선별해야 함.

총 40건(품질 32, 주입 장애 8). 신규 업무의 판정 통과 기준은 지정된 출력 코드와 정확한 규정·해당 기록 두 파일 인용. 인용 순서 무관. 자료에 없는 질문은 UNKNOWN과 빈 출처 요구. 문장형 답변은 의미가 비슷하더라도 코드 일치 점수에서 실패할 수 있어 원본 답과 출처 점수를 별도 기록. 텍스트 모델 장애는 7개 업무 모두, 비전 장애는 설비에도 주입.

## 실측 결과

교체 기각. 기존 통과 → 후보 실패 5건(출장 출처 3건, 변경 후 오류율을 묻는 근거 부재 질문 2건). 답·출처 동시 통과는 기존 5/32, 후보 2/32. 설비 2건은 후보에서 개선. 주입 장애는 양쪽 모두 8/8 처리. 작은 로컬 모델의 특정 업무 양식 평가이며 실제 기업의 운영 품질과 비용은 미측정.

## 실행

저장소 루트 기준. 가중치·서버 옵션은 [기존 재현 절차](../README.md#재현) 참조. 기준 텍스트 18791, 비전 18792, 후보 텍스트 18793. 이번 샘플은 Apple Silicon CPU, Qwen2.5-0.5B Q4_K_M → Q2_K. 두 조건의 비전 모델은 SmolVLM-256M으로 고정.

```bash
python3 -m samples.enterprise.holdout --suite office-v3 \
  --candidate-text samples/enterprise/holdout/q2-text.json --out runs/office-test
python3 -m samples.enterprise.holdout.office_report runs/office-test runs/office-test/review.html
```

위 평가 명령은 교체 기각 시 종료 코드 1, 보류 시 2. 두 경우 모두 실행 결과 기록.

```bash
INFERENCE_OPTIMIZER_SAMPLE_CONFIG=samples/enterprise/holdout/office-v3/agents.json \
  python3 -m uvicorn samples.enterprise.api:app --host 127.0.0.1 --port 8793
curl -s http://127.0.0.1:8793/agents/invoice-review/ask \
  -H 'Content-Type: application/json' -d '{"question":"AP702 지급 판정은?","query":"AP702 입고 대조"}'
```

[업무 등록값](agents.json) · [질문·기대값](cases.jsonl) · [실측 원자료](../../evidence/office-v3/requests.jsonl) · [교체 판정](../../evidence/office-v3/decision.json)
