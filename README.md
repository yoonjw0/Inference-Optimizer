# Divergence Meter

**어떤 추론 최적화가 내 워크로드에서 효과가 있었고, 그 과정에서 어떤 답변이 나빠졌을까?**

Divergence Meter는 LLM 서빙 설정을 바꾸기 전후에 같은 문서·질문·도착 패턴을 재생해 최적화 가설을 검증하는 Python CLI다. 기법에 맞는 지표를 선택하고, 기존 정답이 깨진 문항의 기준·후보 trace를 한 보고서에 남긴다. 같은 조건에서 반복된 개선과 단일 실행의 개선도 구분한다.

이름은 《슈타인즈 게이트》에서 세계선의 변동률을 표시하는 장치 **다이버전스 미터**에서 가져왔다. 같은 질문을 두 설정에서 재생해 응답 시간이 얼마나 달라졌는지, 어느 질문에서 답과 근거가 달라졌는지 추적한다. [이름의 유래](https://scienceadventure.wiki.gg/wiki/Divergence_Meter)

| 검증할 가설 | 바꿀 조건 | 판정의 중심 |
|---|---|---|
| 긴 문서를 다시 쓰는 대화가 빨라진다 | Prefix caching OFF → ON | 2·3턴 TTFT 중앙값, 캐시 적중 토큰 |
| 출력 생성이 빨라진다 | 일반 decode → n-gram 또는 suffix | P95 TPOT, 정답·인용 회귀 |
| 같은 문서를 더 효율적으로 처리한다 | KV 정밀도, 페이지 크기, attention backend | 기법별 TTFT 또는 E2E, KV 사용량 |
| 더 작거나 다른 모델로 서비스가 가능하다 | 가중치 정밀도, SLM, MoE 또는 증류 체크포인트 | 지연과 문항별 품질, 회귀 trace |
| 엔진·배포 구조를 바꿀 가치가 있다 | 엔진, prefill/decode 분리, 가속기 | 통제된 입력의 완료 시간 또는 첫 응답 지연 |
| 대화 중에도 백그라운드 작업을 더 처리한다 | 배치 토큰 예산 또는 FAQ worker 수 | QA 지연 예산 안에서의 유효 FAQ/분 |

### 첫 번째 조사 · 다중 턴 prefix caching

~~~bash
git clone https://github.com/yoonjw0/divergence-meter.git
cd divergence-meter
python3 divergence.py recipes prefix-cache
python3 divergence.py bench --scenario prefix --profile baseline --qps 30 --out runs/cache-off
python3 divergence.py bench --scenario prefix --profile apc --qps 30 --out runs/cache-on
python3 divergence.py investigate prefix-cache runs/cache-off runs/cache-on --report runs/cache.md
~~~

위 명령은 Python 3.10 이상과 SQLite FTS5만으로 실행된다. 기본 fixture는 문서를 실제 검색하고 근거를 채점하지만 모델을 호출하지 않아 판정은 **inconclusive**다. GPU에서는 baseline과 apc 서버를 차례로 기동하고 각 bench에 해당 서버의 `--backend live --plan <파일> --device <장비>`를 넣는다. 여러 쌍을 측정했다면 investigate에 `--repeat 기준2 후보2`를 추가한다.

[가설 19개와 실행 조건](docs/catalog.md) · `recipes`에서 6개 영역의 가설 19개를 조회할 수 있다. vLLM 기동 프로필은 13개다. SGLang·TensorRT-LLM·GGUF, 분리 서빙, Medusa/EAGLE, TPU/LPU는 해당 엔진·장비나 체크포인트를 별도로 준비해 비교한다. GPU 성능 수치는 아직 게시하지 않았다. CPU에서 재현한 [동시 검색 오류 사례](first-case.md)와 [경쟁 도구 조사 및 제품 포지셔닝](docs/positioning.md)을 함께 제공한다.


## GPU 없이 첫 실행

저장소를 복제하고 `divergence-meter` 디렉터리에서 실행한다. 핵심 CLI는 Python 3.10 이상과 SQLite FTS5를 사용한다. 샘플 문서, PNG, 정답 세트가 포함되어 있다.

~~~bash
python3 divergence.py chat "TRV00 숙박한도 값은?"
python3 divergence.py bench --count 30 --qps 30 --out runs/rehearsal/qa
python3 divergence.py bench --count 30 --qps 30 --faq-workers 2 --out runs/rehearsal/mixed
python3 divergence.py compare runs/rehearsal/qa runs/rehearsal/mixed --report runs/rehearsal/case.md
python3 -m unittest discover -s tests -v
~~~

첫 질의의 기대값은 **80000원**, 근거는 **TRV00V0.md**다. 기본 `fixture`는 실제 문서를 검색해 필드 값을 추출하는 CPU 리허설이다. 이미지 정답은 픽셀에만 있다. 리허설은 이미지 질의에 UNKNOWN을 반환하며 모델 TTFT는 비워 두고 최적화 판정을 보류한다. `examples/`에 같은 명령으로 생성한 실행 결과와 사례 카드가 있다.

## GPU에서 벤치마크 실행

기준 환경은 Linux, NVIDIA GPU 1장, NVIDIA Container Toolkit을 구성한 Docker와 로컬 8000 포트다. 먼저 `nvidia-smi`로 GPU 모델·VRAM·드라이버를 확인한다. 80GB GPU를 첫 실험의 용량 기준으로 잡았다. 프로필은 기본 문맥을 16,384토큰으로 제한한다. Docker 이미지는 vLLM 0.32.0의 레지스트리 digest, 가중치는 모델별 HF 커밋 SHA로 고정했다. Docker 실행 이름은 `divergence-meter-vllm`이다.

~~~bash
# 터미널 1. 첫 명령은 실행 계획만 출력한다.
python3 divergence.py engine baseline
python3 divergence.py engine baseline --start --plan baseline.json --cold-log cold-01.json
~~~

`cold-01.json`에 `complete`가 기록된 뒤 터미널 2에서 진행한다. 이 관측은 실행 명령 직전부터 health 및 첫 실제 답변 완료까지 잰다. 원격 GPU 할당 대기시간은 외부에서 따로 기록한다. 최초 이미지 pull/가중치 다운로드가 포함되는지, Docker 가중치 볼륨이 비어 있었는지를 사례 카드에 쓴다.

~~~bash
python3 divergence.py chat --backend live --plan baseline.json "TRV00 숙박한도 값은?"
for n in 0 1 2 4; do
  python3 divergence.py bench --backend live --plan baseline.json --device A100-80GB \
    --count 120 --qps 1 --qa-workers 8 --faq-workers "$n" --out "runs/r1/faq-$n"
done
python3 divergence.py compare runs/r1/faq-{0,1,2,4} --report runs/r1/faq-case.md
~~~

`--device`에는 실제 장비명을 입력한다. 위 brace expansion은 Bash/Zsh용이다. 출력 폴더와 보고서 이름은 실행마다 새로 지정한다. QA 120건은 30개 문항을 네 번 재생한다. 유효 FAQ/분은 같은 항목을 반복 처리한 용량 지표다. 주어진 시간에 서로 다른 FAQ를 몇 개 발굴했는지는 별도 지표다.

**노트북 환경**에서는 GPU 런타임의 별도 가상환경에 `pip install vllm==0.32.0`을 실행한 뒤 `divergence.py engine baseline --native --start --plan baseline.json`을 사용한다. 노트북 터미널이나 별도 프로세스에서 서버를 유지한다. 네이티브 설치는 해당 릴리스가 지원하는 Python·CUDA 조합이 필요하다. `notebook.ipynb`는 실행 위치를 확인한 후 CPU 리허설과 이미 떠 있는 GPU 서버 벤치를 수행한다. 각 클라우드의 GPU 할당·패키지 설치는 계정 환경에서 확인한다.

## 멀티모달 챗봇

텍스트 기준 모델은 Qwen3-32B-AWQ다. 그림 실험은 텍스트 서버를 종료한 뒤 같은 GPU에 Qwen2.5-VL-7B-Instruct를 올린다. 텍스트와 이미지 경로를 한 모델로 운영할 때는 vision 서버에서 일반 QA와 이미지 질의를 모두 실행할 수 있다.

~~~bash
python3 divergence.py engine vision --start --plan vision.json
# 다른 터미널에서
python3 divergence.py chat --backend live --plan vision.json --image corpus/tray.png "그림 윗줄의 주황색 칸은 몇 개인가?"
python3 divergence.py bench --backend live --plan vision.json --device A100-80GB --scenario vision --count 2 --out runs/vision
~~~

`lab.py chat`을 질문 없이 실행하면 다중 턴 대화를 시작한다. 웹 채팅을 쓰려면 `pip install streamlit==1.67.0` 후 아래처럼 실행한다. 왼쪽에서 ‘모델 서버’를 선택하면 CLI와 같은 에이전트로 실문서와 업로드 이미지를 질의한다. 업로드 이미지는 해당 턴에 첨부된다.

~~~bash
LAB_MODEL=Qwen/Qwen2.5-VL-7B-Instruct streamlit run chat_ui.py --server.address 127.0.0.1
~~~

자기 자료는 별도 폴더에 Markdown·TXT·PNG·JPEG·WebP로 넣고 CLI에 `--corpus 폴더`, 웹 UI에 `LAB_CORPUS`를 지정한다. 이미지 옆의 `이름.caption.txt`는 검색용 설명이고 생성 모델에는 실제 이미지도 전달한다. PDF·Office 원본은 Docling CLI로 Markdown으로 변환할 수 있다. 도표의 모양·색이 정답이면 해당 페이지나 도표를 PNG로 함께 넣는다. 예제 검색기는 SQLite FTS5의 BM25를 사용한다. 한국어 형태소 분석이나 의미 검색이 필요한 데이터에서는 검색기만 바꾸고 검색 적중률부터 측정한다.

## 프로젝트 구성

| 경로 | 역할 |
|---|---|
| `agent.py`, `chat_ui.py` | 문서 검색 → 이미지 확인 → 필요시 모델이 검색어를 바꿔 한 번 재검색 → 출처가 있는 답변/근거 부족 반환 |
| `cases/`, `corpus/` | 규정 10종 × 3개 사실, 문서 유지·교체용 변형, 이미지 2문항, 근거 없는 질문, 별도 워밍업 문서 |
| `bench.py`, `analysis_tools.py` | QA 고정 도착률, FAQ 닫힌 루프 동시성, 품질 판정, trace, 엔진/GPU 계측, 실험 비교·케이스 카드 |
| `engine.py`, `engine_bench.py` | baseline, APC, 배치 토큰 예산, FP8 KV, n-gram, BF16, vision 서버. 공식 vLLM 부하 생성기 실행 |
| [실험 진행표](docs/experiments.md) | 가설, 대조군, 지표 정의, 판독법, 다음 가설 |
| [첫 번째 실측 사례](first-case.md) | QA 30/30에도 혼합 부하에서 생긴 검색 오류를 찾아 수정한 CPU 사례와 원본 trace |
| [조사와 교재 매핑](docs/research.md) | 공개 구현의 채택 이유, 커리큘럼 6부의 측정 범위와 확장 조건 |
| [구독형 GPU 비교](docs/subscriptions.md) | 80GB 장비를 월정액에 쓸 때의 후보와 세션 제약 |
| [에이전트 실행 규약](AGENTS.md) | 범용 코딩 에이전트가 CLI·JSON으로 실행하고 사례를 축적하는 절차 |

**검증 범위**는 예제 CPU 실행과 테스트의 로컬 HTTP 서버까지다. GPU 처리량, VLM의 실제 판독률, 관리형 노트북의 GPU 호환성은 사용 장비에서 결과를 채운다. 로컬 서버는 OpenAI 스트리밍·도구 재검색·OTLP 전송 계약을 검사하는 테스트 대역이다.
