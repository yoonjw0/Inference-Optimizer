# Colab 장비 비교

같은 모델과 질문으로 A100 80GB와 H100 80GB의 **요청 완료 지연(P95)**을 비교합니다. 아래 로컬 절차로 입력 패키징부터 결과 회수까지 확인할 수 있습니다.

## GPU 없이 두 장비 역할 재생

저장소 루트에서 실행하세요. `A100`과 `H100`은 이 단계에서 모의 장비 이름입니다.

~~~bash
python3 tools/colab/colab_trial.py A100 --pair first-80g --out runs/mock/A100
python3 tools/colab/colab_trial.py H100 --pair first-80g --out runs/mock/H100
python3 inference_optimizer.py investigate accelerator runs/mock/A100/r1 runs/mock/H100/r1 \
  --repeat runs/mock/A100/r2 runs/mock/H100/r2 \
  --repeat runs/mock/A100/r3 runs/mock/H100/r3 --report runs/mock/report.md
~~~

**완료 기준**은 장비 역할별 60건 × 3회, 총 360건입니다. `runs/mock/report.md`의 판정은 `inconclusive`이고 각 회차 `trial.json`의 `cu_per_valid`는 `null`입니다.

## 실측 조건

| 항목 | 두 장비에 적용할 값 |
|---|---|
| 엔진 · 모델 | vLLM 0.32.0 · Qwen/Qwen3-32B-AWQ의 고정 revision. 실제 기동값은 `engine-plan.json`에서 확인 |
| 장비 | 요청한 기종의 80GB급 GPU 한 장, MIG 비활성. 할당 조건 확인 후 설치 |
| 부하 | QA 30문항을 두 번 재생. 1 QPS, QA worker 4개, FAQ worker 0개, 워밍업 3건 |
| 반복 | 장비별 3회. 회차마다 서버 재기동. 두 장비에서 같은 코드와 `--pair` 사용 |

## 실제 GPU 할당

Colab CLI를 설치하고 계정의 잔여 CU와 해당 장비의 시간당 CU를 확인하세요. `MINUTES`는 할당·설치·측정·회수에 쓸 시간 한도이고, `CU_RATE`는 확인한 장비 단가입니다. [Colab CLI](https://github.com/googlecolab/google-colab-cli)

~~~bash
uv tool install google-colab-cli==0.8.1
colab usage
~~~

아래 명령의 `--allocate`가 실제 할당을 요청합니다. 한 장비가 종료된 뒤 H100의 단가와 출력 경로를 바꾸어 두 번째 장비를 실행하세요.

~~~bash
python3 tools/colab/colab_trial.py A100 --allocate --minutes "$MINUTES" --cu-hour "$CU_RATE" \
  --pair first-80g --out runs/live/A100
~~~

- **종료 확인** — 연결이 끊기거나 종료 여부가 불명확하면 `colab sessions`에서 이 실행의 세션을 찾고 `colab stop -s 세션명`으로 종료하세요. 로컬 기록은 출력 폴더의 `session.txt`입니다.
- **결과 비교** — 위 `investigate` 명령에서 `runs/mock`을 `runs/live`로 바꿉니다. 비교 명령은 회차별 장비·실행 방식·워크로드를 대조합니다. 일부 회차의 기록이 누락되거나 비교 ID가 다르면 판정을 중단합니다. 판정서에서 비교 ID와 워크로드 SHA-256을 확인하세요.
- **비용 해석** — `cu_per_valid`는 측정창의 추정 CU를 창 안에서 성공한 요청 수로 나눈 값입니다. 다운로드·설치를 포함한 세션 전체의 사용량은 계정 사용 내역에서 확인하세요.
