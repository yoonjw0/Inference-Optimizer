"use strict";
const serviceExamples = (() => {
  const names = {rag:"멀티모달 RAG", "policy-qa":"출장 규정 조회", inspection:"설비 사진 점검"};
  const roles = {qa:"문서 질의 모델", multimodal:"이미지 질의 모델", text:"공유 답변 모델", vision:"사진 판독 모델"};
  const labels = {correct:"통과", incorrect:"오답·출처 오류", fault_contained:"장애 격리"};
  const src = "https://github.com/yoonjw0/Inference-Optimizer/blob/main/";
  let catalog, pending, selected = "text";
  const modelOrder = ["text","vision","qa","multimodal"];
  const evidence = (file, title) => `<a class="action-link" href="${src}${file}" target="_blank" rel="noopener">${title} ↗</a>`;
  const impact = (id) => Object.entries(catalog.paths).filter(([, path]) => path[id]).map(([name]) => name);

  function evidencePanel() {
    const affected = impact(selected);
    if (selected === "vision") {
      const a = catalog.cache.as_is, b = catalog.cache.to_be;
      return `<h3>사진 판독 캐시</h3><p>사진과 판독 조건이 모두 일치하면 저장된 판독 결과를 사용합니다.</p>
        ${row("전체 요청 지연 중앙값", `${a.median_e2e_ms} → ${b.median_e2e_ms} ms`)}
        ${row("비전 호출", `${a.calls.describe_image} → ${b.calls.describe_image}회`)}
        ${row("정답·출처 일치", `${a.valid}/${a.requests} → ${b.valid}/${b.requests}`)}
        <p class="sub">Apple Silicon CPU · 두 애플리케이션 합산 · 조건별 ${a.requests}건</p>
        ${evidence("samples/enterprise/evidence/caption-cache/requests.jsonl","요청별 시간과 모델 호출")}`;
    }
    if (selected === "text") {
      const pairs = catalog.cases.filter(p=>affected.includes(p.agent));
      return `<h3>공유 답변 모델 양자화</h3><p>두 앱에서 같은 문항을 Q4_K_M과 Q2_K로 실행했습니다. Q2_K가 기존 정답의 출처를 잘못 인용해 기각했습니다.</p>
        ${affected.map(id=>{
          const cases = pairs.filter(p=>p.agent===id && p.baseline.status!=="fault_contained");
          const passed = arm=>cases.filter(p=>p[arm].status==="correct").length;
          return row(names[id]+" · 정답과 출처",`${passed("baseline")}/${cases.length} → ${passed("candidate")}/${cases.length}`);
        }).join("")}
        ${pairs.filter(p=>p.regression).map(p=>row(esc(p.case_id)+" · "+names[p.agent],labels[p.baseline.status]+" → "+labels[p.candidate.status])).join("")}
        <p class="sub">Apple Silicon CPU · 품질 비교 · 장애 주입 문항은 통과율 집계에서 제외</p>
        ${evidence("samples/enterprise/evidence/shared-text-holdout/decision.json","문항별 판정과 trace ID")}`;
    }
    return selected === "qa"
      ? `<h3>반복 문서의 첫 토큰 지연</h3><p>같은 문서를 반복 조회하는 부하에서 prefix caching을 켰을 때 P95 TTFT가 줄어드는지 비교해요.</p>
         ${row("고정 조건","모델·장비·문항·도착률")}${row("품질 기준","기존 정답과 출처 유지")}
         ${evidence("cases/prefix.jsonl","반복 문서 평가 문항")}`
      : `<h3>이미지 질의의 응답 시간</h3><p>동일한 사진과 질문을 기준·후보 설정에 재생해 이미지 질의의 P95 TTFT와 전체 응답 시간을 비교해요.</p>
         ${row("고정 조건","모델·장비·사진·문항·도착률")}${row("품질 기준","사진 속 슬롯 수와 출처 일치")}
         ${evidence("cases/vision.jsonl","이미지 평가 문항")}`;
  }

  function content() {
    const model = catalog.models[selected];
    return `<section class="panel service-map"><div class="panelhead"><h2>애플리케이션별 모델 호출</h2><small>샘플 구성</small></div>
      
      <div class="service-scroll"><table><thead><tr><th scope="col">애플리케이션</th>${modelOrder.map(k=>`<th scope="col"><button data-service-model="${k}" aria-pressed="${k===selected}">${roles[k]}</button></th>`).join("")}</tr></thead>
      <tbody>${Object.entries(catalog.paths).map(([id,path])=>`<tr><th scope="row">${names[id]}</th>${modelOrder.map(k=>`<td class="${k===selected?"chosen":""}">${esc(path[k] || "—")}</td>`).join("")}</tr>`).join("")}</tbody></table></div></section>
      <div class="grid service-detail"><section class="panel">${moduleHead("변경 영향 범위")}<h3>${esc(model.name)}</h3>
      ${row("검증 대상",roles[selected])}${row("기본 엔드포인트",esc(model.base))}
      ${row("영향받는 앱",impact(selected).map(k=>names[k]).join(" · "))}
      <p class="sub">${["text","vision"].includes(selected)?"샘플 앱의 llama.cpp 배포 설정":"범용 RAG의 vLLM 배포 계획 · GPU 실측 대기"}</p></section>
      <section class="panel">${moduleHead(["text","vision"].includes(selected)?"기록된 검증 결과":"검증 계획")}${evidencePanel()}</section></div>`;
  }

  function view() {
    if (catalog) return content();
    return '<div id="serviceCatalog" class="panel" role="status">서비스 구성 조회 중…</div>';
  }

  async function load() {
    if (catalog || pending) return;
    const node = document.querySelector("#serviceCatalog");
    if (!node) return;
    pending = true;
    try {
      const res = await fetch("./static/workload-catalog.json");
      if (!res.ok) throw Error("서비스 구성 조회 실패");
      catalog = await res.json();
      if (state.view==="services") render();
    } catch {
      const current = document.querySelector("#serviceCatalog");
      if (current) current.innerHTML = '서비스 구성을 불러오지 못했습니다. <button data-retry-catalog>다시 조회</button>';
    } finally { pending = false; }
  }
  document.addEventListener("click", e=>{
    const b = e.target.closest("[data-service-model]");
    if (b) {
      selected = b.dataset.serviceModel;
      render();
      document.querySelector(`[data-service-model="${selected}"]`)?.focus();
    }
    if (e.target.closest("[data-retry-catalog]")) load();
  });
  return {view,load};
})();
