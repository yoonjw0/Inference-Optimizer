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
    return "";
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
    if (view === "overview") return `<div class="trace-explorer" data-review-view="overview" data-review-run="${esc(run?.id || "")}" data-repeat="${repeat+1}"><p>요청 기록 조회 중…</p></div>`;
    if (!run) return "";
    return `<section class="panel req-review" data-review-view="${view}" data-review-run="${esc(run.id)}" data-repeat="${repeat + 1}" tabindex="-1" aria-label="요청 분석"><p>요청 기록 조회 중…</p></section>`;
  }
  function answerCard(label, record) {
    if (!record) return `<div><h3>${label}</h3><p>응답 원자료 없음</p></div>`;
    const status = record.valid == null ? "판정 없음" : record.valid ? "통과" : "실패";
    return `<div><h3>${label} <small>${status} · ${ms(record.e2e)}</small></h3><p>${esc(record.answer ?? "응답 없음")}</p>
      <small>인용 출처 · ${esc(record.source || "없음")}</small>${record.error ? `<p>${esc(record.error)}</p>` : ""}
      <small>Trace · <code>${esc(record.trace)}</code></small></div>`;
  }
  // Archived benchmark prompts stay available verbatim in the request details.
  function questionTitle(pair) {
    const legacy = /^(TRV0\d)의 (숙박한도|초과승인자|분실증빙) 값만 알려줘\.$/.exec(pair.question || "");
    if (legacy) {
      const subjects = {숙박한도:"출장 숙박비 한도", 초과승인자:"숙박비 한도 초과 시 승인 담당자", 분실증빙:"출장 영수증 분실 시 제출 서류"};
      return subjects[legacy[2]];
    }
    if (pair.question === "ZXMISSING 제타행성은?") return "문서에 답이 없는 질문";
    return pair.question || "질문 원문 미기록";
  }
  function originalPrompt(pair) {
    return pair.question && questionTitle(pair) !== pair.question
      ? `<details class="trace-original"><summary>기록된 질문 원문</summary><p>${esc(pair.question)}</p></details>` : "";
  }
  function comparison(pair) {
    return `<h3>${esc(questionTitle(pair))}</h3>${originalPrompt(pair)}<div class="req-answers">${answerCard("기준",pair.baseline)}${answerCard("후보",pair.candidate)}</div>`;
  }
  const sourcesByTarget = new Map();
  const narrow = matchMedia("(max-width: 800px)");
  const numeric = v => v == null ? "—" : v.toLocaleString("ko-KR", {maximumFractionDigits: 3});

  function traceDetails(item, run, repeat) {
    const benchmark = Boolean(item.sample);
    const sample = item.sample;
    const stages = benchmark ? [
      ["요청 전송 대기", sample.dispatch], ["문서 검색", sample.stages.retrieve],
      ["프롬프트 구성", sample.stages.build_prompt],
      [run.mode === "fixture" ? "모의 응답 생성" : "모델 호출", sample.stages.generate]
    ] : [["게이트웨이 왕복", item.e2e]];
    const durations = stages.map(([label,value]) => {
      const width = item.e2e > 0 && value != null ? Math.min(100, 100 * value / item.e2e) : 0;
      return `<div class="trace-stage"><span>${label}</span><strong>${ms(value)}</strong>
        <div class="trace-track" aria-hidden="true"><i style="width:${width}%"></i></div></div>`;
    }).join("");
    const action = benchmark
      ? `<a class="action-link" href="#pipeline" data-review-pipeline="${esc(run.id)}" data-report-repeat="${repeat-1}">비교 조건 보기 →</a>`
      : `<button class="inline" data-gateway-request="${esc(item.id)}">서빙 지표 보기 →</button>`;
    return `<div class="trace-detail-head"><button type="button" class="trace-back" data-trace-back>← 목록</button><h2 tabindex="-1">구간별 소요 시간</h2></div>
      <div class="trace-detail-body"><h3>${esc(item.title)}</h3><p class="trace-model">${esc(item.model)}</p>${benchmark ? originalPrompt(sample) : ""}
      <dl class="trace-kpis"><div><dt>${benchmark ? "전체 응답 시간" : "왕복 시간"}</dt><dd>${ms(item.e2e)}</dd></div>
      <div><dt>첫 토큰까지</dt><dd>${ms(item.ttft)}</dd></div></dl>
      ${durations}<p class="trace-id">${benchmark ? "Trace ID" : "Request ID"} <code>${esc(item.id)}</code></p>${action}</div>`;
  }

  function paintOverview(node, key, run, data, focus) {
    const detail = state.detail;
    const gateway = (detail.slow_gateway || []).map(r => ({
      id:String(r.id), title:"게이트웨이 요청 #" + r.id, subtitle:(r.failed ? "오류" : "완료") + " · " + new Date(r.at*1000).toLocaleTimeString("ko-KR"),
      model:r.model, e2e:r.ms, ttft:null
    }));
    const baseline = (data?.slow || []).map(r => ({
      id:r.baseline.trace, title:questionTitle(r), subtitle:scenarios[data.scenario] || "비교 실행", model:data.baseline_model || run.model,
      e2e:r.baseline.e2e, ttft:r.ttft, sample:r
    }));
    const entry = history.state?.ioTrace;
    const requested = entry?.key === key ? entry.source : sourcesByTarget.get(detail.target.id);
    const source = gateway.length && (requested === "Gateway" || !baseline.length) ? "Gateway" : "Benchmark";
    const items = source === "Gateway" ? gateway : baseline;
    const field = source === "Benchmark" ? "trace" : "gateway";
    const selection = selections.get(key) || {};
    const isDetail = entry?.key === key && entry.source === source && items.some(r=>r.id === entry.id);
    const active = items.find(r => r.id === (isDetail ? entry.id : selection[field])) || items[0];
    if (isDetail && selection[field] !== active.id) selections.set(key,{...selection,[field]:active.id});
    node.dataset.screen = isDetail ? "detail" : "list";
    const context = source === "Gateway" ? `최근 요청 최대 100건 중 왕복 시간이 긴 ${items.length}건${detail.target.demo ? " · 합성 데모" : ""}`
      : run ? `${modeName(run)} · ${node.dataset.repeat}회차 · 기준 요청 ${data?.count ?? 0}건 중 ${items.length}건` : "기준 요청 기록 없음";
    const switches = gateway.length && baseline.length ? `<div class="trace-sources">${["Benchmark","Gateway"].map(s =>
      `<button data-trace-source="${s}" aria-pressed="${s===source}">${s}</button>`).join("")}</div>` : "";
    const rows = items.map(r=>`<tr data-row-id="${esc(r.id)}" class="${r===active?"current":""}"><td>
      <button type="button" data-trace-id="${esc(r.id)}" aria-pressed="${r===active}"><strong>${esc(r.title)}</strong>
      <small>${esc(r.subtitle)} · ${esc(r.model)}</small></button></td>
      <td>${numeric(r.ttft)}</td><td>${numeric(r.e2e)}</td></tr>`).join("");
    node.innerHTML = `<section class="trace-list"><header><h2>응답 시간이 긴 요청</h2><p>${context}</p>${switches}</header>
      ${rows ? `<table aria-label="응답 시간이 긴 요청"><thead><tr><th scope="col">요청 / 모델</th><th scope="col">첫 토큰 <small>ms</small></th><th scope="col" aria-sort="descending">${source==="Gateway"?"왕복 시간":"전체 시간"} ↓ <small>ms</small></th></tr></thead><tbody>${rows}</tbody></table>`
      : '<p class="trace-empty">저장된 요청이 없습니다. 비교 실행을 완료하거나 게이트웨이로 요청을 보내세요.</p>'}</section>
      <section class="trace-detail">${active ? traceDetails(active,run,Number(node.dataset.repeat))
      : '<header><h2>구간별 소요 시간</h2></header><p class="trace-empty">수집된 요청이 없습니다.</p>'}</section>`;
    const activeButton = () => node.querySelector(".current [data-trace-id]");
    node.onclick = event => {
      const toggle = event.target.closest("[data-trace-source]");
      if (toggle) {
        sourcesByTarget.set(detail.target.id,toggle.dataset.traceSource);
        paintOverview(node,key,run,data);
        node.querySelector('[data-trace-source][aria-pressed="true"]')?.focus();
        return;
      }
      if (event.target.closest("[data-trace-back]")) { history.back(); return; }
      const row = event.target.closest("[data-row-id]");
      if (!row) return;
      const id = row.dataset.rowId;
      selections.set(key,{...selection,[field]:id});
      if (narrow.matches) history.pushState({...history.state, ioTrace:{key,source,id,target:detail.target.id,run:run?.id,repeat:Number(node.dataset.repeat)}}, "");
      else if (entry?.key === key) history.replaceState({...history.state, ioTrace:{key,source,id,target:detail.target.id,run:run?.id,repeat:Number(node.dataset.repeat)}}, "");
      paintOverview(node,key,run,data,narrow.matches ? "detail" : "row");
    };
    if (focus === "row") activeButton()?.focus();
    if (focus === "detail") node.querySelector(".trace-detail h2")?.focus();
  }

  window.addEventListener("popstate", () => {
    if (["overview","requests"].includes(state.view) && document.querySelector(".trace-explorer")) {
      hydrate(history.state?.ioTrace ? "detail" : "row");
    }
  });

  function paint(node, key, run, data) {
    const view = node.dataset.reviewView;
    const selected = selections.get(key) || {};
    const sample = data.slow.find(r => r.baseline.trace === selected.trace) || data.slow[0];
    const workload = scenarios[data.scenario] || data.scenario || "워크로드 미기록";
    const model = data.baseline_model || run.model;
    const models = data.candidate_model && data.candidate_model !== model
      ? `기준 ${esc(model)} → 후보 ${esc(data.candidate_model)}` : esc(model);
    const meta = `<p class="req-meta">${esc(workload)} · ${models} · ${modeName(run)} · ${node.dataset.repeat}회차</p>`;
    const title = view === "reports" ? "질문별 품질 비교" : view === "pipeline" ? (sample?.prefix_candidate ? "Prefix caching" : "요청 기록") : "응답 시간이 긴 요청";
    let content = "";
    if (view === "reports" && data.regressions.length) {
      const index = Math.min(selected.regression ?? (sample ? -1 : 0), data.regressions.length - 1);
      content = `<label>품질 회귀 ${data.regressions.length}건<select data-review-drop>${sample ? `<option value="-1" ${index===-1?"selected":""}>선택한 요청 · ${esc(questionTitle(sample))}</option>` : ""}${data.regressions.map((r,i)=>`<option value="${i}" ${i===index?"selected":""}>${esc(questionTitle(r))}</option>`).join("")}</select></label>${comparison(index === -1 ? sample : data.regressions[index])}`;
    } else if (!sample) {
      content = '<p class="sub">이 회차에는 요청별 완료 시간이 없습니다.</p>';
    } else if (view === "reports") {
      content = `<p>판정서에 기록된 회귀 ${data.regression_count == null ? "미집계" : data.regression_count + "건"} · 선택한 요청의 전후 응답</p>${comparison(sample)}`;
    } else if (view === "pipeline") {
      content = `<h3>${esc(questionTitle(sample))}</h3>${originalPrompt(sample)}<p> 전체 응답 시간 ${ms(sample.baseline.e2e)}</p>`;
      if (sample.prefix_candidate) {
        content += `<div class="req-candidate"><p>같은 문서를 검색한 요청 ${sample.same_sources}건 · 후속 질문 ${sample.followups}건</p><p>Follow-up TTFT · median · ${ms(sample.followup_ttft)}</p>
          <details><summary>비교 조건</summary><p>캐시를 끈 상태와 켠 상태에서 같은 질문을 반복합니다. 문서 순서와 동시 요청 수를 고정하고 첫 토큰 시간, 정답, 인용 출처를 비교합니다.</p></details>
          ${data.prefix_model === model && state.detail.latest.models?.includes(model)
            ? '<button class="primary" data-review-config>캐시 비교 설정 열기</button>'
            : `<p>내장 비교 프로필 · ${esc(data.prefix_model)}. 기준 모델 ${esc(model)}에 맞는 프로필과 엔드포인트를 준비하세요.</p>`}</div>`;
      } else {
        content += '<p>같은 문서를 사용한 후속 질문이 확인되지 않았습니다.</p>';
      }
      content += `<button class="inline" data-report="${esc(run.id)}" data-report-repeat="${Number(node.dataset.repeat)-1}">${node.dataset.repeat}회차 결과 보기 →</button>`;
    }
    node.innerHTML = `<h2>${title}</h2>${meta}${content}`;
    const update = (field, value) => {
      selections.set(key, {...selected, [field]:value});
      paint(node, key, run, data);
      node.querySelector("[data-review-drop]")?.focus();
    };
    const drop = node.querySelector("[data-review-drop]");
    if (drop) drop.onchange = () => update("regression", Number(drop.value));
    const configure = node.querySelector("[data-review-config]");
    if (configure) configure.onclick = () => {
      state.model = model;
      state.recipe = "prefix-cache";
      location.hash = "opt";
    };
  }
  async function hydrate(focus) {
    const node = document.querySelector("[data-review-view]");
    if (!node) return;
    const run = state.detail?.trials.find(r => r.id === node.dataset.reviewRun);
    if (!run) {
      if (node.dataset.reviewView === "overview" && state.detail) paintOverview(node,state.detail.target.id,null,null,focus);
      return;
    }
    const url = "/api/reports/" + [state.detail.target.id,run.id,"requests",node.dataset.repeat].map(encodeURIComponent).join("/");
    try {
      if (!results.has(url)) results.set(url, api(url));
      const data = await results.get(url);
      if (!node.isConnected) return;
      if (node.dataset.reviewView === "overview") paintOverview(node,url,run,data,focus);
      else paint(node,url,run,data);
    } catch (e) {
      results.delete(url);
      if (node.isConnected) node.textContent = "요청 기록 조회 실패 · " + e.message;
    }
  }
  return {panel, hydrate, gatewayPanel};
})();
