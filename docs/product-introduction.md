# Inference-Optimizer 소개

AI 서비스가 느려졌을 때, 원인이 모델 자체인지 GPU 자원 부족인지, 아니면 Agent의 호출 구조인지 파악하기는 쉽지 않습니다. Inference-Optimizer는 서비스 요청부터 모델과 서빙 인프라까지 연결해 병목을 찾고, 최적화 후보를 동일한 조건에서 비교하는 도구입니다.

## 서비스와 모델의 연결 관계

![Dashboard — 서비스, 모델, GPU 연결 관계와 요청 현황](img/product/overview.png)

Dashboard에서 애플리케이션과 모델, 추론 서버의 연결 관계를 확인합니다. 응답 지연과 대기 요청을 살펴보고 문제가 발생한 서비스나 Endpoint로 이동할 수 있습니다.

## 서빙 인프라 관리

![Endpoints — 모델과 GPU 리소스 및 시간대별 변화](img/product/fleet.png)

추론 서버와 외부 모델 API를 등록하고, 모델 목록과 GPU 사용량, VRAM, 요청 대기열을 확인합니다. 리소스 변화 이력을 통해 특정 시점의 부하와 지연을 함께 살펴볼 수 있습니다.

## 애플리케이션과 모델 호출

![Applications — 등록된 Agent와 모델 연결](img/product/services.png)

회의록 작성, 문서 인식, 코드 리뷰 등 애플리케이션별 모델 연결과 요청 시나리오를 확인합니다. 데모에는 9개 서비스, 7개 Endpoint, 8개 모델 배치가 구성되어 있습니다.

## 최적화와 성능 검증

![Optimization Report — 임베딩과 LLM 최적화 비교](img/product/reports.png)

Batching, KV Cache, Quantization, Serving Engine 등 최적화 후보를 비교합니다. TTFT, TPOT, 요청 완료 시간과 처리량뿐 아니라 답변 및 출처의 품질도 함께 검토해 성능 개선에 따른 회귀를 확인합니다.

![LLM Report — LLM 성능 측정 결과](img/product/llm-report.png)

AI Engineer는 서빙 설정을 비교하고, 인프라 관리자는 GPU와 Endpoint 상태를 확인하며, 응용 개발자는 서비스 요청의 병목과 모델 변경 영향을 검토할 수 있습니다.

> 화면은 발표용 정적 데모(gh-pages, `f5babf4`)를 브라우저에서 직접 캡처한 이미지입니다. 운영 토폴로지와 리소스 시계열은 합성 데이터이며, 리포트에 포함된 GPU 측정 기록과 구분됩니다. 정적 데모의 모든 기능이 현재 동적 콘솔에 통합된 것은 아닙니다.

## Technical Library

![Library — 기술 원리와 적용 가이드](img/product/wiki.png)

독립 메뉴 Library에서 최적화 원리, 적용 가이드, 검증 기록과 모델 벤치마크를 탐색합니다.

## 시작하기

[Interactive Preview](https://yoonjw0.github.io/Inference-Optimizer/)에서 화면을 살펴보거나 [설치 가이드](README.md)를 따라 로컬 콘솔을 실행할 수 있습니다.
