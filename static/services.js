"use strict";
const serviceMap = (() => {
  const metrics = {
    ttft: ["첫 토큰 지연 P95", "ms", "이하"], e2e: ["전체 응답 시간 P95", "ms", "이하"],
    tpot: ["토큰당 생성 시간 P95", "ms/tok", "이하"], throughput: ["출력 처리량", "tok/s", "이상"]
  };
  let examples = false, selectedId = "", draft = "", notice = "";
  const targetFor = id => state.rows.find(r => r.target.id === id);
  const depKey = b => JSON.stringify([b.target, b.model]);
  const icon = name => `<i aria-hidden="true" class="ui-icon" data-icon="${name}"></i>`;
  const action = (key, text, style="quiet") => `<button type="button" class="${style}" data-app-action="${key}">${text}</button>`;
  const sample = () => action("examples","샘플 앱 보기 →","inline");
  const apps = () => state.services || [];
  const current = () => {const id=sessionStorage.getItem("io.demo.app");if(id){selectedId=id;sessionStorage.removeItem("io.demo.app")}return apps().find(s=>s.id===selectedId) || apps()[0];};
  function registration() {
    return `<form data-app-form="register" class="app-form">
      <label>애플리케이션 이름<textarea name="names" required rows="3" placeholder="이름을 입력하거나 기존 목록을 한 줄에 하나씩 붙여넣으세요">${esc(draft)}</textarea></label>
      <div class="app-import"><label class="app-file">${icon("layers-3")} 파일에서 가져오기<input type="file" name="catalogFile" accept=".json,.txt"></label><small>이름 목록 TXT 또는 OpenTelemetry JSON</small></div>
      <p role="alert"></p><div class="app-submit"><small>중복된 이름은 한 번만 등록됩니다.</small><button class="primary">등록</button></div></form>`;
  }
  function goalText(s) {
    const [label,unit,direction] = metrics[s.metric] || [];
    return label ? [label,s.goal!=null?`${s.goal} ${unit} ${direction}`:""].filter(Boolean).join(" · ") : "";
  }
  function bindingRow(s,b) {
    const r=targetFor(b.target);
    const peers=apps().filter(x=>x.id!==s.id && x.bindings.some(link=>depKey(link)===depKey(b)));
    const available=r?.latest?.status==="online" && r.latest.models?.includes(b.model);
    return `<div class="service-binding"><div><strong class="brand-model-row">${modelBoard.logo(b.model)}<span>${esc(b.model)}</span></strong><small>${esc(r?.target.name)}${r?.target.demo?" · 합성 데모":""}</small>
      ${peers.length?`<small>이 모델을 함께 호출 · ${peers.map(x=>esc(x.name)).join(", ")}</small>`:""}</div>
      ${available?`<button class="quiet" data-app-diagnose="${esc(depKey(b))}">서빙 진단</button>`:"<small>모델 목록 미확인</small>"}</div>`;
  }
  function scenarioCard(c) {
    const r=c.result;
    return `<article class="scenario-entry"><div class="panelhead"><h4>${esc(c.title)}</h4>
      <button class="inline" data-app-result="${esc(c.id)}">결과 가져오기</button></div>
      ${c.request?row("재현 조건",esc(c.request)):""}${c.expected?row("기대 동작",esc(c.expected)):""}
      ${r?`<div class="scenario-reading"><small>애플리케이션 E2E · P95</small><strong>${fmt(r.baseline_ms)} → ${fmt(r.candidate_ms)} ms</strong>
      <small>${esc(r.run)} · 동일 요청 ${r.count}쌍 · 품질 채점 ${r.scored}쌍 · ${r.scored?"회귀 "+r.regressions+"건":"품질 미측정"}</small></div>`:'<small class="sub">비교 결과 대기</small>'}</article>`;
  }
  function detail(s) {
    return `<section class="panel app-detail"><div class="panelhead"><h2>${esc(s.name)}</h2>${action("rename","관리")}</div>
      <div class="app-segment"><div class="panelhead"><h3>${icon("server")} 모델 서빙</h3>${action("bindings","모델 연결","inline")}</div>
      ${s.bindings.length?s.bindings.map(b=>bindingRow(s,b)).join(""):'<p class="sub">연결된 모델이 없습니다.</p>'}
      ${s.metric?row("진단 목표",esc(goalText(s))):""}</div>
      <div class="app-segment"><div class="panelhead"><h3>${icon("network")} 검증 시나리오</h3>${action("scenario","+ 시나리오 추가","inline")}</div>
      ${s.workload||s.quality?`<div class="scenario-entry"><h4>기존 검증 조건</h4>${s.workload?row("재현 조건",esc(s.workload)):""}${s.quality?row("기대 동작",esc(s.quality)):""}</div>`:""}
      ${s.scenarios?.length?s.scenarios.map(scenarioCard).join(""):'<p class="sub">실제 사용 흐름과 담당자가 아는 예외 조건을 기록하고, 같은 요청의 변경 전후 결과를 비교하세요.</p>'}</div></section>`;
  }
  function view() {
    if(examples) return action("examples","← 애플리케이션 목록","quiet service-back")+serviceExamples.view();
    const s=current();
    if(!s) return `<section class="app-start"><header>${icon("layers-3")}<h2>애플리케이션 등록</h2></header>${registration()}</section>
      <div class="app-foot">${sample()}</div>`;
    return `<div class="app-toolbar"><strong>애플리케이션 ${apps().length}개 · 합성 운영 데이터</strong><div>${sample()} ${action("register","+ 등록","primary")}</div></div>
      ${notice?`<p class="app-notice" role="status">${esc(notice)}</p>`:""}
      <div class="app-layout"><div class="app-list" aria-label="애플리케이션 목록">${apps().map(a=>
        `<button data-app-id="${esc(a.id)}" aria-pressed="${a.id===s.id}"><strong>${esc(a.name)}</strong><small>모델 ${a.bindings.length} · 시나리오 ${a.scenarios?.length || 0}</small></button>`).join("")}</div>${detail(s)}</div>`;
  }

  function modal(title,kind,fields,submit="저장") {
    showInfo(title,`<form class="app-form" data-app-form="${kind}">${fields}<p role="alert"></p><div class="app-submit"><button class="primary">${submit}</button></div></form>`);
  }
  function editBindings(s) {
    const options=new Map();
    for (const {target,latest} of state.rows) for (const model of latest?.models || []) {
      const b={target:target.id,model}; options.set(depKey(b),b);
    }
    const checked=new Set(s.bindings.map(depKey));
    for (const b of s.bindings) options.set(depKey(b),b);
    modal("호출 모델 연결","bindings",Array.from(options,([key,b])=>
      `<label class="app-check"><input type="checkbox" name="binding" value="${esc(key)}" ${checked.has(key)?"checked":""}><span>${esc(b.model)}<small>${esc(targetFor(b.target)?.target.name)}</small></span></label>`).join("") ||
      '<p>연결된 엔드포인트가 없습니다. <a href="#integrations">연동 열기</a></p>');
  }

  function namesFromTrace(doc) {
    if(!Array.isArray(doc.resourceSpans)) throw Error("OTLP JSON의 resourceSpans 목록을 확인하세요.");
    const names=new Set();
    for (const resource of doc.resourceSpans) {
      const attributes=resource?.resource?.attributes || [];
      const attr=key=>attributes.find(a=>a.key===key)?.value?.stringValue?.trim();
      const name=attr("service.name"), ns=attr("service.namespace");
      if(name && !/^unknown_service($|:)/.test(name)) names.add(ns?ns+"/"+name:name);
    }
    if(!names.size) throw Error("service.name을 찾을 수 없습니다.");
    return [...names].join("\n");
  }

  function update(s,patch) {
    const {name,metric,goal,workload,quality,bindings}=s;
    return api(`/api/services/${s.id}?revision=${s.revision}`,"PUT",{name,metric,goal,workload,quality,bindings,...patch});
  }
  function results(sid) {
    modal("애플리케이션 측정 결과","results",`<input type="hidden" name="scenario" value="${esc(sid)}">
      <p>같은 입력을 기준·후보 모델로 각각 실행한 뒤, 애플리케이션 요청 시작부터 응답 완료까지 측정한 결과를 가져오세요.</p>
      <label>측정 결과 파일<input type="file" name="report" accept=".json" required></label>
      <details><summary>JSON 형식</summary><p>input_sha256에 입력의 SHA-256 해시를 지정하세요. passed는 정답·예외 규칙의 통과 여부입니다(선택).</p>
      <pre>${esc(JSON.stringify({run:"배포 전후 비교",baseline:[{case_id:"case-1",input_sha256:"<64자리 소문자 16진수>",e2e_ms:820,passed:true}],candidate:[{case_id:"case-1",input_sha256:"<같은 입력 지문>",e2e_ms:610,passed:true}]},null,2))}</pre></details>`,"결과 가져오기");
  }
  async function diagnose(s,key) {
    const b=s.bindings.find(x=>depKey(x)===key);
    const d=await api(`/api/diagnosis/${b.target}?model=${encodeURIComponent(b.model)}`);
    showInfo(s.name+" · 서빙 진단",`${row("모델",esc(b.model))}<p>${esc(d.message)}</p>${d.evidence.map(t=>`<p>${esc(t)}</p>`).join("")}
      <div class="app-submit">${action("goal","진단 후 목표 설정")}${d.recipe?action("plan","비교 설정 보기","primary"):""}</div>`);
    const plan=$('[data-app-action="plan"]');
    if(plan) plan.onclick=async()=>{try {await selectTarget(b.target,b.model); state.recipe=d.recipe; $("#info").close(); location.hash="opt";}catch(e){error(e);}};
  }

  document.addEventListener("click",e=>{
    const b=e.target.closest("button"); if(!b) return;
    const s=current(), k=b.dataset.appAction;
    if(b.dataset.appId){selectedId=b.dataset.appId; notice=""; render(); return;}
    if(b.dataset.appResult) results(b.dataset.appResult);
    if(b.dataset.appDiagnose) diagnose(s,b.dataset.appDiagnose).catch(error);
    if(k==="examples"){examples=!examples; render();}
    if(k==="register") showInfo("애플리케이션 등록",registration());
    if(k==="bindings") editBindings(s);
    if(k==="rename") modal("애플리케이션 관리","rename",`<label>이름<input name="name" maxlength="100" required value="${esc(s.name)}"></label>${action("remove","애플리케이션 삭제","inline")}`);
    if(k==="remove" && confirm(s.name+"의 시나리오와 측정 기록도 함께 삭제할까요?"))
      api(`/api/services/${s.id}?revision=${s.revision}`,"DELETE").then(()=>{notice="";$("#info").close();return sync();}).catch(error);
    if(k==="scenario") modal("검증 시나리오 추가","scenario",`<label>사용자가 하는 일<input name="title" required maxlength="100" placeholder="예: 증빙 사진으로 출장비 정산"></label>
      <label>재현 조건 <small>선택</small><textarea name="request" maxlength="2000" rows="3" placeholder="입력, 앞선 대화, 권한 등 결과에 영향을 주는 조건"></textarea></label>
      <label>기대 동작과 예외 <small>선택</small><textarea name="expected" maxlength="2000" rows="3" placeholder="담당자가 확인해야 하는 예외나 답변을 보류해야 하는 경우"></textarea></label>`);
    if(k==="goal") modal("진단 후 목표 설정","goal",`<label>지표<select name="metric">${Object.entries(metrics).map(([id,[name,unit]])=>`<option value="${id}" ${s.metric===id?"selected":""}>${name} (${unit})</option>`).join("")}</select></label>
      <label>목표값<input name="goal" type="number" min="0" step="any" required value="${esc(s.goal)}"></label>`);
  });
  document.addEventListener("input",e=>{if(e.target.matches('[data-app-form="register"] textarea')) draft=e.target.value;});
  document.addEventListener("change",async e=>{
    if(e.target.name!=="catalogFile") return;
    const f=e.target.form, file=e.target.files[0]; if(!file) return;
    try {
      if(file.size>8*1024*1024) throw Error("8 MB 이하 파일을 선택하세요.");
      const raw=await file.text();
      const names=file.name.toLowerCase().endsWith(".json")?namesFromTrace(JSON.parse(raw)):raw;
      draft=[draft.trim(),names.trim()].filter(Boolean).join("\n"); f.elements.names.value=draft;
      f.querySelector('[role="alert"]').textContent="";
    } catch(err){f.querySelector('[role="alert"]').textContent=err.message;}
    e.target.value="";
  });
  document.addEventListener("submit",async e=>{
    const f=e.target, kind=f.dataset.appForm; if(!kind)return;
    e.preventDefault(); const data=new FormData(f), s=current();
    const submit=f.querySelector('button[type="submit"],button.primary'); submit.disabled=true;
    try {
      if(kind==="register"){
        const names=data.get("names").split(/\r?\n/).map(n=>n.trim()).filter(Boolean);
        if(!names.length || names.length>500 || names.some(n=>n.length>100)) throw Error("이름은 각 100자 이내로, 한 번에 1~500줄까지 입력하세요.");
        const r=await api("/api/services/import","POST",{names});
        selectedId=r.created[0] || apps().find(a=>a.name===names[0])?.id;
        notice=`${r.created.length}개 등록 · 기존 또는 중복 이름 ${r.skipped}개 건너뜀`; draft="";
      }
      if(kind==="bindings") await update(s,{bindings:data.getAll("binding").map(k=>{const [target,model]=JSON.parse(k);return {target,model};})});
      if(kind==="rename") await update(s,{name:data.get("name")});
      if(kind==="goal") {const goal=Number(data.get("goal")); if(goal<=0)throw Error("0보다 큰 목표값을 입력하세요."); await update(s,{metric:data.get("metric"),goal});}
      if(kind==="scenario") await api(`/api/services/${s.id}/scenarios`,"POST",Object.fromEntries(data));
      if(kind==="results"){
        const file=data.get("report"); if(file.size>4*1024*1024)throw Error("4 MB 이하 결과 파일을 선택하세요.");
        const report=JSON.parse(await file.text());
        await api(`/api/services/${s.id}/scenarios/${data.get("scenario")}/results`,"POST",report);
      }
      if($("#info").open) $("#info").close();
      await sync();
    } catch(err){f.querySelector('[role="alert"]').textContent=err.message;}
    finally {submit.disabled=false;}
  });
  return {view};
})();
