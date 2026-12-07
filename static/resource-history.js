"use strict";
const resourceHistory=(()=>{
  const finite=v=>typeof v==="number"&&Number.isFinite(v);
  const fmtN=(v,d=1)=>finite(v)?v.toLocaleString("en-US",{maximumFractionDigits:d}):"—";
  const cap=g=>finite(g?.used_mib)&&finite(g?.free_mib)?g.used_mib+g.free_mib:null;
  const sum=(xs,f)=>xs.reduce((s,x)=>s+f(x),0);
  const gpuKey=(g,i,all)=>g.id!=null?String(g.id):all.length===1?"single-gpu":null;
  const devices=s=>(Array.isArray(s?.gpus)?s.gpus:[]);
  function gpuValue(s,key,metric){
    const gs=devices(s), valid=gs.filter((g,i)=>key==="all"||gpuKey(g,i,gs)===key);
    if(!valid.length)return null;
    if(metric==="util")return valid.every(g=>finite(g.util))?sum(valid,g=>g.util)/valid.length:null;
    if(metric==="mem")return valid.every(g=>finite(g.used_mib))?sum(valid,g=>g.used_mib)/1024:null;
    if(metric==="mem_pct")return valid.every(g=>finite(cap(g))&&cap(g)>0)?100*sum(valid,g=>g.used_mib)/sum(valid,cap):null;
    return null;
  }
  function normalize(d){const map=new Map();for(const s of [...(d.history||[]),d.latest])if(finite(s?.at))map.set(s.at,s);return [...map.values()].sort((a,b)=>a.at-b.at)}
  const windows=[["15m",900],["1h",3600],["6h",21600],["24h",86400],["All",Infinity]];
  const selections=new Map();
  const settings=d=>{if(!selections.has(d.target.id))selections.set(d.target.id,{range:"1h",gpu:"all",cursor:null});return selections.get(d.target.id)};
  const time=(t,day=false)=>finite(t)?new Intl.DateTimeFormat("ko-KR",{timeZone:"Asia/Seoul",...(day?{month:"numeric",day:"numeric"}:{}),hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).format(new Date(t*1000)):"—";
  const metrics=[
    {id:"gpu",title:"GPU utilization",unit:"%",max:100,get:(s,g)=>g==="all"&&finite(s.gpu_util)?s.gpu_util:gpuValue(s,g,"util")},
    {id:"vram",title:"VRAM usage",unit:"GiB",get:(s,g)=>gpuValue(s,g,"mem")},
    {id:"vram_pct",title:"VRAM occupancy",unit:"%",max:100,get:(s,g)=>gpuValue(s,g,"mem_pct")},
    {id:"kv",title:"KV cache occupancy",unit:"%",max:100,get:s=>s.kv},
    {id:"queue",title:"Waiting requests",unit:"req",get:s=>s.waiting},
    {id:"running",title:"Running requests",unit:"req",get:s=>s.running},
    {id:"cpu",title:"CPU utilization",unit:"%",max:100,get:s=>s.cpu_pct},
    {id:"ram",title:"Host RAM usage",unit:"GiB",get:s=>finite(s.ram_gib)&&finite(s.ram_available_gib)?Math.max(0,s.ram_gib-s.ram_available_gib):null},
    {id:"latency",title:"Model-list API latency",unit:"ms",get:s=>s.latency}
  ];
  function plot(m, samples, selected, gpu, start, end){
    const vals=samples.map(s=>({at:s.at,v:m.get(s,gpu)})), known=vals.filter(p=>finite(p.v)&&p.v>=0);
    const cur=m.get(selected||{},gpu), avg=known.length?sum(known,p=>p.v)/known.length:null, peak=known.length?Math.max(...known.map(p=>p.v)):null;
    const W=340,H=142,L=42,R=11,T=9,B=24,PW=W-L-R,PH=H-T-B;
    const ceiling=m.max||Math.max(1,Math.ceil((peak||0)*1.12));
    const x=t=>L+(t-start)/Math.max(1,end-start)*PW,y=v=>T+PH*(1-v/ceiling);
    const axis=[0,.5,1].map(p=>'<line x1="'+L+'" x2="'+(W-R)+'" y1="'+y(p*ceiling)+'" y2="'+y(p*ceiling)+'" stroke="currentColor" opacity=".11"/><text x="'+(L-5)+'" y="'+(y(p*ceiling)+3)+'" text-anchor="end">'+fmtN(p*ceiling,1)+'</text>').join("");
    const steps=samples.slice(1).map((s,i)=>s.at-samples[i].at).filter(t=>t>0).sort((a,b)=>a-b);
    const gap=Math.max(120,(steps[Math.floor(steps.length/2)]||60)*3);
    let path="",last=null;
    for(const p of vals){if(!finite(p.v)||p.v<0){last=null;continue}path+=(last&&p.at-last.at<=gap?" L":" M")+x(p.at).toFixed(1)+","+y(p.v).toFixed(1);last=p;}
    const point=finite(cur)&&cur>=0&&selected?'<line x1="'+x(selected.at)+'" x2="'+x(selected.at)+'" y1="'+T+'" y2="'+(T+PH)+'" stroke="#64748b" stroke-dasharray="3 3"/><circle cx="'+x(selected.at)+'" cy="'+y(cur)+'" r="3.5" fill="#16877a" stroke="white" stroke-width="1"/>':"";
    return '<article class="rh-chart"><header><div><h3>'+m.title+'</h3><small>'+((m.id==="gpu"||m.id.startsWith("vram"))?(gpu==="all"?(m.id==="gpu"?"GPU mean":m.id==="vram"?"Total GPU memory":"Capacity-weighted"):"Selected GPU"):"Endpoint / Host")+'</small></div><div class="rh-reading">'+fmtN(cur)+' <small>'+m.unit+'</small></div></header>'+
      (known.length?'<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="'+m.title+' time series, '+known.length+' samples" class="rh-plot">'+axis+'<path d="'+path+'" fill="none" stroke="#16877a" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'+point+'<text x="'+L+'" y="'+(H-4)+'">'+time(start,end-start>86400)+'</text><text x="'+(L+PW/2)+'" y="'+(H-4)+'" text-anchor="middle">'+time((start+end)/2,end-start>86400)+'</text><text x="'+(W-R)+'" y="'+(H-4)+'" text-anchor="end">'+time(end,end-start>86400)+'</text></svg>':'<div class="rh-empty">수집 이력 없음</div>')+
      '<footer><span>Avg <b>'+fmtN(avg)+'</b></span><span>Peak <b>'+fmtN(peak)+'</b></span><span>'+known.length+' samples</span></footer></article>';
  }
  function view(d){
    if(!d)return "";const set=settings(d), all=normalize(d), end=all.at(-1)?.at;
    if(!finite(end))return '<section class="panel rh-panel"><h2>Resource history</h2><p class="sub">수집 이력이 없습니다.</p></section>';
    const duration=windows.find(x=>x[0]===set.range)?.[1]??3600;
    const start=duration===Infinity?all[0].at: end-duration;
    const samples=all.filter(s=>s.at>=start);
    const gs=devices(d.latest), opts=gs.map((g,i)=>({id:gpuKey(g,i,gs),label:"GPU "+i+" · "+g.name})).filter(x=>x.id!=null);
    if(!opts.some(x=>x.id===set.gpu))set.gpu="all";
    const chosen=set.cursor==null?samples.at(-1):samples.reduce((a,b)=>Math.abs(b.at-set.cursor)<Math.abs(a.at-set.cursor)?b:a,samples[0]);
    const index=samples.indexOf(chosen), available=d.target.kind==="api"?metrics.filter(m=>m.id==="latency"):metrics;
    const coverage=all[0].at>start+60&&duration!==Infinity;
    return '<section class="panel rh-panel" id="resourceHistory"><header class="rh-heading"><div><h2>Resource history</h2><p>'+esc(d.target.name)+' · '+(d.target.demo?"합성 운영 이력":"수집된 관측값")+' · KST</p></div><div class="rh-periods" aria-label="시간 범위">'+windows.map(([k])=>'<button data-rh-range="'+k+'" aria-pressed="'+(set.range===k)+'">'+k+'</button>').join("")+'</div></header>'+
      '<div class="rh-controls"><div><small>Period</small><b>'+time(start,true)+' – '+time(end,true)+'</b></div><div><small>Selected sample</small><b id="rhSelected">'+time(chosen.at,true)+'</b></div>'+(opts.length?'<label>Device<select id="rhGpu"><option value="all" '+(set.gpu==="all"?"selected":"")+'>All GPUs</option>'+opts.map(g=>'<option value="'+esc(g.id)+'" '+(g.id===set.gpu?"selected":"")+'>'+esc(g.label)+'</option>').join("")+'</select></label>':"")+'</div>'+
      '<div class="rh-scrub"><label for="rhCursor">시간대 선택</label><input id="rhCursor" type="range" min="0" max="'+Math.max(0,samples.length-1)+'" value="'+index+'" '+(samples.length<2?"disabled":"")+'><button class="quiet" data-rh-latest>Latest</button></div>'+
      (coverage?'<p class="rh-warning">선택한 기간 중 일부만 수집됨 · '+time(all[0].at,true)+'부터 관측 가능</p>':"")+
      '<div class="rh-grid">'+available.map(m=>plot(m,samples,chosen,set.gpu,start,end)).join("")+'</div>'+
      '<p class="rh-note">'+(d.target.kind==="api"?"외부 API의 GPU/VRAM/호스트 지표는 제공되지 않습니다. 모델 목록 API 왕복 시간은 추론 E2E와 다릅니다.":"GPU 선택은 GPU/VRAM 차트에만 적용됩니다. Queue·KV·CPU·RAM은 Endpoint/Host 단위입니다. 수집 누락 구간은 연결하지 않습니다.")+'</p></section>';
  }
  function redraw(){const el=document.querySelector("#resourceHistory");if(!el||!state.detail)return;const focus=document.activeElement?.id;el.outerHTML=view(state.detail);if(focus)document.getElementById(focus)?.focus({preventScroll:true});}
  document.addEventListener("click",e=>{const b=e.target.closest("[data-rh-range],[data-rh-latest]");if(!b||!state.detail)return;const s=settings(state.detail);if(b.dataset.rhRange)s.range=b.dataset.rhRange;s.cursor=null;redraw();});
  document.addEventListener("change",e=>{if(e.target.id==="rhGpu"&&state.detail){settings(state.detail).gpu=e.target.value;redraw();}});
  document.addEventListener("input",e=>{if(e.target.id!=="rhCursor"||!state.detail)return;const s=settings(state.detail),all=normalize(state.detail),end=all.at(-1).at,duration=windows.find(x=>x[0]===s.range)?.[1]??3600;const samples=all.filter(x=>x.at>=end-duration);s.cursor=samples[Number(e.target.value)]?.at??null;const temp=document.createElement("div");temp.innerHTML=view(state.detail);const next=temp.firstElementChild;document.querySelector(".rh-grid").replaceWith(next.querySelector(".rh-grid"));document.querySelector("#rhSelected").textContent=next.querySelector("#rhSelected").textContent;});
  return {view,normalize,gpuValue};
})();
