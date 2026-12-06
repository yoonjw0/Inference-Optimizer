"use strict";
const studyWiki = (() => {
  const categories = { theory: "기술 원리", lab: "적용 가이드", record: "검증 기록" };
  let category = "", query = "", timer, request = 0;

  function index(root) {
    root.innerHTML = `<div class="wiki-tools">
      <label class="wiki-search"><i class="ui-icon" style="--glyph:url(/static/assets/icons/search.svg)" aria-hidden="true"></i><input type="search" placeholder="주제, 기법, 본문 검색" aria-label="백서 검색"></label>
      <button class="primary" type="button" data-publish><i class="ui-icon" style="--glyph:url(/static/assets/icons/plus.svg)" aria-hidden="true"></i>문서 등록</button></div>
      <div class="wiki-categories" aria-label="문서 분류"></div>
      <div class="wiki-index"><div class="wiki-results" aria-live="polite"></div>
      <aside class="wiki-path"><h2>프리픽스 캐시 적용 순서</h2>
      <a href="#wiki/cache-memory"><small>기술 원리</small>KV 캐시의 작동 원리</a>
      <a href="#wiki/prefix-lab"><small>적용 가이드</small>반복 문서 QA로 캐시 비교</a>
      <a href="#wiki/rehearsal-record"><small>검증 기록</small>CPU 판정을 보류한 이유</a></aside></div>`;
    const input = root.querySelector("input");
    const filters = root.querySelector(".wiki-categories");
    const results = root.querySelector(".wiki-results");
    input.value = query;
    function chips() {
      filters.innerHTML = Object.entries({"": "전체", ...categories}).map(([id, label]) =>
        `<button data-category="${id}" aria-pressed="${category === id}">${label}</button>`
      ).join("");
    }
    async function refresh() {
      const ticket = ++request;
      const params = new URLSearchParams({q: query});
      if (category) params.set("category", category);
      try {
        const entries = await api("/api/wiki?" + params);
        if (!root.isConnected || ticket !== request) return;
        root.querySelector(".wiki-path").hidden = Boolean(query || category);
        results.innerHTML = `<div class="wiki-count">문서 ${entries.length}편</div>` +
          entries.map(x => `<a class="wiki-entry" href="#wiki/${encodeURIComponent(x.id)}">
          <span class="wiki-type">${categories[x.category]}</span><span><strong>${esc(x.title)}</strong>
          <small>${esc(x.summary)}</small></span><i class="ui-icon" style="--glyph:url(/static/assets/icons/chevron-right.svg)" aria-hidden="true"></i></a>`).join("") +
          (entries.length ? "" : '<p class="empty">일치하는 문서가 없어요. 검색어나 분류를 바꿔보세요.</p>');
      } catch (e) { if (root.isConnected && ticket === request) results.textContent = e.message; }
    }
    chips(); refresh();
    input.oninput = () => {
      query = input.value;
      ++request;
      clearTimeout(timer); timer = setTimeout(refresh, 140);
    };
    filters.onclick = event => {
      const button = event.target.closest("button");
      if (!button) return;
      category = button.dataset.category;
      chips(); filters.querySelector('[aria-pressed="true"]').focus(); refresh();
    };
    root.querySelector("[data-publish]").onclick = () => publish(root);
  }

  function publish(root) {
    const dialog = document.createElement("dialog");
    dialog.className = "wiki-upload";
    dialog.setAttribute("aria-label", "백서 문서 등록");
    dialog.innerHTML = `<form><div class="dialogtitle"><h2>백서 문서 등록</h2>
      <button type="button" aria-label="닫기">×</button></div>
      <label>분류<select name="category">${Object.entries(categories).map(([k,v]) => `<option value="${k}">${v}</option>`).join("")}</select></label>
      <label>Markdown 파일<input name="file" type="file" accept=".md,.markdown,text/markdown,text/plain" required></label>
      <p class="sub">첫 줄은 # 제목, 다음 문단은 요약으로 작성하세요. 최대 256 KiB. 등록한 글은 이 콘솔의 사용자에게 표시돼요.</p>
      <p role="alert" class="errtext"></p><button class="primary wide">등록</button></form>`;
    root.append(dialog); dialog.showModal();
    dialog.onclose = () => dialog.remove();
    dialog.querySelector("[type=button]").onclick = () => dialog.close();
    dialog.querySelector("form").onsubmit = async event => {
      event.preventDefault();
      const form = event.currentTarget;
      const button = form.querySelector(".primary");
      button.disabled = true;
      try {
        const file = form.elements.file.files[0];
        if (file.size > 262144) throw Error("256 KiB 이하의 파일을 선택하세요.");
        const markdown = new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
        const article = await api("/api/wiki", "POST", {category:form.elements.category.value, markdown});
        dialog.close(); query = category = ""; location.hash = "wiki/" + article.id;
      } catch(e) {
        form.querySelector("[role=alert]").textContent = e.message;
      } finally { button.disabled = false; }
    };
  }

  async function open(id) {
    clearTimeout(timer);
    const root = document.createElement("div");
    root.className = "wiki";
    $("#body").replaceChildren(root);
    if (!id) { index(root); return; }
    root.innerHTML = '<p class="empty">문서 불러오는 중…</p>';
    try {
      const article = await api("/api/wiki/" + encodeURIComponent(id));
      if (!root.isConnected) return;
      $("#heading").textContent = article.title;
      $("#description").textContent = categories[article.category];
      document.title = article.title + " · 기술 백서";
      root.innerHTML = `<a class="wiki-back" href="#wiki">← 전체 문서</a>
        <div class="wiki-reading"><article>${article.html}</article>
        <aside aria-label="문서 차례">${article.outline.length ? "<strong>이 문서에서</strong>" : ""}
        ${article.outline.map(h => `<button data-section="${esc(h.id)}">${esc(h.text)}</button>`).join("")}</aside></div>`;
      root.querySelector("aside").onclick = e => {
        const target = e.target.closest("[data-section]");
        if (target) document.getElementById(target.dataset.section)?.scrollIntoView({block:"start"});
      };
      window.scrollTo(0, 0);
    } catch(e) {
      if (root.isConnected) root.innerHTML = `<a class="wiki-back" href="#wiki">← 전체 문서</a><p class="empty">${esc(e.message)}</p>`;
    }
  }
  return {open};
})();
