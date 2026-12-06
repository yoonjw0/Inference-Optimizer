"use strict";

const requestReview = (() => {
  const results = new Map();
  const selections = new Map();
  const ms = value => value == null ? "미측정" : value.toLocaleString("ko-KR", {maximumFractionDigits: 3}) + " ms";
  const scenarios = {qa:"문서 질의응답", prefix:"동일 문서 후속 질문", rotated:"교차 문서 후속 질문", vision:"이미지 질의응답", unknown:"근거 없는 질문"};
  const modeName = run => run.mode === "fixture" ? "CPU 리허설" : "GPU 실측";
  const gatewaySelection = new Map();
  function gatewayPanel(view, detail) {
    const rows = detail.slow_gateway || [];
    const active = rows.find(r => r.id === gatewaySelection.get(detail.target.id));
    if (view === "pipeline" && active) {
      const result = active.failed ? "오류" : "완료";
      return `<section class="panel"><h2>게이트웨이 요청 #${active.id}</h2><p>${esc(active.model)} · ${result} · 왕복 ${ms(active.ms)}</p>
        <p>이 요청에서 수집한 값은 모델 API의 왕복 시간입니다. 엔진 대기열과 KV 캐시 상태는 최근 수집값에서 확인할 수 있습니다.</p>
        <button class="quiet" data-gateway-diagnosis="${esc(active.model)}">서빙 지표로 진단</button></section>`;
    }
    if (view !== "overview" || !rows.length) return "";
    return `<section class="panel"><h2>게이트웨이 요청</h2><p class="sub">최근 요청 최대 100건에서 왕복 시간이 긴 순서 · ${detail.target.demo ? "합성 데모" : "게이트웨이 관측"}</p>
      ${rows.map(r=>`<div class="modelrow"><span class="stack"><b>${esc(r.model)}</b><small>#${r.id} · ${esc(new Date(r.at*1000).toLocaleTimeString("ko-KR"))} · ${r.failed ? "오류" : "완료"}</small></span><button class="inline" data-gateway-request="${r.id}">${ms(r.ms)} →</button></div>`).join("")}</section>`;
  }
  document.addEventListener("click", async event => {
    const b = event.target.closest("[data-gateway-request], [data-gateway-diagnosis]");
    if (!b) return;
    if (b.dataset.gatewayRequest) {
      gatewaySelection.set(state.selected, Number(b.dataset.gatewayRequest));
      location.hash = "pipeline";
    } else {
      const target = state.selected;
      try {
        const d = await api("/api/diagnosis/"+encodeURIComponent(target)+"?model="+encodeURIComponent(b.dataset.gatewayDiagnosis));
        if (target !== state.selected || !b.isConnected) return;
        showInfo("서빙 지표 진단", `<p>${esc(d.message)}</p>${d.recipe ? `<button class="quiet" data-gateway-plan>비교 조건 검토</button>` : ""}`);
        const plan = document.querySelector("[data-gateway-plan]");
        if (plan) plan.onclick = () => { $("#info").close(); state.recipe = d.recipe; state.model = d.model; location.hash = "opt"; };
      } catch(e) { if (b.isConnected) showInfo("진단 조회 실패", esc(e.message)); }
    }
  });
  function panel(view, run, repeat = 0) {
    if (!run) return view === "overview" ? '<section class="panel"><h2>느린 요청</h2><p class="sub">비교 실행을 완료하면 기준 설정에서 오래 걸린 요청과 구간별 시간이 표시됩니다.</p><a class="action-link" href="#opt">비교 설정 열기 →</a></section>' : "";
    return `<section class="panel req-review" data-review-view="${view}" data-review-run="${esc(run.id)}" data-repeat="${repeat + 1}" tabindex="-1" aria-label="요청 분석"><p>요청 기록 조회 중…</p></section>`;
  }
  function answerCard(label, record) {
    if (!record) return `<div><h3>${label}</h3><p>응답 원자료 없음</p></div>`;
    const status = record.valid == null ? "판정 없음" : record.valid ? "통과" : "실패";
    return `<div><h3>${label} <small>${status} · ${ms(record.e2e)}</small></h3><p>${esc(record.answer ?? "응답 없음")}</p>
      <small>인용 출처 · ${esc(record.source || "없음")}</small>${record.error ? `<p>${esc(record.error)}</p>` : ""}
      <small>Trace · <code>${esc(record.trace)}</code></small></div>`;
  }
  function comparison(pair) {
    return `<h3>${esc(pair.question || pair.case)}</h3><div class="req-answers">${answerCard("기준",pair.baseline)}${answerCard("후보",pair.candidate)}</div>`;
  }
  function paint(node, key, run, data) {
    const view = node.dataset.reviewView;
    const selected = selections.get(key) || {};
    const sample = data.slow.find(r => r.baseline.trace === selected.trace) || data.slow[0];
    const workload = scenarios[data.scenario] || data.scenario || "워크로드 미기록";
    const model = data.baseline_model || run.model;
    const models = data.candidate_model && data.candidate_model !== model
      ? `기준 ${esc(model)} → 후보 ${esc(data.candidate_model)}` : esc(model);
    const meta = `<p class="req-meta">${esc(workload)} · ${models} · ${modeName(run)} · ${node.dataset.repeat}회차</p>`;
    const title = view === "reports" ? "질문별 품질 비교" : view === "pipeline" ? "요청에서 찾은 비교 후보" : "느린 요청";
    let content = "";
    if (view === "reports" && data.regressions.length) {
      const index = Math.min(selected.regression ?? (sample ? -1 : 0), data.regressions.length - 1);
      content = `<label>품질 회귀 ${data.regressions.length}건<select data-review-drop>${sample ? `<option value="-1" ${index===-1?"selected":""}>선택한 기준 요청 · ${esc(sample.case)}</option>` : ""}${data.regressions.map((r,i)=>`<option value="${i}" ${i===index?"selected":""}>${esc(r.case)} · ${esc(r.question || "질문 원문 미기록")}</option>`).join("")}</select></label>${comparison(index === -1 ? sample : data.regressions[index])}`;
    } else if (!sample) {
      content = '<p class="sub">이 회차에 표시할 요청별 완료 시간 기록이 없습니다.</p>';
    } else if (view === "reports") {
      content = `<p>판정서에 기록된 회귀 ${data.regression_count == null ? "미집계" : data.regression_count + "건"} · 선택한 요청의 전후 응답</p>${comparison(sample)}`;
    } else if (view === "pipeline") {
      content = `<h3>${esc(sample.question || sample.case)}</h3><p>기준 완료 시간 ${ms(sample.baseline.e2e)} · ${esc(sample.case)}</p>`;
      if (sample.prefix_candidate) {
        content += `<div class="req-candidate"><strong>Prefix caching</strong><p>같은 문서 목록을 검색한 기준 요청 ${sample.same_sources}건 중 후속 질문 ${sample.followups}건. 후속 질문 TTFT 중앙값은 ${ms(sample.followup_ttft)}입니다.</p>
          <p>문서 순서와 동시성을 고정하고 캐시를 껐을 때와 켰을 때의 후속 질문 TTFT를 비교합니다. 정답과 인용 출처를 함께 검증합니다.</p>
          ${data.prefix_model === model && state.detail.latest.models?.includes(model)
            ? '<button class="primary" data-review-config>캐시 비교 조건 검토</button>'
            : `<p>내장 비교 프로필 · ${esc(data.prefix_model)}. 기준 모델 ${esc(model)}에 맞는 프로필과 엔드포인트를 준비하세요.</p>`}</div>`;
      } else {
        content += '<p>이 요청에는 반복 문서의 후속 질문을 확인할 근거가 부족합니다. 다른 요청이나 수집된 서빙 지표를 확인하세요.</p>';
      }
      content += `<button class="inline" data-report="${esc(run.id)}" data-report-repeat="${Number(node.dataset.repeat)-1}">이 회차 리포트 →</button>`;
    } else {
      const measures = [["요청 발행 지연",sample.dispatch],["문서 검색",sample.stages.retrieve],["프롬프트 구성",sample.stages.build_prompt],[run.mode === "fixture" ? "합성 응답 생성" : "모델 호출 전체",sample.stages.generate]];
      content = `<label>기준 요청 ${data.count}건 중 완료 시간이 긴 ${data.slow.length}건<select data-review-sample>${data.slow.map(r=>`<option value="${esc(r.baseline.trace)}" ${r===sample?"selected":""}>${esc(r.question || r.case)} · ${ms(r.baseline.e2e)}</option>`).join("")}</select></label>
        <div class="req-times">${measures.map(([label,value])=>`<div><small>${label}</small><b>${ms(value)}</b></div>`).join("")}</div>
        <p>요청 시작 기준 · 첫 토큰 ${ms(sample.ttft)} · 완료 ${ms(sample.baseline.e2e)}</p>
        ${sample.baseline.e2e > 0 && sample.dispatch > sample.baseline.e2e / 2
          ? `<p class="sub">부하 생성기가 요청을 발행하기까지 완료 시간의 ${Math.round(100 * sample.dispatch / sample.baseline.e2e)}%를 사용했습니다.</p>` : ""}
        <a class="action-link" href="#pipeline" data-review-pipeline="${esc(run.id)}" data-report-repeat="${Number(node.dataset.repeat)-1}">이 요청의 비교 후보 보기 →</a>`;
    }
    node.innerHTML = `<h2>${title}</h2>${meta}${content}`;
    const update = (field, value) => {
      selections.set(key, {...selected, [field]:value});
      paint(node, key, run, data);
      node.querySelector(field === "trace" ? "[data-review-sample]" : "[data-review-drop]")?.focus();
    };
    const pick = node.querySelector("[data-review-sample]");
    if (pick) pick.onchange = () => update("trace", pick.value);
    const drop = node.querySelector("[data-review-drop]");
    if (drop) drop.onchange = () => update("regression", Number(drop.value));
    const configure = node.querySelector("[data-review-config]");
    if (configure) configure.onclick = () => {
      state.model = model;
      state.recipe = "prefix-cache";
      location.hash = "opt";
    };
  }
  async function hydrate() {
    const node = document.querySelector("[data-review-view]");
    if (!node) return;
    const run = state.detail?.trials.find(r => r.id === node.dataset.reviewRun);
    if (!run) return;
    const url = "/api/reports/" + [state.detail.target.id,run.id,"requests",node.dataset.repeat].map(encodeURIComponent).join("/");
    try {
      if (!results.has(url)) results.set(url, api(url));
      const data = await results.get(url);
      if (node.isConnected) paint(node, url, run, data);
    } catch (e) {
      results.delete(url);
      if (node.isConnected) node.textContent = "요청 기록 조회 실패 · " + e.message;
    }
  }
  return {panel, hydrate, gatewayPanel};
})();
