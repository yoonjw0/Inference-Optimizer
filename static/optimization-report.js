"use strict";
const optimizationReport=(()=>{
  const isNum=v=>typeof v==="number"&&Number.isFinite(v);
  const n=(v,unit="")=>isNum(v)?v.toLocaleString("ko-KR",{maximumFractionDigits:2})+unit:"미측정";
  const pill=t=>'<span class="or-tag">'+esc(t)+'</span>';
  const metrics=[
    ["qa_p95_e2e_ms","P95 E2E","ms","lower"],
    ["qa_p95_ttft_ms","P95 TTFT","ms","lower"],
    ["qa_p95_tpot_ms","P95 TPOT","ms/tok","lower"],
    ["completed_output_tokens_per_s","Output throughput","tok/s","higher"],
    ["qa_quality","Answer + source","%","quality"],
    ["errors","Request errors","건","lower"]
  ];
  function decision(run,data,pair){
    if(run.mode!=="live")return {title:"GPU 검증 필요",body:"CPU 리허설 결과입니다. 실제 GPU 성능 개선이나 운영 설정 적용의 근거로 사용할 수 없습니다."};
    const a=pair.baseline||{},b=pair.candidate||{};
    if(!isNum(data.min_quality)||!isNum(a.qa_quality)||!isNum(b.qa_quality)||!isNum(pair.regressions)||!isNum(pair.paired)||!isNum(a.errors)||!isNum(b.errors)||pair.paired<=0)return {title:"품질 증거 부족",body:"기존 품질 기준, 동일 요청의 회귀 및 오류 결과를 모두 확인하기 전에는 적용할 수 없습니다."};
    if(a.qa_quality<data.min_quality)return {title:"기준 품질 미달",body:"현재 서비스 기준 품질부터 확인해야 합니다."};
    if(b.qa_quality<data.min_quality||pair.regressions>0||a.errors>0||b.errors>0)return {title:"적용 보류",body:"품질 또는 요청 오류 기준 미충족."};
    if(data.verdict!=="consistent_improvement")return {title:"추가 검증 필요",body:"반복 실측에서 개선 효과를 확정하지 못했습니다."};
    return {title:"적용 검토",body:"기록된 품질·성능 기준을 충족한 반복 결과입니다. 비용, 운영 SLO, 변경 승인 및 Rollback 계획은 별도 확인이 필요합니다."};
  }
  function current(d){
    const a=servingOptimization.analyze(d),s=d.latest||{},m=state.model||s.models?.[0]||"",drafts=servingOptimization.read(d,m);
    const total=d.trials||[], live=total.filter(r=>r.mode==="live"&&r.status==="complete").length;
    const findings=a.findings.map(f=>'<article class="or-finding"><h3>'+esc(f.title)+'</h3><div class="so-evidence">'+f.evidence.map(e=>'<span>'+esc(e)+'</span>').join("")+'</div><p>'+esc(f.checks)+'</p></article>').join("");
    const options=a.ids.map(id=>{const x=servingOptimization.scenarios[id];return '<tr><th>'+esc(x.title)+'</th><td>'+esc(x.before)+'</td><td>'+esc(x.after)+'</td><td>'+esc(x.metrics)+'</td><td>'+esc(x.trade)+'</td></tr>'}).join("");
    return '<section class="panel or-report"><header class="or-header"><div><small>OPTIMIZATION REPORT</small><h2>'+esc(d.target.name)+'</h2><p>'+esc(s.framework||"Runtime 미확인")+' · '+esc((s.gpus||[]).map(g=>g.name).join(", ")||"GPU 정보 없음")+'</p></div>'+pill(a.origin)+'</header>'+
    '<div class="or-verdict"><strong>'+(!live?"GPU 실측 결과 없음":"GPU 비교 결과 "+live+"건")+'</strong><p>운영 모델을 유지한 상태에서 개선안을 비교합니다. 아래 진단은 최근 Endpoint 관측이며, 과거 비교 실행 당시의 측정값과 구분됩니다.</p><small>수집 시각: '+esc(s.at?new Date(s.at*1000).toLocaleString("ko-KR"):"미수집")+'</small></div>'+
    '<div class="or-kpis">'+[["GPU utilization",n(s.gpu_util,"%")],["KV cache",n(s.kv,"%")],["Waiting requests",n(s.waiting,"건")],["Running requests",n(s.running,"건")]].map(([k,v])=>'<div><small>'+k+'</small><strong>'+v+'</strong></div>').join("")+'</div>'+
    '<h2 class="or-section">01 · Bottleneck analysis</h2>'+findings+
    '<h2 class="or-section">02 · Optimization recommendations</h2>'+
    (options?'<div class="or-scroll"><table><thead><tr><th>Optimization</th><th>AS-IS</th><th>TO-BE</th><th>검증 지표</th><th>Trade-off</th></tr></thead><tbody>'+options+'</tbody></table></div>':'<p>현재 관측만으로 내부 Serving 변경을 권고할 수 없습니다.</p>')+
    '<details><summary>추가 수집 지표</summary><p>'+esc(a.missing.join(" · ")||"추가 엔진 지표 확인 필요")+'</p></details>'+
    (drafts.length?'<details><summary>브라우저에 저장된 비교 계획 ('+drafts.length+')</summary>'+drafts.map(id=>{const x=servingOptimization.scenarios[id];if(!x)return "";const c=servingOptimization.config(d,m,id);return '<article class="or-finding"><h3>'+esc(x.title)+'</h3><p>'+esc(m)+' · '+esc(c.revision||"Revision 미확정")+'</p><p>AS-IS: '+esc(c.replicas||c.baseline||x.before)+' → TO-BE: '+esc(c.candidateReplicas||c.candidate||x.after)+'</p><p>SLO: '+esc(c.slo||"미확정")+' · Quality: '+esc(c.quality||"미확정")+'</p></article>'}).join("")+'</details>':"")+
    '<p class="sub">실습 환경의 GPU 자원 및 런타임 제약으로 여러 모델의 동시 서빙 상황에서의 성능 간섭과 자원 경합은 검증하지 못했습니다.</p><div class="or-links"><a href="#optimization">비교 계획 작성 →</a><a href="#requests">요청 Trace →</a></div></section>';
  }
  function measured(run,data,pair,repeat){
    const a=pair.baseline||{},b=pair.candidate||{},v=decision(run,data,pair);
    const rows=metrics.map(([key,title,unit,dir])=>{
      const factor=dir==="quality"?100:1, x=isNum(a[key])?a[key]*factor:null,y=isNum(b[key])?b[key]*factor:null;
      const delta=isNum(x)&&isNum(y)?(dir==="quality"?n(y-x,"%p"):x!==0?n((y-x)/x*100,"%"):y===0?"0%":"—"):"—";
      const max=Math.max(x||0,y||0);
      const bars=max>0?'<div class="or-bars" aria-hidden="true"><i style="width:'+Math.max(0,x||0)/max*100+'%"></i><i style="width:'+Math.max(0,y||0)/max*100+'%"></i></div>':"";
      return '<tr><th>'+title+bars+'</th><td>'+n(x," "+unit)+'</td><td>'+n(y," "+unit)+'</td><td>'+delta+'</td></tr>';
    }).join("");
    return '<section class="panel or-report or-execution"><header class="or-header"><div><small>COMPARISON EVIDENCE · ROUND '+(repeat+1)+'</small><h2>03 · AS-IS / TO-BE</h2><p>'+esc(run.model)+' · '+esc(planTitle(run.recipe))+'</p></div>'+pill(run.mode==="live"?"GPU 실측":"CPU 리허설 / Fixture")+'</header>'+
    '<div class="or-verdict"><strong>'+esc(v.title)+'</strong><p>'+esc(v.body)+'</p></div>'+
    '<div class="or-scroll"><table><thead><tr><th>Metric</th><th>AS-IS</th><th>TO-BE</th><th>변화율</th></tr></thead><tbody>'+rows+'</tbody></table></div>'+
    '<h2 class="or-section">04 · Quality & cost</h2><dl class="or-facts"><div><dt>최소 통과율</dt><dd>'+n(isNum(data.min_quality)?data.min_quality*100:null,"%")+'</dd></div><div><dt>Paired requests / regressions</dt><dd>'+n(pair.paired)+' / '+n(pair.regressions)+'</dd></div><div><dt>GPU-hours / Colab CU</dt><dd>미수집</dd></div><div><dt>비용 절감률</dt><dd>미측정</dd></div></dl>'+
    '<p class="sub">실습 환경의 GPU 자원 및 런타임 제약으로 여러 모델의 동시 서빙 상황에서의 성능 간섭과 자원 경합은 검증하지 못했습니다.</p><h2 class="or-section">05 · Deployment decision</h2><p>'+esc(v.body)+'</p><p class="sub">비교 회차와 원본 요청·판정 근거는 아래에서 확인할 수 있습니다. 운영 반영은 별도 승인 사항입니다.</p></section>';
  }
  return {current,measured,decision};
})();
if(typeof module!=="undefined")module.exports=optimizationReport;
