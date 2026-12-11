"use strict";
const fleetDashboard=(()=>{
 let filter='all', selected='';
 const categories={all:'All endpoints',server:'On-Prem GPU',api:'External API'};
 const sum=(a,f)=>a.reduce((n,x)=>n+f(x),0);
 const meta=id=>SNAPSHOT['/demo/topology'][id]||{};
 const meter=(v)=>v==null?'—':'<div class="fd-meter"><i style="width:'+Math.min(100,v)+'%;background:'+(v>=85?'#c48436':'#208a81')+'"></i></div><span>'+Math.round(v)+'%</span>';
 const tag=(x)=>'<span class="fd-tag">'+esc(x)+'</span>';
 const kpi=(label,value,sub)=>'<div class="fd-kpi"><small>'+label+'</small><strong>'+value+'</strong><span>'+sub+'</span></div>';
 const short=m=>m.split('/').at(-1);
 const peers=(id,model)=>state.services.filter(s=>s.bindings.some(b=>b.target===id&&(!model||b.model===model)));
 const rows=()=>state.rows.filter(r=>filter==='all'||r.target.kind===filter);
 function view(){
  const all=state.rows, apps=state.services||[], gpu=all.flatMap(r=>r.latest.gpus||[]), endpoints=rows();
  const modelcount=sum(all,r=>r.latest.models?.length||0), cap=sum(gpu,g=>(g.free_mib+g.used_mib)/1024), used=sum(gpu,g=>g.used_mib/1024);
  const waiting=sum(all,r=>r.latest.waiting||0), linked=sum(apps,a=>a.bindings.length);
  const q=all.find(r=>r.target.id==='demo-embed');
  const h='<header class="fd-head"><div><small>FLEET OVERVIEW</small><h2>Applications · Models · Infrastructure</h2><p>합성 운영 스냅샷 · 실제 GPU 실측은 Reports에서 확인</p></div><a href="#reports">실측 리포트 →</a></header>';
  return '<section class="panel fd-panel">'+h+'<div class="fd-kpis">'+kpi('Applications',apps.length,'등록된 서비스')+kpi('Model deployments',modelcount,all.length+' endpoints')+kpi('GPU devices',gpu.length,cap+' GiB total')+kpi('GPU memory',Math.round(used/cap*100)+'%',Math.round(used)+' / '+cap+' GiB')+kpi('Queued requests',waiting,'On-Prem 합계')+kpi('API traffic',sum(all.filter(r=>r.target.kind==='api'),r=>meta(r.target.id).requests_per_min||0),'req/min · 외부 API')+'</div>'+
  '<div class="fd-head fd-sub"><div><h3>Serving topology</h3><p>GPU · 모델 · 호출 서비스 연결 관계</p></div><div class="fd-filters">'+Object.entries(categories).map(([k,v])=>'<button data-fd-filter="'+k+'" aria-pressed="'+(k===filter)+'">'+v+'</button>').join('')+'</div></div>'+
  '<div class="fd-topology"><div class="fd-colhead"><span>Infrastructure / Endpoint</span><span>Model deployments</span><span>Connected applications</span></div>'+endpoints.map(r=>{const t=r.target,l=r.latest,g=l.gpus||[],m=meta(t.id),a=peers(t.id);return '<div class="fd-lane"><button class="fd-node fd-host" data-inspect="'+esc(t.id)+'"><span class="fd-online">● Online</span><b>'+esc(t.name)+'</b><small>'+esc(g.length?g.length+' × '+g[0].name:l.framework)+'</small>'+ (g.length?'<div class="fd-mini"><span>GPU</span>'+meter(l.gpu_util)+'</div>':'<small>Provider GPU metrics unavailable</small>')+'</button><div class="fd-models">'+l.models.map(x=>'<div class="fd-node fd-model"><div class="brand-model-row">'+modelBoard.logo(x)+'<div><b>'+esc(short(x))+'</b><small>'+esc(l.framework)+' · '+esc(m.role)+'</small></div></div></div>').join('')+'</div><div class="fd-apps">'+l.models.map(model=>'<div class="fd-model-apps">'+(l.models.length>1?'<small>'+esc(short(model))+'</small>':'')+peers(t.id,model).map(x=>'<button class="fd-app" data-fd-app="'+esc(x.id)+'">'+esc(x.name)+'</button>').join('')+'</div>').join('')+'</div></div>'}).join('')+'</div>'+
  '<div class="fd-foot">'+linked+' model bindings · '+apps.length+' applications · '+modelcount+' model deployments <a href="#services">Applications →</a></div></section>'+
  '<section class="panel fd-panel"><div class="fd-head"><div><h2>Serving performance</h2><p>Endpoint별 합성 지표 · 외부 API GPU 지표 미제공</p></div><a href="#health">Serving Health →</a></div><div class="fd-scroll"><table><thead><tr><th>Endpoint</th><th>GPU util.</th><th>VRAM</th><th>Queue</th><th>Traffic / min</th><th>P95 E2E</th><th>Error rate</th></tr></thead><tbody>'+endpoints.map(r=>{const t=r.target,l=r.latest,m=meta(t.id),g=l.gpus||[],cap=sum(g,x=>(x.used_mib+x.free_mib)/1024),used=sum(g,x=>x.used_mib/1024);return '<tr><td><button class="inline" data-inspect="'+esc(t.id)+'">'+esc(t.name)+'</button><small>'+esc(l.framework)+'</small></td><td><div class="fd-mini">'+meter(l.gpu_util)+'</div></td><td>'+(cap?used+' / '+cap+' GiB':'—')+'</td><td>'+(l.waiting??'—')+'</td><td>'+m.requests_per_min+'</td><td>'+m.p95_ms.toLocaleString()+' ms</td><td>'+m.error_pct+'%</td></tr>'}).join('')+'</tbody></table></div>'+
  '<div class="fd-insight"><b>Embedding capacity pressure</b><span>문서 인덱싱과 실시간 검색이 BGE-M3를 공유 · GPU '+Math.round(q.latest.gpu_util)+'% · 대기 '+q.latest.waiting+'건</span><button class="inline" data-inspect="demo-embed">Endpoint 상세 →</button><a href="#embedding-report">최적화 실측 →</a></div></section>';
 }
 document.addEventListener('click',e=>{const f=e.target.closest('[data-fd-filter]');if(f){filter=f.dataset.fdFilter;render();return}const b=e.target.closest('[data-fd-app]');if(b){sessionStorage.setItem('io.demo.app',b.dataset.fdApp);location.hash='services';}});
 return {view};
})();
