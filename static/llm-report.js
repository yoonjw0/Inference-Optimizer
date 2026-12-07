"use strict";
const llmReport=(()=>{
  const num=(x,d=2)=>typeof x==="number"&&Number.isFinite(x)?x.toLocaleString("ko-KR",{maximumFractionDigits:d}):"—";
  let evidence, batchEvidence;
  function view(){return '<section class="panel or-report"><header class="or-header"><div><small>LLM OPTIMIZATION</small><h2>Prefix KV reuse</h2><p>동일 모델 · 동일 GPU · 공유 Context</p></div></header><div id="llmEvidence">'+(evidence?paint(evidence):'<p>실측 증거 조회 중…</p>')+'</div></section><section class="panel or-report"><header class="or-header"><div><small>LLM OPTIMIZATION</small><h2>Static Batching</h2><p>동일 모델 · Batch 1 / Batch 4</p></div></header><div id="llmBatchEvidence">'+(batchEvidence?paintBatch(batchEvidence):'<p>실측 증거 조회 중…</p>')+'</div></section>';}
  function paint(d){
    if(d.backend!=="live"||!d.n||!d.baseline||!d.candidate)return '<p>검증 가능한 GPU 실측 결과가 없습니다.</p>';
    const a=d.baseline,b=d.candidate;
    const improvement=(key)=>a[key]>0&&typeof b[key]==="number"?(1-b[key]/a[key])*100:null;
    const gate=d.quality_gate===true;
    const positive=a.p95_ttft_ms>b.p95_ttft_ms;
    const decision=!gate?"품질 기준 미달 · 적용 보류":positive?"추가 Serving 검증 필요":"개선 효과 미확인";
    const measures=[["P50 TTFT","p50_ttft_ms","ms"],["P95 TTFT","p95_ttft_ms","ms"],["P50 E2E","p50_e2e_ms","ms"],["P95 E2E","p95_e2e_ms","ms"],["P50 TPOT","p50_tpot_ms","ms"],["Output throughput (all requests)","output_tokens_per_s","tok/s"],["Peak allocated (shared prefix resident)","peak_allocated_mib","MiB"]];
    const rows=measures.map(([label,k,u])=>'<tr><th>'+esc(label)+'</th><td>'+num(a[k])+' '+u+'</td><td>'+num(b[k])+' '+u+'</td><td>'+num(k==="output_tokens_per_s"?(b[k]/a[k]-1)*100:improvement(k))+'%</td></tr>').join("");
    return '<div class="or-verdict"><strong>'+esc(decision)+'</strong><p>'+esc(d.model)+' · '+esc(d.gpu)+' · '+esc(d.precision)+'</p><small>GPU engine-level 실측 · 실제 HTTP/vLLM 지표 아님</small></div>'+
    '<h2 class="or-section">01 · Bottleneck analysis</h2><p>공유 규정 Context를 반복 처리하는 Prefill 비용을 가설로 설정했습니다. 두 구성 모두 Decode KV Cache를 사용하며, 요청 간 공유 Prefix 재사용만 다릅니다.</p>'+
    '<div class="or-kpis"><div><small>Shared prefix</small><strong>'+num(d.shared_prefix_tokens)+' tokens</strong></div><div><small>P95 TTFT reduction</small><strong>'+num(improvement("p95_ttft_ms"))+'%</strong></div><div><small>Exact token matches</small><strong>'+num(d.exact_token_matches)+' / '+d.n+'</strong></div><div><small>Cold prefix build</small><strong>'+num(d.prefix_build_ms)+' ms</strong></div></div>'+
    '<h2 class="or-section">02 · Optimization recommendation</h2><p>반복 Context 비율이 높은 RAG 요청에서 공유 Prefix KV reuse를 검토합니다. Cache 생성 비용·메모리·유입량·보안 격리 및 Eviction을 별도 확인해야 합니다.</p>'+
    '<h2 class="or-section">03 · AS-IS / TO-BE</h2><div class="or-scroll"><table><thead><tr><th>Metric</th><th>Full prefill</th><th>Prefix reuse</th><th>개선율</th></tr></thead><tbody>'+rows+'</tbody></table></div>'+
    '<h2 class="or-section">04 · Quality & cost</h2><p>엄격한 JSON 판정·출처 일치: '+a.quality_pass+'/'+d.n+' → '+b.quality_pass+'/'+d.n+' · 기존 정답 회귀 '+d.quality_regressions+'건. 독립 합성 정책 문항이며 office-v3 공식 평가와 동일하지 않습니다.</p><p>실제 총 CU는 별도 할당 기록 확인. 요청 단위 비용과 SLO goodput은 미측정.</p>'+
    '<h2 class="or-section">05 · Deployment decision</h2><p>'+esc(decision)+'. 단일 GPU 순차 실행 및 warm cache 조건에서 측정했으며 실제 Serving 스케줄러, 네트워크, 부하 및 Cache hit rate는 미검증.</p>'+
    '<details><summary>요청별 실측 및 판정</summary><div class="or-scroll"><table><thead><tr><th>Case</th><th>Baseline TTFT</th><th>Candidate TTFT</th><th>Quality</th><th>Output</th></tr></thead><tbody>'+((d.rows||[]).map(r=>'<tr><th>'+esc(r.id)+'</th><td>'+num(r.baseline.ttft_ms)+'</td><td>'+num(r.candidate.ttft_ms)+'</td><td>'+(r.baseline.quality?'Pass':'Fail')+' → '+(r.candidate.quality?'Pass':'Fail')+'</td><td>'+esc(r.candidate.raw)+'</td></tr>').join(""))+'</tbody></table></div></details>'+
    '<details><summary>Evidence metadata</summary><p>Revision: '+esc(d.revision)+'</p><p>Workload SHA-256: '+esc(d.workload_sha256)+'</p><p>'+esc(d.measurement)+'</p></details><a href="./static/llm-prefix-result.json" download>측정 JSON 다운로드</a>';
  }
  function paintBatch(d){
    if(d.backend!=="live"||!Array.isArray(d.repetitions)||d.repetitions.length!==4)return '<p>검증 가능한 GPU 실측 결과가 없습니다.</p>';
    const vals=(batch,key)=>d.repetitions.filter(r=>r.batch_size===batch).map(r=>r[key]);
    const median=(a)=>{const v=[...a].sort((x,y)=>x-y),i=Math.floor(v.length/2);return v.length%2?v[i]:(v[i-1]+v[i])/2};
    const metrics=[["Request throughput","requests_per_s","req/s"],["Output throughput","output_tokens_per_s","tok/s"],["Workload completion","seconds","s"],["P95 batch completion","p95_batch_latency_ms","ms"],["P95 backlog completion","p95_backlog_completion_ms","ms"],["Peak allocated","peak_allocated_mib","MiB"]];
    const rows=metrics.map(([label,k,u])=>{const a=median(vals(1,k)),b=median(vals(4,k));return '<tr><th>'+esc(label)+'</th><td>'+num(a)+' '+u+'</td><td>'+num(b)+' '+u+'</td><td>'+num((b/a-1)*100)+'%</td></tr>'}).join("");
    const gate=d.repetitions.every(r=>r.quality_pass===d.n)&&d.paired.every(r=>r.quality_regressions===0);
    return '<div class="or-verdict"><strong>'+(gate?'추가 Serving 검증 필요':'품질 기준 미달 · 적용 보류')+'</strong><p>'+esc(d.model)+' · '+esc(d.gpu)+'</p><small>실제 GPU · 정적 배치 · 2회 교차 실행</small></div>'+
      '<h2 class="or-section">01 · Bottleneck & recommendation</h2><p>동시 처리 가능한 일괄 요청의 GPU 처리량 확대. 전체 요청이 처음부터 대기하는 고정 workload에서 Batch 1과 4를 비교했습니다. 배치 완료 지연 증가와 처리량 개선을 함께 고려해야 합니다.</p>'+
      '<h2 class="or-section">02 · AS-IS / TO-BE</h2><div class="or-scroll"><table><thead><tr><th>Metric</th><th>Batch 1</th><th>Batch 4</th><th>변화율</th></tr></thead><tbody>'+rows+'</tbody></table></div>'+
      '<h2 class="or-section">03 · Quality & deployment</h2><p>각 회차 '+d.n+'개 문항 · '+d.repetitions.map(r=>('R'+r.repeat+' B'+r.batch_size+': '+r.quality_pass+'/'+d.n)).join(' · ')+' · 정답 회귀 '+d.paired.reduce((a,r)=>a+r.quality_regressions,0)+'건 · 출력 토큰 일치 '+d.paired.reduce((a,r)=>a+r.exact_token_matches,0)+'/'+(d.n*2)+'</p><p>HTTP, 동적 스케줄링, 실시간 유입 트래픽은 미측정. 운영 적용은 절대 품질 및 SLA 검증 이후 판단.</p><details><summary>Evidence</summary><p>Revision: '+esc(d.revision)+'</p><p>Workload SHA-256: '+esc(d.workload_sha256)+'</p><p>'+esc(d.measurement)+'</p></details><a href="./static/llm-batch-result.json" download>측정 JSON 다운로드</a>';
  }
  async function hydrate(){
    for(const [id,url,render] of [["llmEvidence","./static/llm-prefix-result.json",paint],["llmBatchEvidence","./static/llm-batch-result.json",paintBatch]]){
      const el=document.getElementById(id);if(!el)continue;
      try{const r=await fetch(url,{cache:"no-store"});if(!r.ok)throw Error("GPU 결과 미회수");const d=await r.json();if(d.backend!=="live")throw Error("GPU 실측 증거 없음");if(id==="llmEvidence")evidence=d;else batchEvidence=d;if(el.isConnected)el.innerHTML=render(d)}catch(e){if(el.isConnected)el.textContent=e.message}
    }
  }
  return {view,hydrate};
})();
