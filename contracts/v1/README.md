# 업무별 전후 비교 계약 v1

[JSON Schema](trial-decision.schema.json) · [채택](examples/pass.json) · [기각](examples/reject.json) · [보류](examples/hold.json)

업무 담당자의 첫 화면은 Agent별 검토 대기 변경 목록. 최우선 항목은 기존 정답의 회귀. 다음으로 SLO 위반 요청 비중, 영향 범위, 실험 비용 순으로 검토. 자료 부족 시 다음 측정 조건과 함께 보류.

| 키 | 생성 주체와 의미 |
|---|---|
| agent_version, case_id | B에서 업무 버전과 재생 문항·반복 식별. 기준·후보에 같은 값 사용 |
| trace_id, steps[].deployment_id | B에서 요청 trace와 실제 모델 호출 순서를 기록. 한 배포를 여러 Agent가 참조 가능 |
| trial_pair_id, workload_sha256, changed_variable | D에서 전후 실행에 하나의 비교 ID 부여. 동일 입력과 변경 축 기록 |
| verdict, reason, evidence | A에서 통합 표현 관리. pass는 해당 평가셋에서의 통과, reject는 기각, hold는 자료 부족. 예시 데이터에 illustrative 표시 |

채택 예시는 [실제 요청](../../samples/enterprise/evidence/caption-cache/requests.jsonl)의 여섯 쌍에서 생성. 샘플의 배포 식별자는 단일 호스트의 모델 별칭과 revision 조합. 여러 서버에 같은 모델을 설치할 때에는 별도 배포 ID 발급. 기각·보류 파일은 소비 측 개발용 가상 사례.

파일럿 기본안은 자동 관측·가설 생성, 할당한 예산 내 격리 실행, 담당자 승인 후 운영 반영. 첫 종료 조건은 두 업무의 전후 판정, 회귀 요청 trace 열람, 같은 설정 재현. v1은 세션 간 교환 규격이며 운영 API 연동은 후속 범위.
