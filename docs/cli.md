# 추론 최적화 CLI

| 하고 싶은 일 | 명령 | 결과 |
|---|---|---|
| 가설을 고르고 서버 설정을 바꿔보기 | `recipes`, `tune` | 비교할 엔진 설정, 교대로 기동한 서버의 로그, 채택·기각 사유 |
| 사용자 요청으로 성능과 답변 품질 확인하기 | `chat`, `bench`, `sweep` | 문서·이미지 질의와 혼합 부하, 문항별 정답·인용·지연 |
| 원인을 추적하고 사례로 남기기 | `investigate`, `export-traces` | 전후 지표와 회귀 문항의 trace ID가 있는 판정서, OTLP 내보내기 |
| 채택한 구성 복원하기 | `autobuild apply`, `autobuild verify` | 고정된 모델·엔진 설정 기동, 대상 환경에서의 독립 판정 |

| 검증할 가설 | 바꿀 조건 | 판정의 중심 |
|---|---|---|
| 긴 문서 재사용 시 후속 질문 지연 단축 | Prefix caching OFF → ON | 2·3턴 TTFT 중앙값, 캐시 적중 토큰 |
| 출력 생성 시간 단축 | 일반 decode → n-gram 또는 suffix | P95 TPOT, 정답·인용 회귀 |
| 같은 문서 처리 비용 절감 | KV 정밀도, 페이지 크기, attention backend | 기법별 TTFT 또는 E2E, KV 사용량 |
| 작은 모델이나 다른 구조로 서비스 유지 | 가중치 정밀도, SLM, MoE 또는 증류 체크포인트 | 지연과 문항별 품질, 회귀 trace |
| 엔진·배포 구조 변경 효과 | 엔진, prefill/decode 분리, 가속기 | 통제된 입력의 완료 시간 또는 첫 응답 지연 |
| 대화 중 백그라운드 처리량 개선 | 배치 토큰 예산 또는 FAQ worker 수 | QA 지연 예산 안에서의 유효 FAQ/분 |

## 첫 번째 튜닝 · 긴 문서를 다시 읽는 대화

첫 질문에서 읽은 규정을 후속 질문에서도 쓸 때, prefix caching이 두 번째·세 번째 답변의 첫 토큰 대기 시간을 줄이는지 확인.

~~~bash
git clone https://github.com/yoonjw0/Inference-Optimizer.git
cd Inference-Optimizer
python3 inference_optimizer.py tune prefix-cache
python3 inference_optimizer.py tune prefix-cache --rehearse --count 6 --qps 20 --out runs/local-prefix
~~~

첫 명령은 바꿀 서버 설정과 판정 기준을 출력. 두 번째는 GPU 없이 문서 검색부터 판정서 작성까지 실행. CPU 결과는 `inconclusive`로 기록. 지원되는 NVIDIA GPU를 준비하면 아래 명령 하나로 두 서버를 차례로 띄우고 종료 가능. 두 번째 반복에서는 후보를 먼저 기동.

~~~bash
python3 inference_optimizer.py tune prefix-cache --start --device A100-80GB --repeats 2 --out runs/prefix
~~~

결과는 `runs/prefix/decision.md`에 기록. 실서버에서 목표 지표가 개선되고 품질·지연 기준도 통과하면 같은 폴더에 `autobuild.json`이 생성. 이 파일로 적용 계획을 확인한 뒤, 다른 장비에서 동일 입력을 재생 가능.

~~~bash
python3 inference_optimizer.py autobuild apply runs/prefix/autobuild.json
python3 inference_optimizer.py autobuild verify runs/prefix/autobuild.json --start --device H100-80GB --out runs/h100-prefix
~~~

가설 19개 중 9개는 `tune --start`로 엔진 교체까지 자동화. 나머지 10개는 필요한 엔진·모델·장비를 준비해 같은 요청과 판정 규칙으로 비교. 기법별 입력 조건과 지원 경로는 [가설 목록](catalog.md), 새 문서에 적용하는 방법은 [Autobuild 사용법](autobuild.md)에 정리.

문항 스키마와 결과 파일의 필드는 [벤치마크 입력과 판정](benchmarking.md) 참고.

## GPU 없이 첫 실행

저장소를 복제하고 `Inference-Optimizer` 디렉터리에서 실행. 핵심 CLI는 Python 3.10 이상과 SQLite FTS5를 사용. 샘플 문서, PNG, 정답 세트가 포함되어 있음.

~~~bash
python3 inference_optimizer.py chat "TRV00 숙박한도 값은?"
python3 inference_optimizer.py bench --count 30 --qps 30 --out runs/rehearsal/qa
python3 inference_optimizer.py bench --count 30 --qps 30 --faq-workers 2 --out runs/rehearsal/mixed
python3 inference_optimizer.py compare runs/rehearsal/qa runs/rehearsal/mixed --report runs/rehearsal/case.md
python3 -m unittest discover -s tests -v
~~~

첫 질의의 기대값은 **80000원**, 근거는 **TRV00V0.md**. 기본 `fixture`는 실제 문서를 검색해 필드 값을 추출하는 CPU 리허설. 이미지 정답은 픽셀에만 있음. 리허설은 이미지 질의에 UNKNOWN을 반환하며 모델 TTFT는 비워 두고 최적화 판정을 보류. 위 명령으로 생성한 요청·trace는 `runs/rehearsal/{qa,mixed}/`에서, 비교표는 `runs/rehearsal/case.md`에서 확인.

## GPU에서 벤치마크 실행

기준 환경은 Linux, NVIDIA GPU 1장, NVIDIA Container Toolkit을 구성한 Docker와 로컬 8000 포트. 먼저 `nvidia-smi`로 GPU 모델·VRAM·드라이버를 확인. 80GB GPU를 첫 실험의 용량 기준으로 설정. 프로필은 기본 문맥을 16,384토큰으로 제한. Docker 이미지는 vLLM 0.32.0의 레지스트리 digest, 가중치는 모델별 HF 커밋 SHA로 고정. Docker 실행 이름은 `inference-optimizer-vllm`.

~~~bash
# 터미널 1. 첫 명령은 실행 계획만 출력.
python3 inference_optimizer.py engine baseline
python3 inference_optimizer.py engine baseline --start --plan baseline.json --cold-log cold-01.json
~~~

`cold-01.json`에 `complete`가 기록된 뒤 터미널 2에서 진행. 이 관측은 실행 명령 직전부터 health 및 첫 실제 답변 완료까지 측정. 원격 GPU 할당 대기시간은 외부에서 따로 기록. 최초 이미지 pull/가중치 다운로드가 포함되는지, Docker 가중치 볼륨이 비어 있었는지를 사례 카드에 사용.

~~~bash
python3 inference_optimizer.py chat --backend live --plan baseline.json "TRV00 숙박한도 값은?"
for n in 0 1 2 4; do
  python3 inference_optimizer.py bench --backend live --plan baseline.json --device A100-80GB \
    --count 120 --qps 1 --qa-workers 8 --faq-workers "$n" --out "runs/r1/faq-$n"
done
python3 inference_optimizer.py compare runs/r1/faq-{0,1,2,4} --report runs/r1/faq-case.md
~~~

`--device`에는 실제 장비명을 입력. 위 brace expansion은 Bash/Zsh용. 출력 폴더와 보고서 이름은 실행마다 새로 지정. QA 120건은 30개 문항을 네 번 재생. 유효 FAQ/분은 같은 항목을 반복 처리한 용량 지표. 주어진 시간에 서로 다른 FAQ를 몇 개 발굴했는지는 별도 지표.

**노트북 환경**에서는 GPU 런타임의 별도 가상환경에 `pip install vllm==0.32.0`을 실행한 뒤 `inference_optimizer.py engine baseline --native --start --plan baseline.json`을 사용. 노트북 터미널이나 별도 프로세스에서 서버를 유지. 네이티브 설치는 해당 릴리스가 지원하는 Python·CUDA 조합이 필요. [혼합 부하 벤치마크 노트북](../samples/benchmark/mixed-load.ipynb)은 실행 위치를 확인한 후 CPU 리허설과 이미 떠 있는 GPU 서버 벤치를 수행. 각 클라우드의 GPU 할당·패키지 설치는 계정 환경에서 확인.

## 멀티모달 챗봇

텍스트 기준 모델은 Qwen3-32B-AWQ. 그림 실험은 텍스트 서버를 종료한 뒤 같은 GPU에 Qwen2.5-VL-7B-Instruct를 상향. 텍스트와 이미지 경로를 한 모델로 운영할 때는 vision 서버에서 일반 QA와 이미지 질의를 모두 실행 가능.

~~~bash
python3 inference_optimizer.py engine vision --start --plan vision.json
# 다른 터미널에서
python3 inference_optimizer.py chat --backend live --plan vision.json --image samples/benchmark/documents/tray.png "그림 윗줄의 주황색 칸은 몇 개인가?"
python3 inference_optimizer.py bench --backend live --plan vision.json --device A100-80GB --scenario vision --count 2 --out runs/vision
~~~

`lab.py chat`을 질문 없이 실행하면 다중 턴 대화를 시작. 웹 채팅을 쓰려면 `pip install streamlit==1.67.0` 후 아래처럼 실행. 왼쪽에서 ‘모델 서버’를 선택하면 CLI와 같은 에이전트로 실문서와 업로드 이미지를 질의. 업로드 이미지는 해당 턴에 첨부.

~~~bash
LAB_MODEL=Qwen/Qwen2.5-VL-7B-Instruct streamlit run chat_ui.py --server.address 127.0.0.1
~~~

자기 자료는 별도 폴더에 Markdown·TXT·PNG·JPEG·WebP로 넣고 CLI에 `--corpus 폴더`, 웹 UI에 `LAB_CORPUS`를 지정. 이미지 옆의 `이름.caption.txt`는 검색용 설명이고 생성 모델에는 실제 이미지도 전달. PDF·Office 원본은 Docling CLI로 Markdown으로 변환 가능. 도표의 모양·색이 정답이면 해당 페이지나 도표를 PNG로 함께 추가. 예제 검색기는 SQLite FTS5의 BM25를 사용. 한국어 형태소 분석이나 의미 검색이 필요한 데이터에서는 검색기만 바꾸고 검색 적중률부터 측정.
