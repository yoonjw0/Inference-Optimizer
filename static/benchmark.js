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
    [/grok/i,"Grok","grok"], [/gpt|text-embedding|(?:^|\/)o[1-9](?:-|$)/i,"OpenAI","openai"],
  ];
  let metric = 0, first = 0, second = 2, tab = "evidence", expanded = false;
  const descriptions = ["수학 경시 문제", "수학 문제 풀이", "대학원 수준 과학 문항", "코드 생성"];
  const shortName = name => name.replace("DeepSeek-R1-Distill-", "Distill-");
  function logo(name) {
    const family = families.find(([pattern]) => pattern.test(name));
    if (!family) return `<span class="model-symbol generic" aria-hidden="true">${esc(name.split("/").at(-1).slice(0,2).toUpperCase())}</span>`;
    return `<span class="model-symbol"><img src="./static/assets/models/${family[2]}.svg" alt="${family[1]}" width="23" height="23"></span>`;
  }
  function selector(which, index) {
    return `<label>${which === "first" ? "기준 모델" : "비교 모델"}<select data-compare="${which}">${results.map(([name],i) =>
      `<option value="${i}" ${i === index ? "selected" : ""}>${esc(name)}</option>`).join("")}</select></label>`;
  }
  function publicBoard() {
    const sorted = [...results].sort((a,b) => b[metric+1] - a[metric+1]);
    const a = results[first], b = results[second];
    const difference = b[metric+1] - a[metric+1];
    return `<div class="evidence-intro"><div><h2>공개 모델 평가</h2><p>DeepSeek-R1 모델 카드 · 출시 당시 ${results.length}개 모델 · 지표별 Pass@1</p></div></div><div class="bench-split"><section class="bench-chart">
      <div class="panelhead"><h2>평가별 모델 순위</h2><span class="unit">Pass@1 · %</span></div>
      <div class="bench-metrics" aria-label="순위 지표">${metrics.map((m,i) =>
        `<button data-bench-metric="${i}" aria-pressed="${i===metric}">${m}</button>`).join("")}</div>
      <ol class="rank-bars">${(expanded ? sorted : sorted.slice(0,4)).map(([name,...scores])=>
        `<li><button class="rank-name" data-profile="${results.findIndex(r=>r[0]===name)}" title="모델별 평가 보기">${logo(name)}<span>${esc(name)}</span></button><span class="bar-track"><i style="width:${scores[metric]}%"></i></span><b>${scores[metric].toFixed(1)}</b></li>`).join("")}</ol><button class="inline" data-expand-rank aria-expanded="${expanded}">${expanded?"상위 4개만 보기":"전체 "+results.length+"개 모델 보기"}</button>
      </section><section class="bench-pair"><h2>두 모델 비교</h2>
      ${selector("first",first)}${selector("second",second)}
      <div class="pair-score"><span>${metrics[metric]} 점수 차이</span><strong>${difference>0?"+":""}${difference.toFixed(1)} <small>%p</small></strong>
      <div class="score-scale" aria-hidden="true"><i class="score-segment" style="left:${Math.min(a[metric+1],b[metric+1])}%;width:${Math.abs(difference)}%"></i><i class="base-point" style="left:${a[metric+1]}%"></i><i class="compare-point" style="left:${b[metric+1]}%"></i></div>
      <p class="score-legend"><span>기준 <b>${a[metric+1].toFixed(1)}%</b></span><span>비교 <b>${b[metric+1].toFixed(1)}%</b></span></p></div></section></div>
      <section class="panel bench-matrix"><div class="panelhead"><h2>모델별 평가 결과</h2><a href="${source}" target="_blank" rel="noopener">원본 모델 카드 ↗</a></div>
      <div class="table-wrap"><table><thead><tr><th>모델</th>${metrics.map(m=>`<th scope="col"><button class="metric-tip" data-metric-info="${metrics.indexOf(m)}">${m} ⓘ</button></th>`).join("")}</tr></thead>
      <tbody>${sorted.map(([name,...scores])=>`<tr><th><span class="rank-name">${logo(name)}${esc(name)}</span></th>${scores.map((n,i)=>`<td class="${i===metric?"active-score":""}"><span class="score-dot" style="--fill:${n}%" aria-hidden="true"></span>${n.toFixed(1)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
      <p class="sub">DeepSeek-R1 모델 카드에 공개된 6개 모델의 Pass@1(%). <a href="#reports">성능 리포트 →</a></p></section>
      <section class="evidence-card"><h3>모델 조합별 비교</h3><div class="comparison-links">${pairButtons().slice(0,3).join("")}</div><details class="bench-fold"><summary>나머지 조합 보기</summary><div class="comparison-links">${pairButtons().slice(3).join("")}</div></details></section>`;
  }
  function pairButtons() {
    return results.flatMap(([a],i)=>results.slice(i+1).map(([b],j)=>
      `<button data-pair="${i},${i+j+1}">${esc(shortName(a))} / ${esc(shortName(b))} ↗</button>`));
  }
  function localBoard(context, gateway) {
    const detail = state.detail;
    const rows = detail?.latest.models || [];
    return context + benchmarkEvidence.recent(detail) + `<section class="panel bench-matrix">${moduleHead("모델별 게이트웨이 관측", `<small>${esc(detail?.target.name || "연결 대기")}</small>`)}
      ${detail ? `<div class="table-wrap"><table><thead><tr><th>모델</th><th>누적 요청</th><th>오류</th><th>출력 토큰</th><th>최근 완료 시간</th><th>진단</th></tr></thead><tbody>
      ${rows.map(name=>{const m=detail.traffic.find(s=>s.model===name);return `<tr><th><span class="rank-name">${logo(name)}${esc(name)}</span></th>
        <td>${fmt(m?.requests)}</td><td>${fmt(m?.errors)}</td><td>${fmt(m?.tokens)}</td><td>${fmt(m?.last_ms," ms")}</td><td>
        <button class="quiet" data-model="${esc(name)}" data-owner="${esc(detail.target.id)}">진단</button></td></tr>`;}).join("")}</tbody></table></div>
        <p class="sub">— 수집 전 · 선택한 엔드포인트의 게이트웨이를 경유한 요청 기준</p>` : empty("연결된 엔드포인트가 없습니다.")}
      </section>${gateway}`;
  }
  function view(context, gateway) {
    const tabs = [["evidence","업무 평가"],["public","공개 벤치마크"],["local","내 서빙 모델"]];
    const skin = localStorage.getItem("io.benchmark.theme") || "auto";
    return `<div class="benchmark-book" data-skin="${esc(skin)}"><div class="bench-top"><div class="board-tabs" aria-label="모델 비교 자료">
      ${tabs.map(([key,label])=>`<button data-board="${key}" aria-pressed="${tab===key}">${label}</button>`).join("")}</div>
      <details class="bench-directory"><summary>바로가기</summary><div><a href="#pipeline">최적화 파이프라인</a><a href="#reports">성능 리포트</a><a href="#wiki">기술 백서</a><a href="#access-settings">접속 설정</a></div></details></div>
      ${tab==="public"?publicBoard():tab==="local"?localBoard(context,gateway):benchmarkEvidence.view()}
      <div class="bench-foot"><details><summary>관련 자료</summary><a href="#fleet">Endpoints</a><a href="#activity">활동 기록</a><a href="#mcp">MCP 연결</a><a href="#wiki">기술 백서</a></details>
      <label>벤치마크 테마<select id="benchSkin">${[["auto","시스템"],["light","라이트"],["dark","다크"]].map(([k,v])=>`<option value="${k}" ${skin===k?"selected":""}>${v}</option>`).join("")}</select></label></div></div>`;
  }
  document.addEventListener("click", e=>{
    if (e.target.closest(".skip-console")) {
      e.preventDefault(); document.querySelector("#body").focus(); return;
    }
    const b=e.target.closest("button");
    if (!b) return;
    if (b.hasAttribute("data-expand-rank")) {
      expanded=!expanded; render(); document.querySelector("[data-expand-rank]").focus();
    }
    if (b.hasAttribute("data-profile")) {
      const [name,...scores]=results[Number(b.dataset.profile)];
      showInfo(name, metrics.map((m,i)=>row(m, scores[i].toFixed(1)+"%")).join("") + `<p class="sub"><a href="${source}" target="_blank" rel="noopener">원본 모델 카드 ↗</a></p>`);
    }
    if (b.hasAttribute("data-metric-info")) {
      const i=Number(b.dataset.metricInfo);
      showInfo(metrics[i], `<p>${descriptions[i]}의 Pass@1 점수(%). 값이 높을수록 해당 평가의 정답률이 높아요.</p>`);
    }
    if (b.dataset.pair) {
      [first,second]=b.dataset.pair.split(",").map(Number);
      render(); document.querySelector("[data-compare=first]").focus();
    }
  });
  document.addEventListener("click", e => {
    const button=e.target.closest("[data-bench-metric],[data-board]");
    if(!button) return;
    if(button.dataset.board) tab=button.dataset.board;
    else metric=Number(button.dataset.benchMetric);
    const selector=button.dataset.board ? '[data-board="'+tab+'"]' : '[data-bench-metric="'+metric+'"]';
    render();document.querySelector(selector)?.focus();
  });
  document.addEventListener("change",e=>{
    if(e.target.id==="benchSkin") {
      localStorage.setItem("io.benchmark.theme",e.target.value);
      e.target.closest(".benchmark-book").dataset.skin=e.target.value;
    }
    const side=e.target.dataset.compare;
    if(!side) return;
    const next=Number(e.target.value);
    if(side==="first"){if(next===second)second=first;first=next;}
    else {if(next===first)first=second;second=next;}
    render();document.querySelector('[data-compare="'+side+'"]').focus();
  });
  return {view, logo, pauseRefresh: () => tab !== "local" || Boolean(document.querySelector(".benchmark-book details[open], .benchmark-book :focus-visible"))};
})();
