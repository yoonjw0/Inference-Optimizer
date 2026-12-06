# 80GB급 GPU 벤치마크를 위한 구독형 후보

2026-12-06 공개 조건. 가격은 달러 표시이며 계정별 세금·실시간 재고는 확인하지 않았다.

| 후보 | 구독·사용 한도 | 이 키트에 맞는 용도 |
|---|---|---|
| Paperspace Gradient Growth | 월 $39. 공식 무료 머신 목록에 **Free A100-80G**가 있다. 무료 머신은 노트북 한 개, 세션 최대 6시간, 비활성 1시간 종료. 유료 A100-80G는 별도 항목으로 시간 요금이 붙는다. | **80GB에서 여러 번 실험하려면 1순위.** 콘솔에서 이름이 Free A100-80G인지 확인한다. 구독이 재고나 예약을 보장한다는 근거는 없다. Jupyter 터미널에서 native 서버로 기동한다. [요금제](https://www.paperspace.com/pricing?tab=gradient-plans) · [무료 머신 표](https://docs.digitalocean.com/products/paperspace/pricing/) · [세션 제한](https://docs.digitalocean.com/products/paperspace/machines/details/features/) |
| Google Colab Pro / Pro+ | 월 100 / 500 compute units. 사용 가능한 가속기와 사용 제한은 동적이고 특정 80GB 장비의 고정 시간을 보장하지 않는다. | 본인 런타임에서 원하는 VRAM이 할당된 날 notebook과 native 서버로 실행한다. 조건당 유효 분량을 맞출 수 없으면 GPU 기종을 섞어 합산하지 않는다. [월 CU](https://knowledge.workspace.google.com/admin/getting-started/editions/google-workspace-add-ons?hl=ko) · [Colab FAQ](https://research.google.com/colaboratory/faq.html?hl=ko) |
| Hugging Face PRO + ZeroGPU | 월 $9. 기본 large는 48GB, xlarge는 96GB이며 쿼터를 2배로 사용한다. PRO의 일일 쿼터 안내는 최대 40분으로, xlarge만 쓰면 산술상 최대 약 20분 상당이다. | 짧은 이미지 데모를 Gradio로 포팅할 때 후보. GPU가 함수 호출 동안 할당되는 구조라 이 키트의 상주 vLLM 서버와 혼합 부하 벤치에는 맞지 않는다. [PRO](https://huggingface.co/pro) · [할당·SDK](https://huggingface.co/docs/hub/spaces-zerogpu) |
| Lightning AI Studios | 무료 표시가 없는 머신은 Studio/Job 실행 시 크레딧을 초 단위로 차감한다. | 개발 환경은 편리하지만 이번의 ‘월정액 안에서 80GB 하드웨어를 반복 사용’ 조건에는 Growth가 더 직접적이다. [공식 청구 구조](https://lightning.ai/docs/platform/overview/faq/billing) |
