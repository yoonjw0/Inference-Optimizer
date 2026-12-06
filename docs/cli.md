# CLI로 프리픽스 캐시 비교하기

같은 규정을 두고 질문이 이어질 때, 서버가 앞부분을 다시 계산하는 시간을 줄일 수 있을까요? 같은 문서와 질문을 두 번 재생하고, 캐시를 켠 뒤 **2·3번째 턴의 첫 토큰 지연 중앙값**을 비교합니다.

## CPU에서 절차 확인

Python 3.10 이상과 SQLite FTS5가 필요합니다. 저장소 루트에서 다음 명령을 실행하세요.

~~~bash
python3 inference_optimizer.py chat "TRV00 숙박한도 값은?"
python3 inference_optimizer.py tune prefix-cache
python3 inference_optimizer.py tune prefix-cache --rehearse --count 6 --qps 20 --out runs/prefix-demo
~~~

| 명령 | 확인할 결과 |
|---|---|
| `chat` | 답변 `80000원`, 출처 `TRV00V0.md` |
| `tune prefix-cache` | 기준 `baseline`과 후보 `apc`의 설정, 워크로드, 품질 기준 |
| `tune … --rehearse` | `runs/prefix-demo/decision.md`에 `inconclusive`. CPU에서 검색·채점·보고서 생성까지 확인 |

재실행할 때는 새 `--out` 경로를 지정합니다. 새 자료로 비교하려면 [문항 한 줄 작성하기](benchmarking.md#문항-한-줄-작성하기)를 참고하세요.

## GPU에서 캐시 효과 측정

Linux 호스트에 전용 NVIDIA GPU, NVIDIA Container Toolkit, Docker, 모델 가중치 접근 권한이 필요합니다. `--device`에는 실제 장비명을 입력하세요.

~~~bash
python3 inference_optimizer.py tune prefix-cache --start \
  --device A100-80GB --repeats 2 --out runs/prefix-live
~~~

CLI가 같은 장비에 두 서버를 차례로 기동합니다. 두 번째 반복에는 후보를 먼저 실행합니다. **`runs/prefix-live/decision.md`**에서 반복별 첫 토큰 지연과 이전에 맞혔던 문항의 회귀를 함께 확인하세요. [판정값 해석](benchmarking.md#판정서-읽기)

## 채택한 설정 다시 쓰기

실측에서 개선 판정을 받으면 같은 폴더에 `autobuild.json`이 생깁니다. 이 파일에는 모델 revision, 엔진 인자, 입력과 판정서의 해시가 들어 있습니다.

~~~bash
python3 inference_optimizer.py autobuild apply runs/prefix-live/autobuild.json
python3 inference_optimizer.py autobuild verify runs/prefix-live/autobuild.json
~~~

`apply`는 후보 서버의 실행 계획을, `verify`는 두 설정의 비교 계획을 출력합니다. 실제 기동은 `--start`로 선택합니다. 새 장비에서 다시 측정하려면 `verify`에 `--start --device 장비명 --out 새폴더`를 추가하세요.

새 문서와 질문을 쓰려면 `verify`에 `--new-workload --corpus 문서폴더 --cases 질문.jsonl`을 추가합니다. 프리픽스 캐시 평가에는 질문별 `turn`과 고정된 `history`가 필요합니다. 새 판정서는 대상 환경의 출력 폴더에 기록됩니다.

## 다른 워크로드

| 질문 | 실행 방법 |
|---|---|
| FAQ를 동시에 생성해도 대화 응답을 유지할 수 있나? | [혼합 부하 노트북](../samples/benchmark/mixed-load.ipynb)에서 QA 단독과 FAQ 병행 결과 비교 |
| 이미지 속 정보를 읽을 수 있나? | `engine vision --start --plan vision.json`으로 서버를 띄운 뒤 `chat --backend live --plan vision.json --image 이미지파일 "질문"` 실행 |
| 브라우저에서 문서·이미지 질의를 보내려면? | Streamlit 설치 후 저장소 루트에서 `python3 -m streamlit run samples/benchmark/chat_ui.py` 실행 |
| 엔진의 prefill과 decode 자체는 얼마나 빠른가? | `python3 tools/engine_bench.py --help`에서 입력·출력 길이별 부하 확인 |
| 선택할 수 있는 기법은? | [19개 기법의 지표와 준비 조건](catalog.md) |
