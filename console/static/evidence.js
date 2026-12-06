"use strict";
const recordedReviews = (() => {
  const titles = {"field-v2": "공유 답변 모델 교체", "caption-cache": "사진 판독 캐시"};
  const decisions = {pass: "채택 후보", reject: "기각", hold: "보류"};
  const cache = new Map();
  function href(sample, id) {
    const query = new URLSearchParams({sample});
    if (id) query.set("case", id);
    return "#evidence?" + query;
  }
  function view() {
    const query = new URLSearchParams(location.hash.split("?")[1]);
    const sample = query.get("sample") || "field-v2";
    if (!Object.hasOwn(titles, sample)) return empty("등록되지 않은 비교예요.");
    return '<nav class="work-filters" aria-label="CPU 실측 샘플">' + Object.entries(titles).map(([key,title]) =>
      `<a class="inline" href="${href(key)}" ${key === sample ? 'aria-current="page"' : ""}>${title}</a>`).join("") +
      `</nav><section id="sampleReview" class="panel recorded-review" data-sample="${sample}" data-case="${esc(query.get("case") || "")}">기록 조회 중…</section>`;
  }
  function response(side, title) {
    return `<section><h3>${title} · ${side.passed ? "통과" : "실패"}</h3><p>${esc(side.answer || "응답 없음")}</p>
      <p>반환 출처　<code>${esc(side.source ?? "기록 없음") || "빈 출처"}</code></p>
      <p>trace　<code>${esc(side.trace_id)}</code></p>
      <details><summary>원본 응답과 배포</summary><pre>${esc(side.raw || "기록 없음")}</pre>
      ${side.steps.map(s => `<p>${esc(s.step)} · <code>${esc(s.deployment_id)}</code></p>`).join("")}</details></section>`;
  }
  function body(sample, data, id) {
    const failed = data.pairs.filter(p => p.regression);
    const overview = `<small>CPU 실측 · 출장 규정 / 설비 점검</small>
      <div class="panelhead"><h2>${esc(data.title)} · ${decisions[data.verdict]}</h2><strong>회귀 ${failed.length}건</strong></div>
      <p>${esc(data.reason)}</p>`;
    const retest = `<details><summary>같은 조건으로 재시험 준비</summary><p>${esc(data.retest)}</p>
      <p>설정 파일의 로컬 모델 서버를 기동한 뒤 저장소 루트에서 실행하세요. 출력 경로는 회차마다 새로 지정하세요.</p>
      <pre>${esc(data.replay_command)}</pre></details>`;
    if (id) {
      const item = data.pairs.find(p => p.case_id === id);
      const back = `<a href="${href(sample)}">← 비교 결과</a>`;
      if (!item) return back + empty("이 비교에 속하지 않는 문항이에요.");
      return overview + back + `<h3>${esc(id)} · ${esc(item.baseline.question)}</h3>
        ${item.expected ? `<p>기대 답변　${esc(item.expected.answer)}　·　기대 출처　${esc(item.expected.source) || "빈 출처"}</p>` : ""}
        <div class="review-pair">${response(item.baseline,"기준")}${response(item.candidate,"후보")}</div>
        ${retest}`;
    }
    const ordered = [...failed, ...data.pairs.filter(p => !p.regression)];
    return overview + retest + `
      <details><summary>비교 ID와 고정 입력</summary><p>${esc(data.changed_variable)}</p><p>비교 ID　<code>${esc(data.trial_pair_id)}</code></p>
      <p>워크로드 SHA-256　<code>${esc(data.workload_sha256)}</code></p></details>
      <h3>문항별 결과</h3>` + ordered.map(p =>
      `<a class="review-case" href="${href(sample,p.case_id)}"><strong>${esc(p.case_id)}</strong>
        <span>${esc(p.baseline.question)}</span><small>${p.regression ? "회귀" : p.candidate.passed ? "통과" : "기존·후보 실패"} →</small></a>`).join("");
  }
  async function hydrate() {
    const node = $("#sampleReview");
    if (!node) return;
    const sample = node.dataset.sample;
    try {
      if (!cache.has(sample)) cache.set(sample, await api("/api/sample-reviews/" + sample));
      if (node.isConnected) node.innerHTML = body(sample, cache.get(sample), node.dataset.case);
    } catch (err) {
      if (node.isConnected) node.textContent = err.message;
    }
  }
  return {view, hydrate};
})();
