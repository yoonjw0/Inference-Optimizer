# 업무별 전후 비교 계약 v1

[JSON Schema](trial-decision.schema.json) · [채택](examples/pass.json) · [기각](examples/reject.json) · [보류](examples/hold.json)

이 규격은 같은 문항을 두 설정에서 실행한 결과를 요청 단위로 연결한다. 판정서를 읽는 도구는 회귀가 발생한 문항에서 기준·후보 응답과 각 모델 호출을 추적할 수 있다.

| 키 | 생성 주체와 의미 |
|---|---|
| agent_version, case_id | 평가 러너가 업무 버전과 재생 문항·반복 식별. 기준·후보에 같은 값 사용 |
| trace_id, steps[].deployment_id | 각 실행에서 요청 trace와 실제 모델 호출 순서를 기록. 한 배포를 여러 Agent가 참조 가능 |
| trial_pair_id, workload_sha256, changed_variable | 비교 러너가 전후 실행에 하나의 비교 ID 부여. 동일 입력과 변경 축 기록 |
| verdict, reason, evidence | 판정 결과와 근거의 종류. pass는 해당 평가셋에서의 통과, reject는 기각, hold는 자료 부족. 예시 데이터에 illustrative 표시 |

채택 예시는 [실제 요청](../../samples/enterprise/evidence/caption-cache/requests.jsonl)의 여섯 쌍에서 생성. 샘플의 배포 식별자는 단일 호스트의 모델 별칭과 revision 조합. 여러 서버에 같은 모델을 설치할 때에는 별도 배포 ID 발급. 기각·보류 파일은 소비 측 개발용 가상 사례.

[공유 모델 교체 실측 판정서](../../samples/enterprise/evidence/shared-text-holdout/decision.json)에는 두 설정에서 채점한 품질 문항이 들어간다. 주입한 장애의 처리 결과는 같은 디렉터리의 요청 로그와 집계에 기록한다.
