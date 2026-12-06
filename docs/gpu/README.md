# Colab Pro 장비 비교

A100 80GB와 H100 80GB 각 1장, 동일 QA에서 P95 완료 시간과 유효 요청당 CU 비교. 현재 GPU 실측 전. Colab CLI 0.8.1 기준. GPU 유형·잔여 CU·세션 시간은 계정과 할당 시점에 따라 달라질 수 있음. [CLI](https://github.com/googlecolab/google-colab-cli) · [Colab FAQ](https://research.google.com/colaboratory/faq.html)

## 로컬 재생

저장소 루트에서 아래 명령 실행. 같은 패키징·원격 스크립트·결과 압축 및 회수 경로 사용. 로컬 fixture에서는 요청 간격만 1/60초로 단축. CLI 로그인·네트워크·GPU 할당 없음.

~~~bash
python3 docs/gpu/colab_trial.py A100 --pair first-80g --out runs/mock/A100
python3 docs/gpu/colab_trial.py H100 --pair first-80g --out runs/mock/H100
python3 inference_optimizer.py investigate accelerator runs/mock/A100/r1 runs/mock/H100/r1 \
  --repeat runs/mock/A100/r2 runs/mock/H100/r2 \
  --repeat runs/mock/A100/r3 runs/mock/H100/r3 --report runs/mock/report.md
~~~

기대 결과는 요청 60건 × 3회 × 2개 역할, 판정 inconclusive, trial.json의 비용 null. 두 역할의 가속기 명칭은 fixture 라벨.

## 실제 장비 사용

1. 로컬 설치는 `uv tool install google-colab-cli==0.8.1`. `colab usage`에서 잔여 CU와 표시 단위 확인. 해당 장비 단가와 허용 시간으로 예상 사용량 산출. 1회에 장비 1대만 요청.
2. 두 장비에 같은 커밋, 같은 pair ID와 서로 다른 새 출력 경로 사용. 출력 폴더의 session.txt에 고유 세션명 기록. 80GB급 GPU 기종·메모리 확인 후 vLLM 설치 및 기동. 할당 불일치 시 종료.
3. Qwen/Qwen3-32B-AWQ revision 0499c3ac83fdef8810b907a23894ba91e95eddd8, vLLM 0.32.0 baseline. QA 30문항 두 바퀴, 1 QPS, QA worker 4, FAQ worker 0, 워밍업 3건. 매 반복 서버 재기동. 양쪽 호스트의 드라이버와 CPU·메모리·엔진 환경 차이를 확인해 장비 단독 효과 해석 여부 결정.
4. 실제 실행 예시는 아래와 같음. MINUTES와 CU_RATE는 해당 장비의 시간 한도(분), 확인한 CU/시간. 시간 한도에 할당·설치·모델 다운로드·측정·결과 회수 포함. 종료 요청 및 공급자 정산 지연으로 실제 소비량 변동 가능. 중도 실패 결과는 완성된 비교에서 제외.
5. 성공·오류·시간 초과 시 해당 세션 종료 시도. 호스트 절전·통신 단절 시 `colab sessions` 확인 후 `colab stop -s 세션명`으로 회수. 할당 단계에서 끊기면 로컬 이름이 저장되기 전일 수 있음. 이때 Colab의 활성 세션 목록에서 이번에 할당된 원격 endpoint를 식별한 뒤 `colab stop -s 해당_endpoint`로 종료. 다른 세션은 유지. 실제 CU는 사용 전후 계정 잔액과 다른 세션 사용 여부로 대조.

~~~bash
python3 docs/gpu/colab_trial.py A100 --allocate --minutes "$MINUTES" --cu-hour "$CU_RATE" \
  --pair first-80g --out runs/live/A100
~~~

H100도 같은 절차로 수행. 위 비교 명령에서 mock을 live로 변경. 비교 명령은 각 반복의 trial.json과 manifest.json에서 장비·실행 방식·워크로드를 대조. 일부 trial 누락 또는 비교 ID 불일치 시 판정 중단. 판정서에 비교 ID와 워크로드 SHA-256 기록. summary.json의 정답·출처 동시 일치율 90% 이상, 기존 정답 회귀 0건, 오류 0건, P95 TTFT ≤ 기준 × 1.2 적용. TPOT는 유효 표본 수와 함께 판독. 고정 측정창 유효 처리량은 창 안에 정답과 출처를 맞혀 완료한 건수/초. 추정 건당 CU는 (창 길이 × CU/시간 ÷ 3600) / 유효 건수. 유효 건수 0이면 null. 구독료 배분·전체 런타임 청구량은 별도.
