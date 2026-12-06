# A · B · D 병렬 개발

세션마다 별도 worktree 및 브랜치 사용. 아래 명령은 같은 로컬 저장소에서 B를 시작하는 예. D는 경로를 ../pit-droid-d, 브랜치를 session/d/gpu-trial로 변경. 기준은 최신 origin/main.

```bash
git fetch origin main
git worktree add ../pit-droid-b -b session/b/agent-eval origin/main
```

| 세션 | 소유 범위 | 이번 통합 단위 |
|---|---|---|
| A | contracts/, docs/design/, CI, 공용 API·스키마 조율 | [v1 계약](../../contracts/v1/README.md)과 판정 예시 |
| B | samples/enterprise/, cases/, tests/test_enterprise* | 미사용 문서·사진의 정답과 모델별 trace. 측정 완료 자료 보존 |
| D | recipes.json, tuning.py, engine.py, engine_bench.py, bench.py, docs/catalog.md, docs/subscriptions.md, docs/gpu/, tests/test_gpu* | GPU 후보 두 조건과 실행 계획, 실제 확보한 장비의 측정 결과 |

공유 파일 수정이 필요할 때에는 별도 A 통합 PR로 분리. README 및 공용 CI는 A에서 통합. 세션마다 작은 단위로 커밋하고 main 대상 PR 작성. 독립 검토 및 CI 통과 후 현재 head 기준 squash 병합. 선행 PR 병합 시 뒤쪽 브랜치에 main 반영 및 재검사. 실험 결과의 운영 배포는 별도 결정.

**B 세션용 시작 요청** — 이 저장소의 최신 main에서 session/b/agent-eval 전용 worktree로 시작. contracts/v1을 읽고 독립 평가셋과 두 Agent의 호출 trace 구현. 담당 경로 내 커밋·PR·독립 검토·CI·병합까지 진행.

**D 세션용 시작 요청** — 최신 main에서 session/d/gpu-trial 전용 worktree로 시작. contracts/v1과 docs/catalog.md를 읽고 동일 워크로드의 GPU 변경 계획 및 측정 조건 구현. 기존에 할당한 장비·예산 활용. 담당 경로 내 커밋·PR·독립 검토·CI·병합까지 진행.
