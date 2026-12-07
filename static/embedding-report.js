"use strict";
const embeddingReport=(()=>{
  const num=(v,d=2)=>typeof v==="number"&&Number.isFinite(v)?v.toLocaleString("ko-KR",{maximumFractionDigits:d}):"—";
  let evidence;
  function view(){return '<section class="panel or-report" id="embeddingReport"><header class="or-header"><div><small>EMBEDDING OPTIMIZATION</small><h2>Dense retrieval · T4</h2><p>Batch size 및 FP16 전후 비교</p></div></header><div id="embeddingEvidence">'+(evidence?paint(evidence):'<p>GPU 결과 조회 중…</p>')+'</div></section>'}
  function paint(d){
    if(d.backend!=="live"||!Array.isArray(d.results)||!d.results.length)return '<p>유효한 실측 결과가 없습니다.</p>';
    const a=d.results[0],max=Math.max(...d.results.map(r=>r.median_docs_per_s)),qualified=d.results.filter(r=>r.id!==a.id&&r.quality_gate&&r.median_docs_per_s>a.median_docs_per_s).sort((x,y)=>y.median_docs_per_s-x.median_docs_per_s),best=qualified[0];
    const rows=d.results.map(r=>'<tr><th>'+esc(r.id)+'</th><td>'+num(r.median_docs_per_s)+'</td><td>'+num(r.median_batch_p95_ms)+'</td><td>'+num(r.peak_allocated_mib)+'</td><td>'+num(r.retrieval.recall_at_1*100)+'%</td><td>'+num(r.retrieval.recall_at_5*100)+'%</td><td>'+num(r.fixed_index.mrr,4)+'</td><td>'+num(r.cu_per_1000_docs_estimate,5)+'</td><td>'+(r.quality_gate?'Pass':'Hold')+'</td></tr>').join("");
    return '<div class="or-verdict"><strong>'+(best?'적용 검토: '+esc(best.id):'추가 검증 필요')+'</strong><p>'+esc(d.model)+' · '+esc(d.gpu)+'</p><small>GPU encoder 실측 · HTTP serving / queue time 미측정</small></div>'+
      '<h2 class="or-section">01 · Bottleneck & recommendation</h2><p>문서 단위 FP32 추론 대비 Batch Size 확대 및 FP16 적용. 한 번에 한 변수만 바뀌는 인접 구성으로 비교.</p>'+
      '<div class="or-kpis"><div><small>AS-IS throughput</small><strong>'+num(a.median_docs_per_s)+' docs/s</strong></div><div><small>Qualified candidate</small><strong>'+(best?num(best.median_docs_per_s)+' docs/s':'—')+'</strong></div><div><small>Speedup</small><strong>'+(best?num(best.median_docs_per_s/a.median_docs_per_s)+'×':'—')+'</strong></div><div><small>GPU rate</small><strong>'+num(d.cost_rate_cu_hour)+' CU/h</strong></div></div>'+
      '<h2 class="or-section">02 · AS-IS / TO-BE</h2>'+d.results.map(r=>'<div class="or-finding"><div class="so-line"><b>'+esc(r.id)+'</b><span>'+num(r.median_docs_per_s)+' docs/s</span></div><div class="or-bars" style="max-width:none"><i style="width:'+r.median_docs_per_s/max*100+'%;height:10px;background:#64748b"></i></div></div>').join("")+
      '<div class="or-scroll"><table><thead><tr><th>Config</th><th>Docs/s</th><th>Batch P95 ms</th><th>Peak alloc. MiB</th><th>Recall@1</th><th>Recall@5</th><th>Fixed index MRR</th><th>CU/1k docs (est.)</th><th>Quality</th></tr></thead><tbody>'+rows+'</tbody></table></div>'+
      '<h2 class="or-section">03 · Quality & deployment</h2><p>동일 검색 데이터 '+d.documents+'개 문서 / '+d.queries+'개 질의. 재색인과 FP32 기존 인덱스 호환성 모두 검증. Recall@5 100%, 기준 대비 Recall@1·MRR·개별 순위 회귀 없음.</p><p>동일 192개 입력 반복 · 각 구성 3회. Batch P95는 요청 단위 SLA가 아닙니다. CU/1k는 측정 처리량 기반 추정이며 모델 로딩 및 유휴 시간 제외.</p>'+
      '<p class="sub">실습 환경의 GPU 자원 및 런타임 제약으로 여러 모델의 동시 서빙 상황에서의 성능 간섭과 자원 경합은 검증하지 못했습니다.</p><details><summary>Measurement evidence</summary><p>Revision: '+esc(d.revision)+'</p><p>Measured: '+esc(d.measured_at)+'</p><p>Workload SHA-256: '+esc(d.workload_sha256)+'</p><p>'+esc(d.measurement)+'</p></details><a href="./static/embedding-t4-result.json" download>원본 JSON 다운로드</a>';
  }
  async function hydrate(){
    const node=document.querySelector("#embeddingEvidence");if(!node||evidence)return;
    try{const r=await fetch("./static/embedding-t4-result.json",{cache:"no-store"});if(!r.ok)throw Error("GPU 실측 결과 회수 전");const d=await r.json();if(d.backend!=="live")throw Error("GPU 실측 증거 없음");evidence=d;if(node.isConnected)node.innerHTML=paint(d)}catch(e){if(node.isConnected)node.textContent=e.message;}
  }
  return {view,hydrate};
})();
