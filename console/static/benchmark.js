"use strict";
const modelBoard = (() => {
  // DeepSeek-R1 model card, distilled model evaluation. Pass@1 percentages.
  const source = "https://huggingface.co/deepseek-ai/DeepSeek-R1#distilled-model-evaluation";
  const metrics = ["AIME 2024", "MATH-500", "GPQA Diamond", "LiveCodeBench"];
  const results = [
    ["DeepSeek-R1-Distill-Qwen-32B",72.6,94.3,62.1,57.2],
    ["DeepSeek-R1-Distill-Llama-70B",70.0,94.5,65.2,57.5],
    ["o1-mini",63.6,90.0,60.0,53.8],
    ["QwQ-32B-Preview",44.0,90.6,54.5,41.9],
    ["Claude-3.5-Sonnet-1022",16.0,78.3,65.0,38.9],
    ["GPT-4o-0513",9.3,74.6,49.9,32.9],
  ];
  const families = [
    [/deepseek/i,"DeepSeek","deepseek-color"], [/qwen|qwq/i,"Qwen","qwen-color"],
    [/claude|anthropic/i,"Claude","claude-color"], [/gemini/i,"Gemini","gemini"],
    [/gemma/i,"Gemma","gemma"], [/llama/i,"Llama","meta-color"],
    [/mistral|mixtral/i,"Mistral","mistral-color"], [/exaone/i,"EXAONE","lg-color"],
    [/grok/i,"Grok","grok"], [/gpt|(?:^|\/)o[1-9](?:-|$)/i,"OpenAI","openai"],
  ];
  let metric = 0, first = 0, second = 2, tab = "public";
  function logo(name) {
    const family = families.find(([pattern]) => pattern.test(name));
    if (!family) return `<span class="model-symbol generic" aria-hidden="true">${esc(name.split("/").at(-1).slice(0,2).toUpperCase())}</span>`;
    return `<span class="model-symbol"><img src="/static/assets/models/${family[2]}.svg" alt="${family[1]}" width="23" height="23"></span>`;
  }
  function selector(which, index) {
    return `<label>${which === "first" ? "기준 모델" : "비교 모델"}<select data-compare="${which}">${results.map(([name],i) =>
      `<option value="${i}" ${i === index ? "selected" : ""}>${esc(name)}</option>`).join("")}</select></label>`;
  }
  function publicBoard() {
    const sorted = [...results].sort((a,b) => b[metric+1] - a[metric+1]);
    const a = results[first], b = results[second];
    const difference = b[metric+1] - a[metric+1];
    return `<div class="bench-split"><section class="bench-chart">
      <div class="panelhead"><h2>평가별 모델 순위</h2><span class="unit">Pass@1 · %</span></div>
      <div class="bench-metrics" aria-label="순위 지표">${metrics.map((m,i) =>
        `<button data-bench-metric="${i}" aria-pressed="${i===metric}">${m}</button>`).join("")}</div>
      <ol class="rank-bars">${sorted.map(([name,...scores])=>
        `<li><span class="rank-name">${logo(name)}<span>${esc(name)}</span></span><span class="bar-track"><i style="width:${scores[metric]}%"></i></span><b>${scores[metric].toFixed(1)}</b></li>`).join("")}</ol>
      </section><section class="bench-pair"><h2>두 모델 비교</h2>
      ${selector("first",first)}${selector("second",second)}
      <div class="pair-score"><span>${metrics[metric]} 점수 차이</span><strong>${difference>0?"+":""}${difference.toFixed(1)} <small>%p</small></strong>
      <div class="score-scale" aria-hidden="true"><i class="score-segment" style="left:${Math.min(a[metric+1],b[metric+1])}%;width:${Math.abs(difference)}%"></i><i class="base-point" style="left:${a[metric+1]}%"></i><i class="compare-point" style="left:${b[metric+1]}%"></i></div>
      <p class="score-legend"><span>기준 <b>${a[metric+1].toFixed(1)}%</b></span><span>비교 <b>${b[metric+1].toFixed(1)}%</b></span></p></div></section></div>
      <section class="panel bench-matrix"><div class="panelhead"><h2>모델별 평가 결과</h2><a href="${source}" target="_blank" rel="noopener">원본 모델 카드 ↗</a></div>
      <div class="table-wrap"><table><thead><tr><th>모델</th>${metrics.map(m=>`<th>${m}</th>`).join("")}</tr></thead>
      <tbody>${sorted.map(([name,...scores])=>`<tr><th><span class="rank-name">${logo(name)}${esc(name)}</span></th>${scores.map((n,i)=>`<td class="${i===metric?"active-score":""}">${n.toFixed(1)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
      <p class="sub">DeepSeek-R1 출시 당시 모델 카드에 수록된 6개 모델의 평가값. 각 열은 해당 평가의 Pass@1(%)이에요. 내 서빙 환경의 지연·처리량과 품질은 <a href="#reports">성능 리포트 →</a></p></section>`;
  }
  function localBoard(context, gateway) {
    const detail = state.detail;
    const rows = detail?.latest.models || [];
    return context + `<section class="panel bench-matrix">${moduleHead("모델별 게이트웨이 관측", `<small>${esc(detail?.target.name || "연결 대기")}</small>`)}
      ${detail ? `<div class="table-wrap"><table><thead><tr><th>모델</th><th>누적 요청</th><th>오류</th><th>출력 토큰</th><th>최근 완료 시간</th><th>진단</th></tr></thead><tbody>
      ${rows.map(name=>{const m=detail.traffic.find(s=>s.model===name);return `<tr><th><span class="rank-name">${logo(name)}${esc(name)}</span></th>
        <td>${fmt(m?.requests)}</td><td>${fmt(m?.errors)}</td><td>${fmt(m?.tokens)}</td><td>${fmt(m?.last_ms," ms")}</td><td>
        <button class="quiet" data-model="${esc(name)}" data-owner="${esc(detail.target.id)}">진단</button></td></tr>`;}).join("")}</tbody></table></div>
        <p class="sub">— 수집 전 · 선택한 엔드포인트의 게이트웨이를 경유한 요청 기준</p>` : empty("엔드포인트를 등록하거나 데모를 연결하세요.")}
      </section>${gateway}`;
  }
  function view(context, gateway) {
    return `<div class="board-tabs" aria-label="모델 비교 자료"><button data-board="public" aria-pressed="${tab==="public"}">공개 벤치마크</button>
      <button data-board="local" aria-pressed="${tab==="local"}">내 서빙 모델</button></div>` + (tab==="public"?publicBoard():localBoard(context,gateway));
  }
  document.addEventListener("click", e => {
    const button=e.target.closest("[data-bench-metric],[data-board]");
    if(!button) return;
    if(button.dataset.board) tab=button.dataset.board;
    else metric=Number(button.dataset.benchMetric);
    const selector=button.dataset.board ? '[data-board="'+tab+'"]' : '[data-bench-metric="'+metric+'"]';
    render();document.querySelector(selector)?.focus();
  });
  document.addEventListener("change",e=>{
    const side=e.target.dataset.compare;
    if(!side) return;
    const next=Number(e.target.value);
    if(side==="first"){if(next===second)second=first;first=next;}
    else {if(next===first)first=second;second=next;}
    render();document.querySelector('[data-compare="'+side+'"]').focus();
  });
  return {view, logo, isPublic: () => tab === "public"};
})();
