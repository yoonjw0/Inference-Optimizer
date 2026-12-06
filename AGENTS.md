# 범용 AI 도구용 실행 규약

## 가독성

- 이슈·PR·설계문서의 첫 줄에 변경 결과나 결정할 질문 명시. 한국어 설명은 짧은 명사형으로 종결.
- 판단에 필요한 수치·비교 조건·예외만 본문에 기재. 상세 로그는 원자료 링크로 제공.
- 코드 주석에는 구현 이유와 제약만 기록. 코드와 중복되는 설명 삭제.
- AI 기능은 기획과 출시 검수에서 대표 응답 확인. 첫 화면에 판정과 핵심 근거, 보류 시 부족한 자료 표시. 문항별 trace는 상세 보기로 제공.


## 실행 절차

이 프로젝트의 루트에서 `python3 pitdroid.py --help`로 사용 가능한 명령을 확인. 외부 SDK가 없는 환경에서도 `chat`, `bench`, `compare`, `engine`, `kv`는 JSON을 표준 출력으로 반환. 서버를 기동하려면 `engine`, `tune`, `autobuild apply/verify`에 명시적으로 `--start`를 지정. `tune`과 `autobuild verify`는 실행이 끝나면 자신이 띄운 서버를 종료.

1. 요청받은 가설을 한 문장으로 쓰고 axis를 load, profile, model, engine, hardware, deployment 중 하나로 결정. 한 실행에 여러 설정을 동시에 바꾸면 변수별 영향 분리 불가.
2. 처음에는 `python3 -m unittest discover -s tests -v`와 fixture `bench`로 경로를 점검. 사용자가 준비한 GPU로 실행할 때 `--backend live --plan ... --device ...`를 지정.
3. 새 시나리오는 QA JSONL 한 줄에 `id, question, answer, source`를 추가. `query`는 통제된 검색어, `history`는 고정 대화 이력, `image`는 corpus 상대 경로. 답변 근거가 없으면 `answer=UNKNOWN`, `source=""`로 설정. FAQ JSONL에는 질문에 포함돼야 하는 `field`와 필요시 `entity`를 추가. `--cases`, `--faq-cases`로 경로를 지정. 정답 파일은 corpus 밖에 배치.
4. `runs/<주제>/<반복>/<조건>` 경로를 주제와 반복별로 생성. `bench --out`에 넘기는 마지막 조건 디렉터리는 아직 존재하지 않는 새 경로로 지정. QA의 표본수, 도착률, worker 수, GPU, 모델 revision, 워밍업을 기록.
5. `compare --axis load`는 QA-only를 첫 경로로 받고 프로필 고정을 검사. `profile`이나 `model`은 동일 부하를 검사. 비교 실패는 어떤 통제 변수가 달라졌는지 안내. 반복마다 --report로 Markdown을 만들고, 채택 여부뿐 아니라 반례와 증거 trace ID를 기록.
6. `manifest.backend=fixture`, TTFT 표본 누락, 실제 서버 오류 또는 품질 미달은 각각 구분. 결과 발표에는 실제 GPU의 수치만 사용. FAQ 속도는 측정창 종료 후 완료된 요청을 제외.
7. 근거 추적은 `requests.jsonl`의 `trace_id`로 `traces.jsonl`을 조인. `before.prom`/`after.prom` 카운터 증분과 `telemetry.jsonl`의 같은 시간대 gauge를 대조. 이미지 입력을 쓸 때는 vision 모델을 선택.

~~~json
{"id":"내규-01","question":"TRV00의 숙박한도 값은?","query":"TRV00V0","answer":"80000원","source":"TRV00V0.md"}
~~~


## 가설별 판정

첫 명령은 `python3 pitdroid.py recipes`. 각 항목이 axis, 지표, 가설, 준비 조건을 반환. 가설에 맞게 두 서버를 실행한 뒤 같은 QA를 재생. `investigate ID 기준 후보 --repeat 기준2 후보2 --report 판정.md`는 같은 문항과 도착 순서를 대조. 평균 정확도가 같아도 기존 정답이 깨지면 두 trace ID가 반환. `sweep`은 혼합 부하의 동시성을 탐색할 때 사용. `consistent_improvement`는 참여한 반복에서 방향이 일치했다는 뜻이며 모집단에 대한 신뢰구간을 제공하지 않음.

기동 가능한 프로필 쌍은 `tune ID`로 계획을 확인하고 `tune ID --start --device 장비 --repeats 2 --out 새폴더`로 검증. 성공적으로 끝난 실행에도 기각·보류 판정이 있을 수 있으므로 종료 코드와 별도로 `decision.json`의 verdict를 확인. 새 환경에서는 `autobuild verify`로 새 판정을 기록. [Autobuild](docs/autobuild.md)

## 병렬 세션 통합

A·B·D 작업 시작 시 [담당 경로와 브랜치](docs/design/parallel.md), [전후 비교 계약](contracts/v1/README.md) 확인. PR마다 저장소의 pit-droid-review 절차 적용. 독립 검토와 필수 검사 통과 후 검토된 SHA 병합.
