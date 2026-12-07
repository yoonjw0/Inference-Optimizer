"use strict";
// Pure, conservative diagnosis of existing Serving telemetry. Never infer zero from missing data.
const servingOptimization = (() => {
  const valid = v => typeof v === "number" && Number.isFinite(v) && v >= 0;
  const pct = v => valid(v) ? v.toFixed(1) + "%" : "Not collected";
  const count = v => valid(v) ? String(v) : "Not collected";
  const scenarios = {
    replicas: {title:"Horizontal Scaling", axis:"Replica count", before:"Current replica count (verify)", after:"Current + 1 replica", metrics:"P95 E2E · Queue Time · SLO goodput · GPU-hours", trade:"추가 GPU 비용, Load Balancing 및 동일 Replica 구성 필요", setup:"동일 모델 revision·정밀도·GPU SKU·Replica별 TP 설정 유지. 1→2 Replica 비교는 현재 Replica 수가 1일 때만 사용."},
    weight: {title:"Weight Quantization", axis:"Weight precision", before:"Current precision (verify)", after:"Same-model lower precision (e.g. AWQ INT4)", metrics:"VRAM · TPOT · Throughput · Quality", trade:"정답·출처 회귀 및 커널 호환성 검증 필요", setup:"원본 모델 revision과 tokenizer 동일. 현재 정밀도 확인 후 양자화 후보 선택. 기준값에는 현재 배포의 정밀도를 기록합니다."},
    kv: {title:"KV Cache Optimization", axis:"KV cache dtype", before:"Current KV dtype (verify)", after:"Lower KV precision, if supported", metrics:"KV occupancy · Preemptions · P95 E2E · Quality", trade:"정밀도 변경의 품질·GPU 커널 호환성", setup:"동일 모델·가중치 정밀도·요청 길이·동시성 고정. KV dtype만 변경."},
    batch: {title:"Scheduler & Batching", axis:"Batch token budget", before:"Current batch token budget (verify)", after:"One alternative token budget", metrics:"SLO goodput · P95 TTFT · TPOT", trade:"처리량과 Tail Latency 간 Trade-off", setup:"동일 모델·Replica·GPU·트래픽 고정. max_num_batched_tokens 한 항목만 조정."},
    prefix: {title:"Prefix Caching", axis:"Prefix caching", before:"Current cache configuration (verify)", after:"Alternative cache configuration", metrics:"Cache hit rate · Prefill · TTFT", trade:"반복 Prefix가 부족하면 실익 제한", setup:"동일 prompt stream 사용. 반복 Prefix와 비반복 대조군 구분. Cold/Warm 결과 별도 기록."},
    decode: {title:"Decode Optimization", axis:"Decode strategy", before:"Current decode strategy", after:"Compatible speculative decoding", metrics:"TPOT · Acceptance rate · Goodput · Quality", trade:"지원 모델 및 엔진 조건, 추가 연산 비용", setup:"대상 모델 유지. 지원되는 decoding 방식만 선택하고 output length 분포 고정."}
  };
  function analyze(d) {
    const s = d?.latest || {}, t = d?.target || {};
    const out = [], missing = [];
    const add = (id, title, evidence, checks, ids) => out.push({id,title,evidence,checks,ids});
    const origin = t.demo ? "Synthetic demo telemetry" : "Collected telemetry";
    const online = s.status === "online", apiOnly = t.kind === "api";
    if (!online) add("connection","Endpoint unavailable",["Model list unavailable"],"API 연결 및 수집 상태 확인",[]);
    else if (apiOnly) add("visibility","Provider-side visibility limited",["External API · Internal GPU metrics unavailable"],"Gateway 요청의 TTFT·TPOT·오류율 수집. 공급자 내부의 Replica 수와 정밀도는 조회할 수 없습니다.",[]);
    else {
      if (valid(s.waiting) && s.waiting > 0) {
        const busy = valid(s.gpu_util) && s.gpu_util >= 80;
        add("queue",busy?"Serving capacity pressure":"Queue / scheduling pressure",["Waiting requests: "+count(s.waiting),"GPU utilization: "+pct(s.gpu_util)],"대기 요청이 발생한 시간대의 유입률과 SLO goodput을 비교하세요. Replica 수와 대기 시간도 같은 구간에서 확인하세요.",busy?["replicas","batch"]:["batch","replicas"]);
      }
      if (valid(s.kv) && s.kv >= 80) add("kv","KV cache pressure",["KV cache occupancy: "+pct(s.kv)],"점유율이 높았던 구간의 preemption 횟수를 확인하세요. 요청 길이, 동시 요청 수, KV cache dtype이 해석 기준입니다.",["kv","batch"]);
      const g=(s.gpus||[]).filter(x=>valid(x.used_mib)&&valid(x.free_mib)&&x.used_mib+x.free_mib>0);
      if (g.length) {
        const max=Math.max(...g.map(x=>100*x.used_mib/(x.used_mib+x.free_mib)));
        if(max>=85) add("memory","GPU memory pressure",["Max device VRAM utilization: "+pct(max)],"Weights와 KV Cache 분리 계측 및 현재 Weight precision·양자화 kernel 확인.",["weight","kv"]);
      } else missing.push("Per-device VRAM");
      if (!valid(s.waiting)) missing.push("Waiting requests");
      if (!valid(s.gpu_util)) missing.push("GPU utilization");
      if (!valid(s.kv)) missing.push("KV cache occupancy");
      missing.push("TTFT / TPOT / Queue Time histograms","Replica topology / weight & KV precision","Prefix hit rate / input & output length","SLO goodput / GPU cost");
      if (!out.length) add("insufficient","No supported bottleneck hypothesis",["Available snapshot does not establish pressure"],"병목을 식별하기에는 표본이 부족합니다. 평상시 트래픽의 요청 지연을 수집하세요.",[]);
    }
    return {origin,findings:out,missing,canPlan:online&&!apiOnly,ids:[...new Set(out.flatMap(x=>x.ids))]};
  }
  const key=(d,m)=>"io.optimization.v1:"+d.target.id+":"+m;
  const chosen=d=>state.model||d.latest.models?.[0]||"";
  const read=(d,m)=>{try{return JSON.parse(localStorage.getItem(key(d,m))||"[]")}catch{return []}};
  const heading=(title,sub)=>'<div class="so-heading"><h2>'+title+'</h2><small>'+sub+'</small></div>';
  const tag=(text)=>'<span class="so-tag">'+esc(text)+'</span>';
  function overview(d) {
    const a=analyze(d);
    return '<section class="panel so-panel">'+heading("서빙 설정 비교",esc(a.origin))+
      '<div class="so-summary"><div><small>병목 징후</small><strong>'+a.findings.filter(x=>x.ids.length).length+'</strong></div><div><small>비교할 설정</small><strong>'+a.ids.length+'</strong></div></div>'+
      '<div class="so-actions"><a href="#diagnostics">진단 보기 →</a><a href="#optimization">서빙 설정 보기 →</a></div></section>';
  }
  function diagnostics(d) {
    const a=analyze(d);
    return '<section class="panel so-panel">'+heading("Bottleneck hypotheses",esc(a.origin))+
      '<p class="sub">최근 수집 · '+esc(d.target.name)+' · 엔드포인트 단위</p>'+
      a.findings.map(f=>'<article class="so-finding"><div class="so-line"><h3>'+esc(f.title)+'</h3>'+tag(f.ids.length?"Hypothesis":"Needs evidence")+'</div><div class="so-evidence">'+f.evidence.map(e=>'<span>'+esc(e)+'</span>').join("")+'</div><p>'+esc(f.checks)+'</p>'+(f.ids.length?'<a href="#optimization">비교 설정 '+f.ids.length+'개 보기 →</a>':'')+'</article>').join("")+
      '<details><summary>추가로 필요한 지표 ('+a.missing.length+')</summary><p>'+a.missing.map(esc).join(" · ")+'</p></details></section>';
  }
  function recommendationCard(id, a, model) {
    const s=scenarios[id], supported=a.ids.includes(id);
    return '<article class="so-finding"><div class="so-line"><h3>'+esc(s.title)+'</h3>'+tag(supported?"병목 징후 감지":"관련 지표 미확인")+'</div><p class="sub">'+esc(s.axis)+'</p><div class="so-pair"><div><small>AS-IS</small><strong>'+esc(s.before)+'</strong></div><div><small>TO-BE</small><strong>'+esc(s.after)+'</strong></div></div><p><b>Measure</b> · '+esc(s.metrics)+'</p><p><b>Trade-off</b> · '+esc(s.trade)+'</p><p class="sub">개선 폭 미측정</p><button class="primary" data-so-plan="'+id+'" '+(!model?"disabled":"")+'>비교 계획 추가</button></article>';
  }
  function modelSelect(d) {
    return '<label class="target-picker">비교 모델<select id="soModel">'+(d.latest.models||[]).map(m=>'<option value="'+esc(m)+'" '+(m===chosen(d)?"selected":"")+'>'+esc(m)+'</option>').join("")+'</select></label>';
  }
  function recommendations(d) {
    const a=analyze(d), m=chosen(d);
    return '<section class="panel so-panel">'+heading("Serving configuration",esc(a.origin))+modelSelect(d)+
      (!a.canPlan?'<p class="so-notice">서빙 설정을 조회할 수 없습니다. <a href="#requests">요청 기록 보기</a></p>':
      '<div class="so-grid">'+a.ids.map(id=>recommendationCard(id,a,m)).join("")+'</div><details '+(!a.ids.length?"open":"")+'><summary>다른 설정</summary><div class="so-grid">'+Object.keys(scenarios).filter(id=>!a.ids.includes(id)).map(id=>recommendationCard(id,a,m)).join("")+'</div></details>')+'</section>';
  }
  const configKey=(d,m,id)=>key(d,m)+":"+id+":config";
  const config=(d,m,id)=>{try{return JSON.parse(localStorage.getItem(configKey(d,m,id))||"{}")}catch{return {}}};
  const field=(id,name,label,value,placeholder="",type="text")=>'<label>'+esc(label)+'<input type="'+type+'" data-so-field="'+esc(name)+'" data-so-id="'+esc(id)+'" value="'+esc(value??"")+'" placeholder="'+esc(placeholder)+'" '+(type==="number"?'min="0" step="any"':'maxlength="300"')+'></label>';
  function comparisonConfig(d,m,id,s) {
    const c=config(d,m,id);
    let estimate="";
    if(id==="replicas"){
      const n=Number(c.replicas), k=Number(c.candidateReplicas), rate=Number(c.goodput), cost=Number(c.replicaCost);
      const validPair=Number.isInteger(n)&&n>0&&Number.isInteger(k)&&k>n;
      estimate='<div class="so-inputs">'+field(id,"replicas","AS-IS replicas",c.replicas,"1","number")+field(id,"candidateReplicas","TO-BE replicas",c.candidateReplicas,"2","number")+field(id,"goodput","Measured AS-IS SLO goodput (req/s)",c.goodput,"Not measured","number")+field(id,"replicaCost","Cost per replica / hour (same currency)",c.replicaCost,"Optional","number")+'</div>';
      if(validPair){
        estimate+='<div class="so-estimate"><b>Planning estimate · not measured</b><p>Replica ratio: '+(k/n).toFixed(2)+'×'+(c.goodput!==undefined&&c.goodput!==""&&valid(rate)?' · Ideal linear capacity scenario: '+(rate*k/n).toFixed(2)+' req/s':'')+(c.replicaCost!==undefined&&c.replicaCost!==""&&valid(cost)?' · Hourly cost: '+(n*cost).toFixed(2)+' → '+(k*cost).toFixed(2):'')+'</p><small>독립 Replica의 선형 확장과 동일 단가를 가정한 산술 추정. 실제 지연·처리량·SLO 효과는 부하 검증 필요.</small></div>';
      }
    } else {
      estimate='<div class="so-inputs">'+field(id,"baseline","AS-IS configuration",c.baseline,s.before)+field(id,"candidate","TO-BE configuration",c.candidate,s.after)+'</div>';
    }
    return '<details class="so-config" open><summary>Configure comparison</summary>'+estimate+'<div class="so-inputs">'+field(id,"revision","Model revision / artifact",c.revision,"Pin model revision")+field(id,"workload","Workload / traffic profile",c.workload,"Same replay workload")+field(id,"slo","SLO / performance target",c.slo,"e.g. P95 E2E ≤ 3s")+field(id,"quality","Existing quality requirement",c.quality,"Existing service acceptance criteria")+'</div><button class="inline" data-so-recalculate>Update planning estimate</button><p class="sub">변경 사항은 비교 계획에만 저장됩니다.</p></details>';
  }
  function experiments(d) {
    const m=chosen(d), drafts=read(d,m), a=analyze(d);
    return '<section class="panel so-panel">'+heading("AS-IS / TO-BE comparisons",esc(a.origin))+modelSelect(d)+
      (!drafts.length?'<p class="so-notice">저장된 비교 계획이 없습니다.</p><a href="#optimization">서빙 설정 보기 →</a>':
      drafts.map(id=>{const s=scenarios[id];if(!s)return "";return '<article class="so-finding"><div class="so-line"><h3>'+esc(s.title)+'</h3>'+tag("Draft · not executed")+'</div><p class="sub">Fixed model: '+esc(m)+'</p><div class="so-pair"><div><small>AS-IS</small><strong>'+esc(s.before)+'</strong></div><div><small>TO-BE</small><strong>'+esc(s.after)+'</strong></div></div><p>'+esc(s.setup)+'</p>'+comparisonConfig(d,m,id,s)+'<div class="so-table"><table><thead><tr><th>Metric</th><th>AS-IS</th><th>TO-BE</th></tr></thead><tbody>'+s.metrics.split(" · ").map(x=>'<tr><th>'+esc(x)+'</th><td>Not measured</td><td>Not measured</td></tr>').join("")+'</tbody></table></div><p class="sub">Quality guardrail: 기존 서비스 품질 기준 및 동일 케이스 회귀 검사 · SLO 및 비용 목표 사전 확정</p><button class="inline" data-so-remove="'+esc(id)+'">Remove draft</button></article>'}).join(""))+
      '<p class="sub">계획은 이 브라우저에 저장됩니다. GPU 실행과 운영 설정 변경에는 승인이 필요합니다.</p><details><summary>Existing CPU rehearsal / technical profiles</summary><p>기존 내장 모델 전용 프로필이며 등록 모델에 자동 적용하지 않음.</p><a href="#legacy-lab">Open legacy comparison profiles →</a></details></section>';
  }
  if(typeof document!=="undefined"){
    document.addEventListener("change",e=>{
      if(e.target.id==="soModel"){state.model=e.target.value;render();return;}
      const f=e.target.dataset.soField,id=e.target.dataset.soId,d=state.detail;
      if(!f||!d||!Object.hasOwn(scenarios,id))return;
      try{const m=chosen(d),c=config(d,m,id);c[f]=e.target.value;localStorage.setItem(configKey(d,m,id),JSON.stringify(c));}catch(err){error(err)}
    });
    document.addEventListener("click",e=>{if(e.target.closest("[data-so-recalculate]"))render()});
    document.addEventListener("click",e=>{
      const b=e.target.closest("button[data-so-plan],button[data-so-remove]");if(!b||!state.detail)return;
      const d=state.detail,m=chosen(d),id=b.dataset.soPlan||b.dataset.soRemove;
      if(!m||!Object.hasOwn(scenarios,id))return;
      if(b.dataset.soPlan&&!analyze(d).canPlan)return;
      try{
        const old=read(d,m);
        const next=b.dataset.soPlan?[...new Set([...old,id])]:old.filter(x=>x!==id);
        localStorage.setItem(key(d,m),JSON.stringify(next));
        if(b.dataset.soRemove)localStorage.removeItem(configKey(d,m,id));
        if(b.dataset.soPlan)location.hash="opt";else render();
      }catch(e){error(e)}
    });
  }
  return {analyze,scenarios,overview,diagnostics,recommendations,experiments,read,config};
})();
if(typeof module!=="undefined")module.exports=servingOptimization;
