"use strict";
const benchmarkEvidence = (() => {
  const arms = ["baseline","candidate"];
  const armNames = ["기준 Q4_K_M","후보 Q2_K"];
  const apps = {"policy-qa":"출장 규정 조회", inspection:"설비 사진 점검"};
  const statuses = {correct:"정답·출처 일치", incorrect:"오답·출처 오류", fault_contained:"장애 격리"};
  let workload = "all", measure = "latency", question = "", mode = "품질 회귀";
  let chartGroup = "mode";
  const prompts = {
    "품질 회귀":"기준에서 통과한 문항이 후보에서 실패한 이유를 설명해줘.",
    "지연 분석":"동일한 워크로드에서 첫 토큰 지연과 요청 완료 지연을 어떻게 비교할까?",
    "비교 설계":"공유 모델 설정을 바꾸기 전에 어떤 조건을 고정해야 할까?"
  };
  const names = key => apps[key] || key;
  const metric = (label,value) => `<div><dt>${esc(label)}</dt><dd>${esc(value)}</dd></div>`;
  const details = (label,html) => `<details class="bench-fold"><summary>${label}</summary><div>${html}</div></details>`;
  const activeCases = catalog => catalog.cases.filter(c=>workload==="all" || c.agent===workload);
  const countPass = (cases,arm) => cases.filter(c=>c[arm].status==="correct").length;
  const tag = label => `<span class="bench-tag">${esc(label)}</span>`;
  const selectOptions = (items,selected) => items.map(([v,label])=>`<option value="${esc(v)}" ${v===selected?"selected":""}>${esc(label)}</option>`).join("");

  function caseCard(c) {
    return details(`<span><b>${esc(c.case_id)}</b> ${esc(names(c.agent))}</span>${tag(c.regression?"회귀":statuses[c.candidate.status] || c.candidate.status)}`,
      `<blockquote lang="en">${esc(c.question)}</blockquote>
       <p>기대 응답 · ${esc(c.expected)}　근거 · ${esc(c.source || "빈 출처")}${c.fault_stage?"　장애 주입 · "+esc(c.fault_stage):""}</p>
       <div class="bench-arms">${arms.map((a,i)=>`<section><h4>${armNames[i]}</h4><strong>${esc(c[a].answer ?? "응답 없음")}</strong><div>반환 출처 · ${esc(c[a].source || "빈 출처")}</div><div>${esc(statuses[c[a].status] || c[a].status)} · ${fmt(c[a].e2e_ms," ms")}</div><code>${esc(c[a].trace_id)}</code></section>`).join("")}</div>`);
  }
  function plots(cases) {
    const quality = cases.filter(c=>!c.fault_stage);
    const isTime = measure==="latency", counts = [0,0];
    const rows = quality.map((c,i)=>({
      x:i, label:c.case_id, values:arms.map((arm,j)=>{
        counts[j]+=Number(c[arm].status==="correct");
        return isTime ? c[arm].e2e_ms : counts[j];
      })
    }));
    return `<div class="evidence-grid"><section class="evidence-card"><div class="evidence-head"><div><h3>${isTime?"문항별 요청 완료 시간":"문항 순서별 누적 정답"}</h3><small>${isTime?"요청 시작부터 응답 완료까지 · ms":"정답과 출처가 모두 일치한 문항 · 건"} · 장애 주입 제외</small></div>
      <select aria-label="그래프 지표" id="benchMeasure">${selectOptions([["latency","응답 시간"],["quality","누적 정답"]],measure)}</select></div>
      ${BenchmarkTrend.markup(isTime?"요청 완료 시간":"누적 정답",isTime?" ms":"건",armNames,rows)}</section>
      <section class="evidence-card verdict-card"><h3>정답과 출처</h3><small>업무별 통과 문항 / 품질 문항</small>
      ${Object.entries(apps).filter(([key])=>quality.some(c=>c.agent===key)).map(([key,title])=>{
        const list=quality.filter(c=>c.agent===key);
        return `<div class="pass-group"><h4>${title}</h4>${arms.map((a,i)=>`<div class="pass-row"><small>${armNames[i]}</small><span class="pass-track" aria-hidden="true">${list.map(c=>`<i class="${c[a].status==="correct"?"pass":"miss"}"></i>`).join("")}</span><b>${countPass(list,a)}/${list.length}</b></div>`).join("")}</div>`;
      }).join("")}<small>■ 일치　▧ 불일치</small></section></div>`;
  }
  function modelVersions(catalog) {
    return Object.entries(catalog.deployments.baseline).map(([role])=>{
      const models = [...new Map(arms.map(a=>catalog.deployments[a][role]).map(m=>[m.checkpoint,m])).values()];
      return details(`<span>${role==="text"?"공유 답변 모델":"사진 판독 모델"}</span>${tag(models.length+"개 구성")}`,models.map(m=>
        `<p><b>${esc(m.name)}</b><br>${esc(m.checkpoint)}<br><code>revision ${esc(m.revision)}</code></p>`).join(""));
    }).join("");
  }
  function guide() {
    return `<section class="evidence-card"><h3>평가 방법</h3><ol class="method-strip">${["문항·근거 고정","기준 설정 실행","후보 설정 실행","문항별 응답 대조","회귀 판정"].map(v=>`<li>${v}</li>`).join("")}</ol>
      ${details("통과 기준","기대 응답과 출처 파일명이 모두 일치하면 통과합니다. 근거가 없는 문항의 기대값은 UNKNOWN, 출처는 빈 값입니다.")}
      ${details("장애 주입 문항","모델 호출이 실패하면 답변 생성을 중단해야 통과합니다. 이 문항은 정답률과 지연 통계에서 제외합니다.")}
      ${details("측정 환경",'Apple Silicon CPU에서 설정별로 각 문항을 1회 실행했습니다. GPU 측정값은 없습니다. <a href="#reports">성능 리포트 →</a>')}</section>`;
  }
  function composer() {
    return `<section class="evidence-card"><h3>진단 질문 작성</h3><div class="bench-controls">${Object.keys(prompts).map(k=>`<button data-query-mode="${k}" aria-pressed="${mode===k}">${k}</button>`).join("")}</div>
      <label class="bench-field">질문<textarea id="benchQuestion" maxlength="3600" rows="2" placeholder="${esc(prompts[mode])}">${esc(question)}</textarea></label>
      ${details("도구·모델·자료", `<div class="bench-tools"><a href="#integrations">연동 관리 ↗</a><a href="#mcp">MCP 조회 도구 ↗</a>
        <label>진단 모델<select id="benchChatModel">${selectOptions((state.detail?.latest?.models || []).map(m=>[m,m]),state.model)}</select></label>
        <label>질문에 텍스트 추가<input id="benchFile" type="file" accept=".txt,.md,.json,.csv,text/plain"></label>
        <small role="status" id="benchFileStatus">선택한 파일의 본문을 질문에 추가합니다.</small></div>`)}
      <div class="bench-actions"><button class="quiet" data-use-prompt>예시 질문 넣기</button>
      ${state.selected ? '<button class="primary" data-chat-draft>진단 채팅에서 검토 →</button>' : '<a href="#fleet">진단 대상 연결 →</a>'}</div></section>`;
  }
  function resources() {
    return `<section class="evidence-card"><h3>비교 설정 가져오기</h3><div class="bench-kits">${plans.map(([id,name,goal])=>`<button data-configure="${esc(id)}"><b>${esc(name)}</b><small>${esc(goal)}</small><span aria-hidden="true">↗</span></button>`).join("")}</div></section>`;
  }
  let catalog, pending, loadError;
  async function load() {
    if (pending) return;
    pending = true;
    try {
      const response = await fetch("./static/benchmark-record.json");
      if (!response.ok) throw Error("평가 기록 조회 실패");
      catalog = await response.json();
    } catch { loadError = true; }
    finally { pending = false; }
    if (document.querySelector("[data-bench-loading]")) render();
  }
  function view() {
    if (loadError) return '<section class="evidence-card" role="alert">평가 기록을 불러오지 못했습니다. <button class="quiet" data-retry-bench>다시 조회</button></section>';
    if (!catalog) load();
    if (!catalog) return '<section class="evidence-card" role="status" data-bench-loading>평가 기록 조회 중…</section>';
    const cases = activeCases(catalog), quality=cases.filter(c=>!c.fault_stage), faults=cases.filter(c=>c.fault_stage);
    const changed=cases.filter(c=>c.regression);
    return `<div class="evidence-intro"><div><h2>공유 답변 모델 양자화</h2><p>Qwen2.5-0.5B · Q4_K_M → Q2_K · Apple Silicon CPU 검증 기록</p></div><label>평가 업무<select id="benchWorkload">${selectOptions([["all","모든 업무"],...Object.entries(apps)],workload)}</select></label></div>
      <dl class="bench-facts">${metric("평가 문항",cases.length+"개")}${metric("기준 → 후보 정답",countPass(quality,"baseline")+" → "+countPass(quality,"candidate"))}${metric("기존 정답 회귀",changed.length+"건")}${metric("장애 주입",faults.length+"건")}</dl>
      ${plots(cases)}
      <section class="evidence-card"><div class="evidence-head"><div><h3>같은 요청의 두 응답</h3><small>문항을 열어 원문, 기대값, 반환 출처와 trace ID 확인</small></div>${tag("전체 판정 · "+(catalog.decision==="reject"?"후보 기각":catalog.decision))}</div>
      ${[...changed,...cases.filter(c=>!c.regression)].slice(0,3).map(caseCard).join("")}
      ${cases.length>3?details("나머지 "+(cases.length-3)+"개 문항 보기", [...changed,...cases.filter(c=>!c.regression)].slice(3).map(caseCard).join("")):""}</section>
      <div class="evidence-grid"><section class="evidence-card"><h3>검증에 사용한 모델 버전</h3>${modelVersions(catalog)}</section>${guide()}</div>
      ${resources()}${composer()}`;
  }

  function recent(detail) {
    if (!detail) return "";
    const runs = [...detail.trials].sort((a,b)=>a.started-b.started);
    const dayKey = t=>new Date(t*1000).toLocaleDateString("sv-SE");
    const days = [...new Set(runs.map(r=>dayKey(r.started)))];
    const series = chartGroup==="mode" ? ["CPU 리허설","GPU 실측"] : [...new Set(runs.map(r=>r.model))];
    const group = run => chartGroup==="mode" ? Number(run.mode==="live") : series.indexOf(run.model);
    const counts = series.map(()=>0);
    const rows = days.map(day=>{
      for (const run of runs.filter(r=>dayKey(r.started)===day && r.status==="complete")) counts[group(run)]++;
      return {label:day,short:day.slice(5),x:Date.parse(day),values:[...counts]};
    });
    const preview = runs.filter(r=>r.mode!=="live" || r.status!=="complete").reverse();
    const previewGroups = new Map();
    const statusCounts = new Map();
    for (const run of preview) {
      if (!previewGroups.has(run.model)) previewGroups.set(run.model,[]);
      previewGroups.get(run.model).push(run);
      statusCounts.set(run.status,(statusCounts.get(run.status) || 0)+1);
    }
    const statusSummary = [...statusCounts].map(([key,n])=>tag((verdicts[key] || key)+" "+n+"건")).join(" ");
    const runRow = r=>`<div class="bench-run"><span><b>${esc(planTitle(r.recipe))}</b><small>${esc(r.model)} · ${esc(new Date(r.started*1000).toLocaleString("ko-KR"))} · ${esc(r.mode==="live"?"GPU 실측":"CPU 리허설")}</small></span>
      ${r.status==="complete"?`<button class="inline" data-report="${esc(r.id)}">리포트 →</button>`:tag(verdicts[r.status] || r.status)}</div>`;
    return `<section class="evidence-card"><div class="evidence-head"><h3>날짜별 누적 완료 실행</h3>
      <select id="benchGroup" aria-label="실행 이력 집계">${selectOptions([["mode","측정 환경별"],["model","모델별"]],chartGroup)}</select></div><small>선택한 대상 · 최근 실행 최대 20건 · 브라우저 현지 날짜</small>
      ${rows.length?BenchmarkTrend.markup("날짜별 누적 완료 실행","건",series,rows):empty("비교 실행이 완료되면 누적 이력이 쌓여요.")}</section>
      <section class="evidence-card"><h3>실행 기록</h3>${[...days].reverse().map(day=>details(esc(day),runs.filter(r=>dayKey(r.started)===day).reverse().map(runRow).join(""))).join("") || empty("실행 기록이 없습니다.")}
      ${details("예비 실행 · "+preview.length+"건", preview.length?statusSummary+[...previewGroups].map(([model,records])=>
        details(esc(model)+" · "+records.length+"건",records.map(runRow).join(""))).join(""):"CPU 리허설과 미완료 GPU 실행이 여기에 표시돼요.")}</section>`;
  }
  document.addEventListener("change", e=>{
    if (e.target.id==="benchWorkload") workload=e.target.value;
    else if (e.target.id==="benchGroup") chartGroup=e.target.value;
    else if (e.target.id==="benchMeasure") measure=e.target.value;
    else return;
    render();
    document.getElementById(e.target.id)?.focus({preventScroll:true});
  });
  document.addEventListener("change", async e=>{
    if (e.target.id!=="benchFile") return;
    const file=e.target.files[0], field=document.querySelector("#benchQuestion");
    const status=document.querySelector("#benchFileStatus");
    if (!file) return;
    try {
      if(file.size>16000) throw Error("질문에 넣을 짧은 텍스트 파일을 선택하세요.");
      const value = new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer()).trim();
      if (!value || value.includes("\0")) throw Error("UTF-8 텍스트 파일을 선택하세요.");
      const draft=[field.value.trim(),value].filter(Boolean).join("\n\n");
      if(draft.length>field.maxLength) throw Error("파일 본문을 포함해 최대 3,600자까지 입력할 수 있습니다.");
      if (!field.isConnected) return;
      question=field.value=draft;
      status.textContent=file.name+" 본문을 추가했습니다.";
    } catch(err) {status.textContent=err.message;}
    e.target.value="";
  });
  document.addEventListener("input",e=>{ if (e.target.id==="benchQuestion") question=e.target.value; });
  document.addEventListener("click",e=>{
    const b=e.target.closest("button");
    if (!b) return;
    if (b.hasAttribute("data-retry-bench")) { loadError=false; render(); }
    if (b.dataset.queryMode) {
      mode=b.dataset.queryMode;
      b.parentElement.querySelectorAll("button").forEach(x=>x.setAttribute("aria-pressed",x===b));
      document.querySelector("#benchQuestion").placeholder=prompts[mode];
    }
    if (b.hasAttribute("data-use-prompt")) {
      question=prompts[mode];
      const field=document.querySelector("#benchQuestion"); field.value=question; field.focus();
    }
    if (b.hasAttribute("data-chat-draft")) {
      const selectedModel=document.querySelector("#benchChatModel")?.value;
      if(selectedModel && state.detail?.latest.models.includes(selectedModel)) {
        state.model=selectedModel;
        scope();
      }
      openChat();
      document.querySelector("#question").value=question.trim() || prompts[mode];
    }
  });
  return {view,recent};
})();
