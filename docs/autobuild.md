# Autobuild

운영하려는 서버에서 채택했던 모델과 설정을 복원한다. 모델의 전체 커밋 SHA, vLLM 이미지 digest, 기준·후보의 엔진 인자, 측정 장비, 워크로드와 입력 파일의 해시, 품질·지연 기준, 판정서 해시를 함께 저장한다. 파일 이름이 같아도 문서나 질문 내용이 바뀌면 그대로 재현한 실행과 구분한다.

| 명령 | 동작 |
|---|---|
| `tune ID --start --device GPU --out DIR` | 기준과 후보를 차례로 기동하고 같은 질문을 재생한다. 통과하면 DIR에 autobuild.json을 기록한다. |
| `autobuild apply FILE` | 후보의 실행 계획을 출력한다. `--start`를 추가하면 현재 장비에서 서버를 기동하고 포그라운드로 유지한다. |
| `autobuild verify FILE` | 양쪽 설정과 비교 조건을 출력한다. `--start --device GPU --out DIR`를 추가하면 두 서버를 새로 기동해 재판정한다. |
| `autobuild verify FILE --new-workload` | `--cases`, `--faq-cases`, `--corpus`, `--scenario`로 입력을 바꿀 수 있다. 대상 입력으로 양쪽을 모두 측정한다. |

예를 들어 A100에서 통과한 구성이 H100의 사내 규정 문서에서도 통하는지 다음처럼 확인한다. 같은 장비에서 문서만 바꿔도 된다. prefix-cache의 목표는 후속 턴이므로 새 질문에도 `turn`과 고정 대화 이력을 포함한다. 입력 스키마는 [실행 규약](../AGENTS.md)에 있다.

~~~bash
python3 pitdroid.py autobuild verify runs/prefix/autobuild.json \
  --new-workload --scenario prefix --corpus ./policies --cases ./goldens/prefix.jsonl \
  --start --device H100-80GB --out runs/h100-policies
~~~

새 폴더의 `experiment.json`에는 원본 Autobuild 해시와 입력 변경 여부가, `decision.json`에는 대상 환경의 독립 판정이 남는다. 실행 중 상태는 `status.json`, 각 반복의 기동 인자와 로그는 `repeat-XX/`에 기록한다. `--native`는 Docker 대신 설치된 고정 버전의 vLLM을 쓴다. 기존 Docker 가중치 캐시를 재사용하려면 `PIT_DROID_HF_VOLUME`에 해당 볼륨 이름을 지정한다.

한 쌍에서만 개선된 결과는 `single_run_improvement`, 여러 쌍에서 모두 개선된 결과는 `consistent_improvement`로 기록한다. 단일 실행도 저장할 수 있으므로 채택 수준은 파일의 `evidence.verdict`에서 확인한다. 속도가 나아져도 문항별 정답·인용 회귀가 있거나 지연 예산을 넘기면 빌드가 생성되지 않는다. 시험용 CPU 경로와 목표 지표가 누락된 실행도 판정을 보류한다. 장비·드라이버·VRAM·커널 호환성에 따라 기동이나 결과가 달라질 수 있다.

형식 식별자는 `pit-droid.autobuild/v1`이다. 복원 시 내용 체크섬을 확인하고 엔진 인자를 설치된 프로필 정의와 대조한다. SHA-256은 내용 비교에 쓰이며 발행자 인증에는 별도 서명이 필요하다. 텍스트와 이미지 원본은 파일에 포함되지 않는다.
