# Inference-Optimizer · 추론 최적화 결과

실행 환경 · fixture / Qwen/Qwen3-32B-AWQ / unspecified

CPU 기능 리허설. 아래 시간과 FAQ 처리량은 모델 성능을 나타내지 않음.

백그라운드 FAQ 생성량을 늘려도 QA 지연과 품질을 유지할 수 있는가?

비교 변수 load. 첫 실행 대비 P95 TTFT 상한 1.20배, QA 정답·인용 일치율 유지(최소 90%), 오류 0건.

| 실행 | 설정 | FAQ 동시성 | QA 정답 | QA P95 TTFT (ms) | QA P95 E2E (ms) | 유효 FAQ/분 | prefix hit/query | 판정 |
|---|---|---:|---:|---:|---:|---:|---:|---|
| qa | baseline | 0 | 30/30 | — | 5.65 | 0.00 | — | 판정 보류 |
| mixed | baseline | 2 | 30/30 | — | 5.48 | 11760.00 | — | 판정 보류 |

| 실행 | 턴 | TTFT 중앙값 (ms) |
|---|---:|---:|
| qa | 1 | — |
| qa | 2 | — |
| qa | 3 | — |
| mixed | 1 | — |
| mixed | 2 | — |
| mixed | 3 | — |

제약을 통과한 최대 유효 FAQ/분 후보 · 선정 보류

## 확인할 요청

- qa · TRV09-1 · trace f2fed8975a0ed5b97249c79c8bd7c71c · 정답/인용 일치 True · 오류 없음
- mixed · TRV05-3 · trace e24a63797589d6dc1f11dcf821f9553e · 정답/인용 일치 True · 오류 없음

## 사례 기록

- 바꾼 변수와 통제 조건 —
- 가설을 지지하거나 반박하는 엔진 카운터와 trace —
- 다른 반복에서도 같은 방향이었는지 —
- 적용할 부하 범위와 다음 가설 —
