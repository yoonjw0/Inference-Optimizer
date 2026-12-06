---
name: pit-droid-review
description: Pit Droid 저장소에서 A·B·D 세션의 변경을 검토하고 테스트된 커밋을 main에 통합할 때 사용.
---

현재 PR의 base SHA와 head SHA 확보. 전체 diff와 기존 호출 경로를 읽고 독립 검토자에게 해당 범위 전달. 담당 경로는 .github/scripts/review.py 참조. 다른 세션의 미커밋 파일 수정 금지.

업무별 품질 회귀, 근거 trace의 출처, 동일 워크로드·장비 조건, 실제 측정과 예시의 구분, 출력 계약 호환 여부 검토. 발견 사항마다 파일·재현 조건·사용자 영향 기록. 중대한 결함은 수정·재검증 후 통합. 숫자나 도표 변경 시 원자료와 렌더링 대조.

커밋 → 원격 브랜치 push → main 대상 PR 순서. main이 앞서면 최신 main을 작업 브랜치에 병합하고 충돌한 담당 코드와 테스트 재검토. 동일 head SHA에서 verify와 contract-review 통과 확인. 저장소 소유자가 승인한 A·B·D 세션 PR만 해당 SHA를 지정해 자동 병합 예약. 외부 PR 병합은 별도 권한 필요. 검사 실패 시 해당 브랜치에서 수정 후 반복. 병합 후 main SHA와 다음 세션에 필요한 계약 변경 기록.
