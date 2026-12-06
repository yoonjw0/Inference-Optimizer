# 배칭·추측 디코딩·분리 서빙의 적용 조건

큐가 밀릴 때와 출력이 느릴 때는 비교할 설정도 달라진다.

## 큐 대기와 배칭

Continuous batching은 생성이 끝난 요청이 빠져나간 자리에 새 요청을 합류시킨다. 긴 입력 prefill이 같은 GPU에서 실행 중인 decode와 겹치면 처리량과 응답 지연이 서로 다르게 움직일 수 있다. 비교할 때는 도착률과 입출력 길이 분포를 고정한다.

| 관측한 증상 | 바꿀 변수 | 함께 볼 비용 |
| --- | --- | --- |
| 긴 입력이 섞일 때 QA 첫 응답이 밀림 | 스텝당 배치 토큰 예산 | 유효 FAQ/분, QA P95 TTFT |
| 출력 토큰 사이가 길고 반복 문구가 많음 | N-gram 기반 추측 디코딩 | 제안·채택 토큰 수, 검증 비용, TPOT |
| 여러 worker에서 같은 문서를 반복 처리 | 캐시 위치를 고려한 라우팅 | 적중 토큰 증가와 특정 worker의 큐 대기 |
| Prefill·decode 부하의 비율이 크게 다름 | 통합 worker와 P/D 분리 pool | KV 전송 시간, 네트워크, 동일 GPU 예산의 goodput |

## 결과를 뒤집을 대조군

반복 문구에서는 추측 토큰이 잘 맞더라도 자유 생성에서는 채택률이 낮아질 수 있다. 두 종류의 입력을 분리해서 기록한다. 분리 서빙은 각 단계의 용량을 독립적으로 조절할 수 있지만, prefill 결과를 decode worker로 보내는 비용이 생긴다. 장비가 한 대뿐이면 분리 구성은 설계 검토로 남기고 측정한 경로를 명시한다.

[혼합 부하 검증 절차](#wiki/mixed-load) · [NVIDIA Dynamo](https://docs.nvidia.com/dynamo/) · [vLLM 추측 디코딩](https://docs.vllm.ai/en/latest/features/speculative_decoding/)
