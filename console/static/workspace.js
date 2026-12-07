"use strict";
const workspace = (() => {
  let activityType = "all",
    reportId = "",
    repeat = 0;
  const pref = (key) => localStorage.getItem("io.ui." + key);
  const glyph = (name) =>
    `<i class="ui-icon" style="--glyph:url(/static/assets/icons/${name}.svg)" aria-hidden="true"></i>`;
  const link = (view, label) =>
    `<a class="action-link" href="#${view}">${label} →</a>`;
  const stamp = (t) =>
    new Date(t * 1000).toLocaleString("ko-KR", {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  const labelMode = (run) => (run.mode === "live" ? "GPU 실측" : "CPU 리허설");
  const needTarget = () =>
    `<section class="panel">${empty("먼저 추론 서버나 모델 API를 연결하세요.")}${link("integrations", "연동 열기")}</section>`;
  const filters = (items, active, key) =>
    `<div class="work-filters">${items.map(([v, l]) => `<button data-${key}="${v}" aria-pressed="${active === v}">${l}</button>`).join("")}</div>`;
  const stageNames = ["계획 대기", "실행 중", "판정 완료", "확인 필요"];
  function stages(d) {
    const groups = [d.planned || [], [], [], []];
    for (const run of d.trials) {
      const stage =
        run.status === "running"
          ? 1
          : run.status === "complete" &&
              ["single_run_improvement", "consistent_improvement"].includes(
                run.verdict,
              )
            ? 2
            : 3;
      groups[stage].push(run);
    }
    return groups;
  }
  function requestPanel(view, d) {
    const entry = view === "overview" && history.state?.ioTrace?.target === d.target.id ? history.state.ioTrace : null;
    const run = d.trials.find(r => r.id === (entry?.run || reportId) && r.status === "complete")
      || d.trials.find(r => r.status === "complete");
    const round = entry?.run && entry.run === run?.id ? entry.repeat - 1 : run?.id === reportId ? repeat : 0;
    return requestReview.gatewayPanel(view, d) + requestReview.panel(view, run, round);
  }
  function pipeline(context) {
    const d = state.detail;
    if (!d) return needTarget();
    return (
      context + requestPanel("pipeline", d) +
      `<div class="work-heading"><span>최근 비교 실행 ${d.trials.length}건</span><button class="primary" data-new-plan>${glyph("plus")} 계획 추가</button></div>
      <div class="kanban">${stages(d)
        .map(
          (
            items,
            i,
          ) => `<section class="lane"><h2><i></i>${stageNames[i]} <small>${items.length}</small></h2>
        ${
          items
            .map(
              (
                r,
              ) => `<article><small>${r.model ? esc(labelMode(r)) : "실행 계획"}</small><h3>${esc(planTitle(r.recipe))}</h3>
        <p>${r.model ? esc(r.model) : esc(state.recipes.find((x) => x.id === r.recipe)?.hypothesis || "")}</p>
        ${r.status ? `<small>${esc(verdicts[r.verdict || r.status] || r.status)} · ${stamp(r.started)}</small>` : ""}
        ${
          r.status === "complete"
            ? `<button data-report="${esc(r.id)}">리포트 열기 →</button>`
            : r.status
              ? `<button data-job="${esc(r.id)}" data-file="runner.log">실행 로그 ↓</button>`
              : `<button data-configure="${esc(r.recipe)}">설정 검토 →</button>`
        }</article>`,
            )
            .join("") || '<p class="lane-empty">항목 없음</p>'
        }
        </section>`,
        )
        .join("")}</div>`
    );
  }
  function events(d) {
    const items = (d.notes || []).map((n) => ({
      kind: "note",
      at: n.at,
      title: n.body,
    }));
    for (const r of d.trials)
      items.push({
        kind: "run",
        at: r.started,
        title: planTitle(r.recipe) + " 비교 시작",
        detail: [r.model, labelMode(r), verdicts[r.verdict || r.status]]
          .filter(Boolean)
          .join(" · "),
        report: r.status === "complete" ? r.id : null,
      });
    for (const p of d.changes)
      items.push({
        kind: "policy",
        at: p.at,
        title:
          p.cap == null
            ? "출력 한도 해제"
            : "출력 한도 " + fmt(p.cap) + " 토큰 적용",
        detail: p.model,
      });
    for (const plan of d.plan_history || [])
      items.push({
        kind: "plan",
        at: plan.at,
        title: planTitle(plan.recipe) + " 계획 등록",
      });
    let previous;
    for (const s of d.history) {
      if (previous && previous !== s.status)
        items.push({
          kind: "signal",
          at: s.at,
          title:
            s.status === "online"
              ? "모델 목록 응답 복구"
              : "모델 목록 응답 상태 변경",
        });
      previous = s.status;
    }
    return items.sort((a, b) => b.at - a.at);
  }
  const eventKinds = {
    run: "비교 실행",
    policy: "정책",
    signal: "관측",
    note: "메모",
    plan: "계획",
  };
  function feed(items) {
    return (
      items
        .map(
          (e) =>
            `<div class="feed-row"><time>${stamp(e.at)}</time><div><small>${eventKinds[e.kind]}</small><strong>${esc(e.title)}</strong>${e.detail ? `<p>${esc(e.detail)}</p>` : ""}</div>${e.report ? `<button class="inline" data-report="${esc(e.report)}">리포트 →</button>` : ""}</div>`,
        )
        .join("") || empty("표시할 기록이 없어요.")
    );
  }
  function activity(context, notesOnly = false) {
    const d = state.detail;
    if (!d) return needTarget();
    return (
      context +
      `<section class="panel"><div class="panelhead"><h2>${notesOnly ? "운영 메모" : "운영 타임라인"}</h2><button class="quiet" data-new-note>${glyph("plus")} 메모 작성</button></div>
      ${notesOnly ? "" : filters([["all", "전체"], ...Object.entries(eventKinds)], activityType, "event-kind")}
      ${feed(events(d).filter((e) => notesOnly ? e.kind === "note" : activityType === "all" || activityType === e.kind))}</section>`
    );
  }
  function dashboard(d) {
    return requestPanel("overview", d) + `<div class="grid"><section class="panel">${moduleHead("최적화 파이프라인", link("pipeline", "보드 열기"))}
      <div class="stage-totals">${stages(d)
        .map(
          (items, i) =>
            `<div><small>${stageNames[i]}</small><strong>${items.length}</strong></div>`,
        )
        .join("")}</div></section>
      <section class="panel">${moduleHead("최근 활동", link("activity", "전체 기록"))}${feed(events(d).slice(0, 2))}</section></div>`;
  }
  const speed = [
    ["qa_p95_ttft_ms", "첫 토큰 지연", "TTFT · P95", "ms"],
    ["qa_p95_tpot_ms", "토큰당 생성 시간", "TPOT · P95", "ms/tok"],
    ["qa_p95_e2e_ms", "요청 완료 지연", "E2E · P95", "ms"],
    ["completed_output_tokens_per_s", "출력 처리량", "완료 요청 기준", "tok/s"],
  ];
  const number = (v) =>
    v == null
      ? "미측정"
      : Number(v).toLocaleString("ko-KR", { maximumFractionDigits: 2 });
  function speedCard([key, title, sub, unit], pair) {
    const a = pair.baseline[key],
      b = pair.candidate[key],
      delta = a > 0 && b != null ? ((b - a) / a) * 100 : null;
    const width = (v) =>
      v == null
        ? 0
        : Math.max(a || 0, b || 0) > 0
          ? (100 * v) / Math.max(a || 0, b || 0)
          : 0;
    return `<article class="speed-card ${a == null && b == null ? "unmeasured" : ""}"><small>${sub}</small><h3>${title}</h3>
      <div class="speed-value">${b == null ? "—" : number(b)} ${b == null ? "" : `<small>${unit}</small>`}</div>
      <div class="speed-track"><i style="width:${width(a)}%"></i><i style="width:${width(b)}%"></i></div>
      <p>${a == null && b == null ? "기준·후보 미측정" : "기준 " + number(a) + (a == null ? "" : " " + unit) + " · " + (delta == null ? "변화율 —" : (delta > 0 ? "+" : "") + number(delta) + "%")}</p></article>`;
  }
  const cache = new Map();
  function reportBody(run, data) {
    const pairs = data.repetitions;
    if (!pairs.length) return empty("이 판정서에는 반복별 측정값이 없어요.");
    repeat = Math.min(repeat, pairs.length - 1);
    const pair = pairs[repeat],
      a = pair.baseline,
      b = pair.candidate;
    const quality = (q) => (q == null ? "미측정" : number(q * 100) + "%");
    const qdiff =
      a.qa_quality != null && b.qa_quality != null
        ? (b.qa_quality - a.qa_quality) * 100
        : null;
    const latencyChange = a.qa_p95_e2e_ms > 0 && b.qa_p95_e2e_ms != null
      ? (b.qa_p95_e2e_ms / a.qa_p95_e2e_ms - 1) * 100 : null;
    const qualityChange = qdiff === 0 ? "통과율 동일" :
      "통과율 " + number(Math.abs(qdiff)) + "%p " + (qdiff > 0 ? "상승" : "하락");
    const tradeoff = latencyChange == null || qdiff == null ? "" :
      '<p class="tradeoff">요청 완료 지연 ' + (latencyChange === 0 ? "동일" :
        number(Math.abs(latencyChange)) + "% " + (latencyChange > 0 ? "증가" : "감소")) +
      " · " + qualityChange + "</p>";
    const measuredFirst = [...speed].sort(
      ([a], [b]) =>
        Number(pair.candidate[b] != null) - Number(pair.candidate[a] != null),
    );
    return `<div class="report-intro"><div><small>${labelMode(run)} · ${esc(run.model)}</small><h2>${esc(planTitle(run.recipe))}</h2></div>
      <label>측정 회차<select id="repeatPicker">${pairs.map((_, i) => `<option value="${i}" ${i === repeat ? "selected" : ""}>${i + 1}회차</option>`).join("")}</select></label></div>
      <div class="speed-caption"><span>후보 설정의 서빙 속도</span><small><i></i>기준 <i></i>후보</small></div>
      <div class="speed-grid">${measuredFirst.map((m) => speedCard(m, pair)).join("")}</div>
      <section class="panel"><div class="panelhead"><h2>품질과 채택 판정</h2><strong>${esc(verdicts[data.verdict] || data.verdict)}</strong></div>
      ${tradeoff}
      ${row("정답·근거 통과율", quality(a.qa_quality) + " → " + quality(b.qa_quality) + (qdiff == null ? "" : " (" + (qdiff > 0 ? "+" : "") + number(qdiff) + "%p)"))}
      ${row("최소 통과율", quality(data.min_quality))}${row("짝지은 질문 / 품질 회귀", number(pair.paired) + "건 / " + number(pair.regressions) + "건")}
      ${(pair.failed_cases || []).map((id, i) => `<button class="quiet" data-regression="${i}" data-repeat="${repeat + 1}" data-regression-job="${esc(run.id)}">${esc(id)} · 회귀 근거 보기</button>`).join("")}
      <button class="inline" data-quality-detail>선택한 요청 비교 →</button>
      ${row("요청 오류 · 기준 → 후보", number(a.errors) + " → " + number(b.errors))}
      ${row("목표 지표", (metricNames[data.metric]?.[0] || data.metric) + " · " + number(pair.before) + " → " + number(pair.after) + " " + (metricNames[data.metric]?.[1] || ""))}
      ${data.retest ? `<p><strong>재검증 조건</strong>　${esc(data.retest)}</p>` : ""}
      ${Object.keys(data.controls || {}).length ? `<details><summary>고정한 측정 조건</summary>${Object.entries(data.controls).map(([key,value]) => row(esc(key),esc(value))).join("")}</details>` : ""}
      ${pair.reasons.length ? `<p class="sub">${pair.reasons.map((k) => esc(decisionReasons[k] || k)).join(" · ")}</p>` : ""}
      ${run.mode === "fixture" ? '<p class="sub">CPU 리허설의 지연은 합성 요청 경로에서 측정한 값이에요. GPU 엔진 속도는 전용 장비 비교 후 확인할 수 있어요.</p>' : ""}
      <button class="quiet" data-job="${esc(run.id)}" data-file="decision.md">판정서 다운로드</button></section>${requestReview.panel("reports", run, repeat)}`;
  }
  function reports(context) {
    const d = state.detail;
    if (!d) return needTarget();
    const runs = d.trials.filter((r) => r.status === "complete");
    if (!runs.length)
      return (
        context +
        `<section class="panel">${empty("비교 실행을 완료하면 지연·처리량과 품질 변화가 여기에 표시돼요.")}${link("pipeline", "최적화 파이프라인")}</section>`
      );
    const run = runs.find((r) => r.id === reportId) || runs[0];
    if (reportId !== run.id) {
      reportId = run.id;
      repeat = 0;
    }
    return `<div class="report-controls">${context}<label class="report-select">비교 실행<select id="reportPicker">${runs.map((r) => `<option value="${esc(r.id)}" ${r.id === reportId ? "selected" : ""}>${stamp(r.started)} · ${esc(planTitle(r.recipe))} · ${labelMode(r)}</option>`).join("")}</select></label></div>
      <div id="performance" data-run="${esc(run.id)}">${cache.has(run.id) ? reportBody(run, cache.get(run.id)) : empty("성능 측정값 조회 중…")}</div>`;
  }
  async function hydrateReport() {
    const node = document.querySelector("#performance");
    if (!node || cache.has(node.dataset.run)) return;
    const id = node.dataset.run,
      run = state.detail.trials.find((r) => r.id === id);
    try {
      const data = await api("/api/reports/" + state.selected + "/" + id);
      cache.set(id, data);
      if (node.isConnected) {
        node.innerHTML = reportBody(run, data);
        requestReview.hydrate();
      }
    } catch (e) {
      if (node.isConnected) node.textContent = e.message;
    }
  }
  async function openRegression(button) {
    const {regressionJob, repeat, regression} = button.dataset;
    showInfo("회귀 요청 비교", '<p id="traceLoading">원본 요청 조회 중…</p>');
    const loading = $("#traceLoading");
    try {
      const path = `/api/reports/${state.selected}/${regressionJob}/regressions/${repeat}/${regression}`;
      const data = await api(path);
      if (!loading.isConnected || !$("#info").open) return;
      const arm = (title, item) => {
        const req = item.request;
        const body = req ? row("응답", req.answer?.answer ?? "응답 없음") +
          row("출처", req.answer?.source ?? "미기록") + (req.error ? row("오류", req.error) : "") +
          `<details><summary>원본 요청과 호출 단계 (${item.spans.length})</summary><pre>${esc(JSON.stringify(item, null, 2))}</pre></details>`
          : "<p>원본 요청 기록 없음</p>";
        return `<section class="trace-arm"><h3>${title}</h3>${row("Trace ID", item.trace_id)}${body}</section>`;
      };
      const question = data.baseline.request?.question ?? data.candidate.request?.question;
      showInfo(data.case_id + " · 회귀 요청 비교", (question ? `<p class="trace-question">${esc(question)}</p>` : "") +
        arm("기준", data.baseline) + arm("후보", data.candidate));
    } catch (err) {
      if (loading.isConnected) loading.textContent = err.message;
    }
  }
  function integrations() {
    const tile = (g, title, body, action) =>
      `<section class="panel connector"><span class="tile">${glyph(g)}</span><h2>${title}</h2><p>${body}</p>${action}</section>`;
    return `<div class="connectors">
      ${tile("server", "추론 서버", "서빙 엔진, GPU, KV 캐시, 대기 요청을 한 대상에서 수집", '<button class="quiet" data-connect="server">서버 연결</button>')}
      ${tile("network", "모델 API", "OpenAI 호환 또는 Anthropic 엔드포인트의 모델 목록과 응답 상태 확인", '<button class="quiet" data-connect="api">API 연결</button>')}
      ${tile("cable", "MCP", "외부 클라이언트에서 수집값·진단·비교 계획 조회", link("mcp", "연결 정보"))}</div>
      <section class="panel">${moduleHead("등록한 서빙 대상", link("fleet", "상세 관리"))}${list()}</section>`;
  }
  function settings() {
    return `<section class="panel settings-panel"><h2>화면 설정</h2><label>시작 화면<select id="homePref">${navigation.flatMap(({label,pages}) => pages.filter(([id]) => Object.hasOwn(views,id)).map(([id,page],i) =>
        `<option value="${id}" ${(pref("home") || "overview")===id ? "selected" : ""}>${i===0 ? label : label+" / "+page}</option>`)).join("")}</select></label>
      <label class="check"><input type="checkbox" id="refreshPref" ${pref("refresh") !== "off" ? "checked" : ""}> 화면 데이터 자동 갱신 (10초)</label><p class="sub">이 브라우저에 저장돼요. 시작 화면은 주소에 메뉴가 지정되지 않았을 때 열려요.</p></section>`;
  }
  function accessSettings() {
    return `<section class="panel settings-panel">${moduleHead("콘솔 연결", '<button id="token" class="quiet">접속 토큰 설정</button>')}
      ${row("서버 수집 주기", state.poll + "초")}${row("진단 방식", state.agent || "내장 규칙 기반")}</section>`;
  }
  function modal(kind) {
    const d = state.detail;
    if (!d) return;
    const note = kind === "note",
      key = d.target.id;
    const title = note ? "운영 메모 작성" : "비교 계획 추가";
    showInfo(
      title,
      `<form id="workForm"><p class="sub">${esc(d.target.name)}</p>
      ${
        note
          ? '<label>메모<textarea maxlength="1200" required rows="4" name="memo"></textarea></label>'
          : `<label>최적화 기법<select name="recipe">${state.recipes.map((r) => `<option value="${esc(r.id)}">${esc(planTitle(r.id))}</option>`).join("")}</select></label><p id="hypothesis"></p>`
      }
      <p role="alert"></p><button class="primary wide">저장</button></form>`,
    );
    const form = $("#workForm");
    if (!note) {
      const select = form.elements.recipe;
      select.value = state.recipe;
      select.onchange = () =>
        ($("#hypothesis").textContent =
          state.recipes.find((r) => r.id === select.value)?.hypothesis || "");
      select.onchange();
    }
    form.onsubmit = async (e) => {
      e.preventDefault();
      const button = form.querySelector("button");
      button.disabled = true;
      try {
        if (note) {
          await api("/api/targets/" + key + "/notes", "POST", {
            body: form.elements.memo.value,
          });
          activityType = "all";
        } else
          await api(
            "/api/targets/" + key + "/planned/" + form.elements.recipe.value,
            "PUT",
          );
        $("#info").close();
        await sync();
      } catch (err) {
        form.querySelector("[role=alert]").textContent = err.message;
      } finally {
        button.disabled = false;
      }
    };
  }
  function menu(open) {
    $("#sidebar").classList.toggle("open", open);
    $("#menuBackdrop").hidden = !open;
    $("#menuToggle").setAttribute("aria-expanded", String(open));
    if (open) $("#sidebar a[aria-current]")?.focus();
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("button,a");
    if (!b) return;
    if (b.id === "menuToggle") menu(b.getAttribute("aria-expanded") !== "true");
    if (b.id === "menuBackdrop" || b.closest("#sidebar")) menu(false);
    if (b.hasAttribute("data-new-plan")) modal("plan");
    if (b.hasAttribute("data-new-note")) modal("note");
    if (b.hasAttribute("data-regression")) openRegression(b);
    if (b.dataset.eventKind) {
      activityType = b.dataset.eventKind;
      render();
      document
        .querySelector('[data-event-kind="' + activityType + '"]')
        ?.focus();
    }
    if (b.hasAttribute("data-quality-detail")) {
      const panel = document.querySelector('[data-review-view="reports"]');
      panel?.scrollIntoView({block:"start"});
      panel?.focus({preventScroll:true});
      const drop = panel?.querySelector("[data-review-drop]");
      if (drop) { drop.value = "0"; drop.dispatchEvent(new Event("change")); }
    }
    if (b.dataset.configure) {
      state.recipe = b.dataset.configure;
      location.hash = "opt";
    }
    if (b.dataset.reviewPipeline) {
      reportId = b.dataset.reviewPipeline;
      repeat = Number(b.dataset.reportRepeat || 0);
    }
    if (b.dataset.report) {
      reportId = b.dataset.report;
      repeat = Number(b.dataset.reportRepeat || 0);
      location.hash = "reports";
    }
    if (b.dataset.connect) {
      const f = $("#regform");
      f.elements.kind.value = b.dataset.connect;
      f.elements.kind.dispatchEvent(new Event("change"));
      $("#register").showModal();
    }
  });
  document.addEventListener("change", (e) => {
    if (e.target.id === "homePref")
      localStorage.setItem("io.ui.home", e.target.value);
    if (e.target.id === "refreshPref")
      localStorage.setItem("io.ui.refresh", e.target.checked ? "on" : "off");
    if (e.target.id === "reportPicker") {
      reportId = e.target.value;
      repeat = 0;
      render();
    }
    if (e.target.id === "repeatPicker") {
      repeat = Number(e.target.value);
      render();
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && $("#sidebar").classList.contains("open")) {
      menu(false);
      $("#menuToggle").focus();
    }
  });
  return {
    pipeline,
    activity,
    reports,
    dashboard,
    integrations,
    settings,
    accessSettings,
    hydrateReport,
    pref,
  };
})();
