"use strict";
const $ = (s) => document.querySelector(s);
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const operatorMode = new URLSearchParams(location.search).get("mode") === "operator";
const state = {
  view: "overview",
  signal: "",
  recipe: "prefix-cache",
  loaded: false,
  rows: [],
  recipes: [],
  selected: "",
  detail: null,
  model: "",
  threads: new Map(),
  busy: new Set(),
  startingRehearsal: false,
  poll: 30,
  agent: null,
};
const views = {
  overview: "Overview",
  requests: "Requests",
  diagnostics: "Diagnostics",
  optimization: "Optimization",
  services: "애플리케이션",
  "legacy-lab": "Technical comparison profiles",
  pipeline: "비교 실행",
  activity: "활동 기록",
  reports: "성능 리포트",
  "embedding-report": "Embedding Report",
  "llm-report": "LLM Report",
  integrations: "연동",
  settings: "설정",
  health: "Serving Health",
  notes: "Operator Notes",
  "access-settings": "Access",
  fleet: "Endpoints",
  models: "모델 벤치마크",
  opt: "Serving Benchmarks",
  wiki: "기술 백서",
  mcp: "MCP 연결",
};
// Route keys stay stable so saved links and workspace preferences continue to work.
const navigation = [
  {label:"Overview", icon:"panels-top-left", pages:[["overview","Overview"]]},
  {label:"Serving", icon:"server", pages:[["health","Serving Health"],["fleet","Endpoints"],["integrations","Connections"]]},
  {label:"Requests", icon:"activity", pages:[["requests","Requests"],["services","Applications"]]},
  {label:"Diagnostics", icon:"search", pages:[["diagnostics","Bottlenecks"]]},
  {label:"Optimization", icon:"layers-3", pages:[["optimization","Recommendations"]]},
  {label:"Comparisons", icon:"chart-no-axes-column-increasing", pages:[["opt","Compare"],["activity","History"]]},
  {label:"Reports", icon:"file-chart-column", pages:[["reports","Optimization Report"],["embedding-report","Embedding Report"],["llm-report","LLM Report"]]},
  {label:"Settings", icon:"settings-2", pages:[["settings","Preferences"],["wiki","Technical Library"],["mcp","MCP"],["notes","Operator Notes"],["access-settings","Access"]]},
];
if (!operatorMode) {
  delete views["access-settings"];
  $("#access").remove();
}
function setupMenu() {
  $("#mainMenu").innerHTML = navigation.map(({label,icon,pages}) =>
    `<a href="#${pages[0][0]}" data-nav="${pages[0][0]}"><i class="ui-icon" style="--glyph:url(./static/assets/icons/${icon}.svg)" aria-hidden="true"></i>${label}</a>`
  ).join("");
}
function sectionMenu(view) {
  const group = navigation.find(g => g.pages.some(([id]) => id === view)) || navigation.find(g => g.label === "Comparisons");
  const links = $("#sectionMenu");
  if (links.dataset.group !== group.label) {
    links.dataset.group = group.label;
    links.innerHTML = group.pages.filter(([id]) => Object.hasOwn(views,id)).map(([id,label]) =>
      `<a href="#${id}" data-page="${id}">${label}</a>`).join("");
  }
  for (const el of $("#mainMenu").children) {
    if (el.dataset.nav === group.pages[0][0]) el.setAttribute("aria-current", "true");
    else el.removeAttribute("aria-current");
  }
  for (const el of links.children) {
    if (el.dataset.page === view) el.setAttribute("aria-current", "page");
    else el.removeAttribute("aria-current");
  }
  return group;
}
const fmt = (v, unit = "") =>
  v == null
    ? "—"
    : Number(v).toLocaleString("ko-KR", { maximumFractionDigits: 1 }) + unit;
const when = (t) =>
  t ? new Date(t * 1000).toLocaleTimeString("ko-KR", { hour12: false }) : "—";
function error(e) {
  $("#error").hidden = !e;
  $("#error").replaceChildren();
  if (e) {
    const label = document.createElement("span");
    label.textContent = e.message || String(e);
    const close = document.createElement("button");
    close.type = "button"; close.textContent = "닫기";
    close.style.marginLeft = "12px";
    close.onclick = () => error(null);
    $("#error").append(label, close);
  }
}
// ngrok free-tier may return an HTML interstitial to JSON requests from browsers.
if (location.hostname.endsWith(".ngrok-free.app") || location.hostname.endsWith(".ngrok.app")) {
  const nativeFetch = window.fetch.bind(window);
  window.fetch = (input, init = {}) => {
    const url = new URL(input instanceof Request ? input.url : input, location.href);
    if (url.origin !== location.origin) return nativeFetch(input, init);
    const headers = new Headers(init.headers || (input instanceof Request ? input.headers : undefined));
    headers.set("ngrok-skip-browser-warning", "1");
    return nativeFetch(input, {...init, headers, cache: "no-store"});
  };
}
async function api(path, method = "GET", data) {
  const token = operatorMode && sessionStorage.getItem("inference-optimizer.token");
  const r = await fetch(path, {
    method,
    headers: {
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...(data ? { "Content-Type": "application/json" } : {}),
    },
    body: data ? JSON.stringify(data) : undefined,
  });
  if (r.status === 401) {
    if (!operatorMode) throw Error("데모 데이터를 불러올 수 없습니다. 연결 상태를 확인하세요.");
    if (!$("#access").open) $("#access").showModal();
  }
  if (!r.ok) {
    const obj = await r.json().catch(() => ({}));
    throw Error(
      typeof obj.detail === "string"
        ? obj.detail
        : "입력값과 연결 상태를 확인하세요. HTTP " + r.status,
    );
  }
  if (!(r.headers.get("content-type") || "").includes("json")) {
    throw Error("서버 응답 형식이 올바르지 않습니다. 페이지를 새로고침해 주세요.");
  }
  return r.json();
}
let generation = 0;
async function sync() {
  const mine = ++generation,
    data = await api("/api/inventory");
  if (mine !== generation) return;
  state.services = data.services;
  state.rows = data.targets;
  state.recipes = data.recipes || [];
  state.poll = data.poll_seconds;
  state.agent = data.agent_model;
  if (!state.loaded && state.view === "overview" && history.state?.ioTrace?.target)
    state.selected = history.state.ioTrace.target;
  if (!state.rows.some((r) => r.target.id === state.selected))
    state.selected = state.rows[0]?.target.id || "";
  const d = state.selected ? await api("/api/targets/" + state.selected) : null;
  if (mine !== generation) return;
  state.loaded = true;
  state.detail = d;
  if (!d?.latest.models?.includes(state.model))
    state.model = d?.latest.models?.[0] || "";
  $("#clock").textContent = "동기화 " + when(data.now);
  error(null);
  if (state.view !== "wiki") render();
  else scope();
}
const pill = (s) =>
  '<span class="pill ' +
  (s === "online" ? "" : "offline") +
  '">' +
  (s === "online" ? "● 연결" : "○ 미연결") +
  "</span>";
const moduleHead = (title, action = "") =>
  `<div class="panelhead"><h2>${title}</h2>${action}</div>`;
const empty = (msg) => '<div class="empty">' + msg + "</div>";
const inline = (op, label) =>
  '<button class="inline" data-op="' + op + '">' + label + "</button>";
function list() {
  if (!state.rows.length)
    return empty(
      "등록된 엔드포인트가 없습니다.",
    );
  return state.rows
    .map(
      ({ target: t, latest: s }) =>
        '<button class="target ' +
        (t.id === state.selected ? "selected" : "") +
        '" data-target="' +
        esc(t.id) +
        '"><span class="cluster"><i class="tile">' +
        (t.kind === "api" ? '<i class="ui-icon" style="--glyph:url(./static/assets/icons/network.svg)" aria-hidden="true"></i>' : '<i class="ui-icon" style="--glyph:url(./static/assets/icons/server.svg)" aria-hidden="true"></i>') +
        "</i><span><b>" +
        esc(t.name) +
        "</b><small>" +
        esc(
          [
            t.demo ? "DEMO" : t.kind === "api" ? "API" : "HOST",
            s.framework || t.provider,
            (s.models?.length || 0) + "개 모델",
          ].join(" · "),
        ) +
        "</small></span></span>" +
        pill(s.status) +
        "</button>",
    )
    .join("");
}
function models() {
  const detail = state.detail;
  return (detail?.latest.models || []).map(name =>
    `<div class="modelrow"><span class="rank-name">${modelBoard.logo(name)}<span class="stack"><b>${esc(name)}</b>
    <small>${esc(detail.target.name)}${detail.target.demo ? " · 합성 데모" : ""}</small></span></span>
    <button class="quiet" data-model="${esc(name)}" data-owner="${esc(detail.target.id)}">진단</button></div>`
  ).join("") || empty("최근 수집된 모델이 없습니다.");
}
function cards() {
  const total = state.rows.length,
    online = state.rows.filter((r) => r.latest.status === "online").length;
  const count = state.rows.reduce(
    (n, r) => n + (r.latest.models?.length || 0),
    0,
  );
  const q = state.rows.filter((r) => r.latest.waiting != null);
  const metrics = [
    [
      "등록 엔드포인트",
      total,
      "서버 " +
        state.rows.filter((r) => r.target.kind === "server").length +
        " · API " +
        state.rows.filter((r) => r.target.kind === "api").length,
    ],
    ["연결된 엔드포인트", online, "모델 목록 API 기준"],
    ["서빙 모델", count, "엔드포인트별 모델 수"],
    [
      "대기 요청",
      q.length ? fmt(q.reduce((n, r) => n + r.latest.waiting, 0)) : "—",
      "큐 지표 제공 서버 " + q.length + "대",
    ],
  ];
  return (
    '<div class="metrics">' +
    metrics
      .map(
        ([t, v, sub]) =>
          '<article class="metric"><div class="metricname">' +
          t +
          "</div><strong>" +
          v +
          "</strong><small>" +
          sub +
          "</small></article>",
      )
      .join("") +
    "</div>"
  );
}
const row = (a, b) =>
  '<div class="detailrow"><span>' +
  a +
  "</span><strong>" +
  esc(b) +
  "</strong></div>";
function telemetry() {
  const d = state.detail,
    s = d?.latest || {},
    t = d?.target;
  const gpu = (s.gpus || [])
    .map((g) =>
      row(
        esc(g.name),
        fmt(g.util, "%") +
          " · " +
          fmt(g.used_mib == null ? null : g.used_mib / 1024, " GiB 사용"),
      ),
    )
    .join("");
  const lines = !t
    ? ""
    : t.kind === "api"
      ? row("모델 목록 응답", fmt(s.latency, " ms"))
      : row(
          "추론 프레임워크",
          [s.framework || "미확인", s.version].filter(Boolean).join(" "),
        ) +
        row(
          "CPU / 메모리",
          fmt(s.cores, " cores") + " · " + fmt(s.ram_gib, " GiB"),
        ) +
        row(
          "CPU 사용률 / 가용 메모리",
          fmt(s.cpu_pct, "%") + " · " + fmt(s.ram_available_gib, " GiB"),
        ) +
        row("KV 캐시 점유율", fmt(s.kv, "%")) +
        (s.resident_models
          ? row("메모리 상주 모델", s.resident_models.join(", ") || "0개")
          : "") +
        gpu;
  return (
    '<section class="panel">' +
    moduleHead("리소스 모니터링", "<small>" + esc(t?.name || "") + "</small>") +
    (t ? lines : empty("엔드포인트를 선택하세요.")) +
    (s.issues?.length
      ? '<p class="micro warn">' + esc(s.issues.join(" / ")) + "</p>"
      : "") +
    "</section>"
  );
}
const signals = {
  gpu_util: ["GPU 사용률", "%"],
  kv: ["KV 캐시 점유율", "%"],
  waiting: ["대기 요청", "건"],
  latency: ["모델 목록 응답", "ms"],
};
function signalView() {
  const { target, latest, history } = state.detail;
  const samples = history.slice(-60);
  const keys = target.kind === "api" ? ["latency"] : Object.keys(signals);
  const key = keys.includes(state.signal)
    ? state.signal
    : keys.find((k) => samples.some((s) => s[k] != null)) || keys[0];
  const [label, unit] = signals[key];
  const tabs = keys
    .map(
      (k) =>
        `<button data-signal="${k}" aria-pressed="${k === key}">${signals[k][0]}</button>`,
    )
    .join("");
  const values = samples.map((s) => s[key]).filter(Number.isFinite);
  return `<section class="instrument">
    <div class="instrument-head"><div class="instrument-name"><span>성능 추이</span><h2>${esc(target.name)}</h2></div>
    <span class="source">${target.demo ? "합성 데모 · " : ""}${state.poll}초 수집</span></div>
    <div class="selectors" aria-label="관측 지표">${tabs}</div>
    <div class="signal-summary"><div class="reading"><strong>${fmt(latest[key])}</strong> ${unit}</div>
    ${values.length ? `<div class="range">최소 <b>${fmt(Math.min(...values), unit)}</b> · 최대 <b>${fmt(Math.max(...values), unit)}</b></div>` : ""}</div>
    <div class="plot"><canvas id="chart" data-key="${key}" role="img" aria-label="${label} 최근 ${values.length}개 관측값, 현재 ${fmt(latest[key], unit)}"></canvas>
    ${values.length ? "" : '<span class="hint">이 지표의 수집값이 없습니다.</span>'}</div>
    <div class="chartfoot"><span>${when(samples[0]?.at)}</span><span>최근 ${samples.length}회 수집</span><span>${when(samples.at(-1)?.at)}</span></div>
  </section>`;
}
function draw() {
  const canvas = $("#chart");
  if (!canvas) return;
  const key = canvas.dataset.key;
  const samples = state.detail.history.slice(-60);
  const values = samples.map((s) => s[key]).filter(Number.isFinite);
  const width = canvas.clientWidth,
    height = canvas.clientHeight;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  const ceiling =
    signals[key][1] === "%"
      ? 100
      : Math.max(1, Math.ceil(Math.max(0, ...values)));
  const left = 4,
    right = width - 36,
    top = 8,
    bottom = height - 9;
  ctx.font = "10px monospace";
  for (const fraction of [0, 0.5, 1]) {
    const y = bottom - fraction * (bottom - top);
    ctx.fillStyle = "#dce4f1";
    ctx.fillRect(left, y, right - left, 1);
    ctx.fillStyle = "#637083";
    ctx.fillText(fmt(ceiling * fraction), right + 6, y + 3);
  }
  const start = samples[0]?.at,
    duration = samples.at(-1)?.at - start;
  ctx.strokeStyle = ctx.fillStyle = "#2265c4";
  ctx.lineWidth = 2.5;
  let previous;
  for (const sample of samples) {
    if (!Number.isFinite(sample[key])) {
      previous = null;
      continue;
    }
    const x = duration
      ? left + ((right - left) * (sample.at - start)) / duration
      : right;
    const y = bottom - ((bottom - top) * sample[key]) / ceiling;
    if (previous) {
      ctx.beginPath();
      ctx.moveTo(...previous);
      ctx.lineTo(x, y);
      ctx.stroke();
    }
    ctx.beginPath();
    ctx.arc(x, y, 2.5, 0, Math.PI * 2);
    ctx.fill();
    previous = [x, y];
  }
}
function trialPanel() {
  const d = state.detail;
  if (!d) return "";
  return (
    '<section class="panel">' +
    moduleHead("설정 비교 이력") +
    (d.trials || [])
      .map(
        (r) =>
          '<div class="modelrow"><div class="stack"><b>' +
          esc(planTitle(r.recipe)) +
          "</b><small>" +
          esc(r.mode === "live" ? "GPU" : "CPU 리허설") +
          " · " +
          esc(verdicts[r.verdict || r.status] || r.verdict || r.status) +
          " · " + esc(new Date(r.started * 1000).toLocaleString("ko-KR")) +
          " · " + esc(r.model) +
          "</small></div><div>" +
          (r.status === "complete" ? `<button class="inline" data-result="${esc(r.id)}">결과 비교</button> ` : "") +
          (r.status === "complete"
            ? [
                "decision.md",
                ...([
                  "single_run_improvement",
                  "consistent_improvement",
                ].includes(r.verdict)
                  ? ["autobuild.json"]
                  : []),
              ]
            : ["runner.log"]
          )
            .map(
              (f) =>
                '<button class="inline" data-file="' +
                esc(f) +
                '" data-job="' +
                esc(r.id) +
                '">' +
                esc(f) +
                "</button>",
            )
            .join(" ") +
          "</div></div>",
      )
      .join("") +
    (d.trials?.length
      ? ""
      : empty("비교 실행 기록이 없습니다.")) +
    "</section>"
  );
}
const plans = [
  ["prefix-cache", "Prefix caching", "반복 질문 · Follow-up TTFT"],
  ["kv-precision", "KV cache precision", "KV cache dtype · P95 E2E latency"],
  ["ngram", "N-gram speculative decoding", "출력 token당 시간 · TPOT"],
  ["weight-precision", "Weight quantization", "양자화 전후 latency와 응답 품질"],
  ["attention-kernel", "Attention kernel", "출력 token당 시간 · TPOT"],
];
const metricNames = {
  followup_ttft: ["Follow-up TTFT · median", "ms"], ttft: ["TTFT · P95", "ms"],
  e2e: ["E2E latency · P95", "ms"], tpot: ["TPOT · P95", "ms"],
  faq_goodput: ["유효 FAQ 처리량", "건/분"],
};
const verdicts = {
  consistent_improvement: "반복 개선", single_run_improvement: "단일 실행 개선",
  rejected: "채택 보류", inconclusive: "판정 유보", running: "실행 중",
  failed: "실행 실패", interrupted: "실행 중단", complete: "완료",
};
const decisionReasons = {
  fixture_only: "CPU 리허설 표본", baseline_unusable: "기준 측정 조건 미충족",
  missing_ttft: "첫 토큰 측정 누락", request_errors: "요청 오류 발생",
  answer_or_citation_regression: "응답·인용 품질 기준 미달",
  ttft_budget_exceeded: "첫 응답 지연 한도 초과", paired_qa_regression: "동일 질문의 정답 회귀",
  objective_unavailable: "목표 지표 미수집", objective_did_not_improve: "목표 지표 개선 없음",
  improved: "채택 기준 충족",
};
const planTitle = id => plans.find(([key]) => key === id)?.[1] || state.recipes.find(r=>r.id===id)?.name || id;

const planRequests = new Map();
function loadPlan(id) {
  if (!planRequests.has(id)) {
    planRequests.set(id, api("/api/plans/" + id).catch(e => {
      planRequests.delete(id);
      throw e;
    }));
  }
  return planRequests.get(id);
}
function engineOptions(args) {
  const options = new Map();
  let flag;
  for (const arg of args || []) {
    if (arg.startsWith("--")) {
      flag = arg;
      options.set(flag, "");
    } else if (flag) {
      options.set(flag, (options.get(flag) + " " + arg).trim());
    }
  }
  return options;
}
function planPreview(id, p, fixtureLoad = null) {
  const intro = `<p class="result-intro">${esc(p.hypothesis || p.setup)}</p>`;
  if (!p.baseline) return intro;
  const configs = [p.baseline, p.candidate];
  const options = configs.map(c => engineOptions(c.engine_args));
  const load = fixtureLoad || p.workload;
  const profiles = configs.map((config, i) => {
    const other = options[1 - i];
    const changes = [...options[i]].filter(([flag, value]) => other.get(flag) !== value);
    return `<section><small>${i ? "Candidate" : "Baseline"}</small>
      <h3>${esc(config.profile)}</h3><p>${esc(config.model)}</p>
      ${changes.map(([flag, value]) => `<code>${esc([flag, value].filter(Boolean).join(" "))}</code>`).join("")}</section>`;
  }).join("");
  return `<div class="profile-pair">${profiles}</div>
    ${row("평가 지표", metricNames[p.metric]?.[0] || p.metric)}
    ${row(fixtureLoad ? "CPU 리허설 부하" : "CLI 기본 부하", p.workload.scenario + " · " + load.count + "건 · " + load.qps + " QPS · " + load.repeats + "회 반복")}
    ${row("최소 품질", fmt(p.guards.min_quality * 100, "%"))}
    <details><summary>GPU 실행 명령</summary><pre>${esc("python3 inference_optimizer.py tune " + id + " --start --device GPU --repeats 2 --out runs/" + id)}</pre></details>`;
}
function updatePreview(expanded) {
  const panel = $("#planPreview");
  if (!panel) return;
  const id = state.recipe;
  loadPlan(id).then(plan => {
    if (panel.isConnected && state.recipe === id) {
      panel.innerHTML = planPreview(id, plan, state.detail?.fixture_load);
      if (state.detail?.runner === "fixture" && plan.baseline) {
        const model = [plan.baseline.model, plan.candidate.model].find(
          name => state.detail.latest.models?.includes(name),
        );
        if (model) {
          const running = state.startingRehearsal || state.detail.trials.some(t => t.status === "running");
          panel.insertAdjacentHTML("beforeend", `<div class="rehearsal-action"><span>CPU dry run · 합성 응답</span>
            <button class="primary" data-rehearse="${esc(id)}" data-trial-model="${esc(model)}"
              data-trial-target="${esc(state.detail.target.id)}" ${running ? "disabled" : ""}>${running ? "비교 진행 중" : "CPU dry run 실행"}</button></div>`);
        }
      }
      if (expanded && panel.querySelector("details")) panel.querySelector("details").open = true;
    }
  }).catch(e => {
    if (panel.isConnected && state.recipe === id) panel.textContent = e.message;
  });
}

function workflow() {
  const d = state.detail;
  return `<div class="grid experiments"><section class="panel">
    ${moduleHead("Benchmark 선택", '<a class="action-link" href="#pipeline">실행 기록 →</a>')}
    <label>전체 기법<select id="configRecipe">${state.recipes.map(r=>`<option value="${esc(r.id)}" ${r.id===state.recipe?"selected":""}>${esc(planTitle(r.id))}</option>`).join("")}</select></label>
    ${plans.map(([key, title, purpose]) =>
      `<button class="plan-choice" data-recipe="${key}" aria-pressed="${key === state.recipe}"><span class="stack"><strong>${title}</strong><small>${purpose}</small></span><i class="ui-icon" style="--glyph:url(./static/assets/icons/arrow-up-right.svg)" aria-hidden="true"></i></button>`
    ).join("")}</section>
    <section class="panel preview">${moduleHead(esc(planTitle(state.recipe)), "<small>실행 계획</small>")}
      <div id="planPreview" data-recipe="${state.recipe}">계획 조회 중…</div></section></div>
    <div class="diagnosis-strip"><span>${d ? esc(d.target.name) : "연결된 엔드포인트 없음"}${d?.target.demo ? " · 합성 데모" : ""}</span>
    ${d ? inline("diagnose", "병목 진단 →") : inline("register", "엔드포인트 등록 →")}</div>${trialPanel()}`;
}

function attentionPanel() {
  const items = state.rows.map(({target, latest}) => {
    const issues = latest.issues || [];
    const queue = latest.waiting;
    const reason = latest.status !== "online" ? (latest.status ? "모델 목록 조회 실패" : "수집 전")
      : issues.length ? `메트릭 수집 실패 ${issues.length}건` : queue > 0 ? `대기 요청 ${fmt(queue)}건` : "";
    const priority = latest.status !== "online" ? 0 : issues.length ? 1 : 2;
    return {target, reason, priority, queue};
  }).filter(item => item.reason).sort((a,b) => a.priority - b.priority || (b.queue || 0) - (a.queue || 0));
  return `<section class="panel attention">${moduleHead("오류 및 대기 요청", `<small>${items.length}개</small>`)}
    ${items.map(({target, reason}) =>
      `<button class="attention-row" data-inspect="${esc(target.id)}"><span class="stack"><strong>${esc(target.name)}</strong><small>${esc(reason)}${target.demo ? " · 합성 데모" : ""}</small></span><span>상세 →</span></button>`
    ).join("") || empty("현재 연결·수집 오류나 대기 요청이 없습니다.")}</section>`;
}
function detailPanel() {
  const d = state.detail;
  if (!d) return "";
  const s = d.latest;
  return (
    '<section class="panel">' +
    moduleHead(esc(d.target.name), pill(s.status)) +
    row("Base URL", d.target.base) +
    row("최근 수집", when(s.at)) +
    row(
      "호스트 수집기",
      [d.target.node && "Node Exporter", d.target.gpu && "DCGM"]
        .filter(Boolean)
        .join(" · ") || "미등록",
    ) +
    '<div class="actions">' +
    inline("refresh", "지금 수집") +
    inline("remove", "등록 해제") +
    "</div></section>"
  );
}
function gatewayPanel() {
  const d = state.detail;
  if (!d) return "";
  return (
    '<section class="panel">' +
    moduleHead("모델별 출력 정책") +
    (Object.entries(d.policies)
      .map(([m, c]) => row(esc(m), "출력 한도 " + c))
      .join("") || empty("설정된 출력 한도가 없습니다.")) +
    (d.changes.length
      ? "<h3>최근 변경</h3>" +
        d.changes
          .slice(0, 5)
          .map((c) =>
            row(
              esc(c.model),
              when(c.at) +
                " · " +
                (c.cap == null ? "한도 해제" : c.cap + " tokens"),
            ),
          )
          .join("")
      : "") +
    "</section>"
  );
}
function render() {
  document.body.dataset.view = state.view;
  $("#dashboardTarget")?.remove();
  const group = sectionMenu(state.view);
  $("#demo").hidden = !["overview","fleet"].includes(state.view) || state.rows.some((r) => r.target.demo) || (state.loaded && !state.rows.length && state.view === "overview");
  $("#add").hidden = !["fleet","overview"].includes(state.view) || (state.loaded && !state.rows.length && state.view === "overview");
  $("#heading").textContent = group.label;
  $("#description").textContent = "";
  document.title = group.label + " · " + (group.pages.find(([id])=>id===state.view)?.[1] || views[state.view]) + " · Inference-Optimizer";
  const wiki = state.view === "wiki";
  $("#clock").hidden = wiki;
  if (wiki) {
    scope();
    $("#demo").hidden = $("#add").hidden = true;
    return;
  }
  const inventory = `<section class="panel">${moduleHead("Endpoints", state.view === "overview" ? inline("fleet", "관리 →") : "")}${list()}</section>`;
  const setup = `<section class="setup"><div><h2>추론 서버 또는 모델 API 연결</h2>
    <button class="light" data-op="register">엔드포인트 등록 →</button></div>
    <div class="setup-demo"><h3>CPU 데모</h3><p>A100 지표는 합성 데이터입니다. 설정 비교는 CPU에서 실행합니다.</p>
    <button class="inline" data-op="demo">데모 연결 →</button></div></section>`;
  const modelPanel = `<section class="panel">${moduleHead("서빙 모델")}${models()}</section>`;
  const context = state.rows.length
    ? `<label class="target-picker">Endpoint<select id="targetPicker">${state.rows
        .map(
          ({ target }) =>
            `<option value="${esc(target.id)}"${target.id === state.selected ? " selected" : ""}>${esc(target.name)}${target.demo ? " · 데모" : ""}</option>`,
        )
        .join("")}</select></label>`
    : "";
  if (state.view === "overview" && state.detail) {
    $("#add").insertAdjacentHTML("beforebegin", `<div id="dashboardTarget">${context}</div>`);
  }
  const body = {
    services: () => serviceMap.view(),
    requests: () => state.detail ? context + workspace.requestPanel("overview", state.detail) : setup,
    diagnostics: () => state.detail ? context + servingOptimization.diagnostics(state.detail) : setup,
    optimization: () => state.detail ? context + servingOptimization.recommendations(state.detail) : setup,
    health: () => state.detail ? context + `<div class="overview-lead"><section class="panel scope-metrics">${moduleHead("서빙 현황")}${cards()}</section></div><div class="grid"><div>${modelPanel}</div><div>${telemetry()}${attentionPanel()}</div></div>${resourceHistory.view(state.detail)}` : setup,
    notes: () => workspace.activity(context, true),
    "access-settings": () => workspace.accessSettings(),
    pipeline: () => workspace.pipeline(context),
    "legacy-lab": () => context + workflow(),
    activity: () => workspace.activity(context),
    reports: () => studyReport.view("reports") + '<details class="panel"><summary>Endpoint별 운영 진단 및 비교 기록</summary>' + workspace.reports(context) + "</details>",
    "embedding-report": () => studyReport.view("embedding-report") + embeddingReport.view(),
    "llm-report": () => studyReport.view("llm-report") + llmReport.view(),
    integrations: () => workspace.integrations(),
    settings: () => workspace.settings(),
    overview: () =>
      state.detail
        ? `${fleetDashboard.view()}${servingOptimization.overview(state.detail)}${workspace.dashboard(state.detail)}<div class="grid"><div>${attentionPanel()}</div><div>${inventory}</div></div>`
        : setup,
    fleet: () =>
      `<div class="grid inventory"><div>${inventory}</div><div>${detailPanel()}${state.detail ? telemetry() : ""}</div></div>${state.detail ? resourceHistory.view(state.detail) : ""}`,
    models: () =>
      modelBoard.view(context, trialPanel() + gatewayPanel()),
    opt: () => state.detail ? context + servingOptimization.experiments(state.detail) + trialPanel() : setup,
    mcp: () => `<div class="grid"><section class="panel">${moduleHead("연결 방식")}
      <h3>Streamable HTTP</h3><pre>${esc(location.origin)}/mcp</pre>
      <h3>로컬 stdio</h3><pre>python -m console.mcp_tools</pre>
      <p class="sub">원격 클라이언트에서 연결하려면 접근 가능한 HTTPS 주소와 조직 인증 설정이 필요합니다.</p></section>
      <section class="panel">${moduleHead("사용 가능한 도구")}
      ${[
        ["list_targets", "등록 엔드포인트 조회"],
        ["inspect_target", "모델과 리소스 조회"],
        ["diagnose_target", "병목 진단"],
        ["plan_optimization", "비교 계획 조회"],
      ]
        .map(
          ([name, desc]) =>
            `<div class="modelrow"><div class="stack"><b>${name}</b><small>${desc}</small></div></div>`,
        )
        .join("")}</section></div>`,
  };
  const expanded = $("#planPreview")?.dataset.recipe === state.recipe && $("#planPreview details")?.open;
  $("#body").innerHTML = state.loaded
    ? body[state.view]()
    : empty("워크스페이스를 불러오는 중입니다.");
  updatePreview(expanded);
  if(state.view === "services") serviceExamples.load();
  if(["reports","embedding-report","llm-report"].includes(state.view)) studyReport.hydrate();
  if(state.view === "reports") workspace.hydrateReport();
  if(state.view === "embedding-report") embeddingReport.hydrate();
  if(state.view === "llm-report") llmReport.hydrate();
  requestReview.hydrate();
  requestAnimationFrame(draw);
  scope();
}
function scope() {
  const select = $("#chatTarget"),
    m = $("#chatModel");
  select.innerHTML = state.rows
    .map(
      (r) =>
        '<option value="' +
        esc(r.target.id) +
        '">' +
        esc(r.target.name) +
        "</option>",
    )
    .join("");
  select.value = state.selected;
  m.innerHTML = (state.detail?.latest.models || [])
    .map((v) => "<option>" + esc(v) + "</option>")
    .join("");
  m.value = state.model;
  chatRender();
}
const threadKey = () => JSON.stringify([state.selected, state.model]);
function chatRender() {
  const key = threadKey(),
    msgs = state.threads.get(key) || [];
  const thread = $("#thread");
  const nearEnd = thread.scrollHeight-thread.scrollTop-thread.clientHeight < 50;
  $("#chatMode").textContent = state.agent ? "운영 모델 · "+state.agent : "관측 데이터 기반 진단";
  $("#thread").innerHTML =
    msgs
      .map(
        (m, i) =>
          '<div class="msg ' +
          m.role +
          '">' +
          esc(m.content) +
          (m.plan
            ? '<button class="quiet" data-plan="' +
              esc(m.plan) +
              '">비교 계획 보기</button>'
            : "") +
          (m.plan && state.detail?.runner && !m.job
            ? '<button class="primary" data-run="' +
              i +
              '">' +
              (state.detail.runner === "fixture"
                ? "CPU 비교 실행"
                : "전용 GPU에 두 설정 적용·비교") +
              "</button>"
            : "") +
          (m.proposal && !m.applied
            ? '<button class="primary" data-apply="' +
              i +
              '">' +
              (m.proposal.cap == null
                ? "출력 한도 해제"
                : "출력 한도 " + m.proposal.cap + " 적용") +
              "</button>"
            : "") +
          "</div>",
      )
      .join("") ||
    `<div class="chat-welcome"><span class="chat-mark">${workspaceIcon()}</span><h3>${state.selected?esc(state.detail?.target.name || "엔드포인트 진단"):"연결된 엔드포인트가 없습니다."}</h3>
      ${state.selected?"":'<a href="#integrations" id="chatConnect">연동 열기 →</a>'}</div>`;
  $("#chips").innerHTML = state.selected
    ? ["병목 진단", "GPU 사양", "출력 한도 512 적용"]
        .map(x => '<button data-ask="' + x + '">' + x + '</button>').join("")
    : "";
  $("#ask button").disabled = !state.selected || state.busy.has(key);
  $("#question").disabled = !state.selected;
  if (nearEnd || state.busy.has(key)) thread.scrollTop = thread.scrollHeight;
}
const workspaceIcon = () => '<i class="ui-icon" style="--glyph:url(./static/assets/icons/messages-square.svg)" aria-hidden="true"></i>';
function closeChat() {
  $("#chat").hidden = true;
  $("#launcher").setAttribute("aria-expanded", "false");
  $("#launcher").focus();
}
function openChat() {
  $("#chat").hidden = false;
  $("#launcher").setAttribute("aria-expanded", "true");
  chatRender();
  if ($("#question").disabled) $("#closeChat").focus(); else $("#question").focus();
}
async function ask(text) {
  const key = threadKey();
  if (!state.selected || state.busy.has(key)) return;
  openChat();
  const msgs = state.threads.get(key) || [];
  const history = msgs
    .slice(-8)
    .map(({ role, content }) => ({ role, content: content.slice(0, 6000) }));
  msgs.push({ role: "user", content: text });
  state.threads.set(key, msgs);
  state.busy.add(key);
  chatRender();
  try {
    const r = await api("/api/chat", "POST", {
      target: state.selected,
      model: state.model || null,
      text,
      history,
    });
    msgs.push({
      role: "assistant",
      content: [r.notice, r.message, ...r.evidence].filter(Boolean).join("\n"),
      plan: r.recipe,
      proposal: r.proposal,
    });
  } catch (e) {
    msgs.push({ role: "assistant", content: e.message });
  } finally {
    state.busy.delete(key);
    chatRender();
  }
}
async function selectTarget(id, model = "") {
  state.selected = id;
  state.model = model;
  await sync();
}
function showInfo(title, markup) {
  $("#infoTitle").textContent = title;
  $("#infoBody").innerHTML = markup;
  if (!$("#info").open) $("#info").showModal();
}
document.addEventListener("click", async (e) => {
  if (e.target.closest("#chatConnect")) closeChat();
  const b = e.target.closest("button");
  if (!b) return;
  const d = b.dataset;
  try {
    if (d.close !== undefined) {
      b.closest("dialog").close();
      return;
    }
    if (d.nav) {
      location.hash = d.nav;
      return;
    }
    if (d.signal && Object.hasOwn(signals, d.signal)) {
      state.signal = d.signal;
      render();
      document.querySelector('[data-signal="' + d.signal + '"]').focus();
      return;
    }
    if (d.inspect) {
      error(null);
      await selectTarget(d.inspect);
      location.hash = "fleet";
      return;
    }
    if (d.rehearse) {
      if (state.startingRehearsal || state.detail?.runner !== "fixture" ||
          state.selected !== d.trialTarget) return;
      state.startingRehearsal = true;
      b.disabled = true;
      try {
        await api(`/api/targets/${d.trialTarget}/trials`, "POST", {
          model: d.trialModel, recipe: d.rehearse,
        });
      } finally {
        state.startingRehearsal = false;
      }
      await sync();
      return;
    }
    if (d.result) {
      const trial = state.detail.trials.find(t => t.id === d.result);
      const result = await api(`/api/targets/${state.selected}/trials/${d.result}/decision.json`);
      const [metric, unit] = metricNames[result.metric] || [result.metric, ""];
      const rows = result.repetitions || [];
      showInfo(planTitle(result.recipe), `<p class="result-intro">${esc(trial.mode === "live" ? "GPU 실측" : "CPU 리허설")} · ${esc(verdicts[result.verdict] || result.verdict)} · ${rows.length}회 비교</p>
        <h3>${esc(metric)} (${esc(unit)})</h3>
        <div class="table-wrap"><table><thead><tr><th>반복</th><th>기준</th><th>후보</th><th>개선율</th><th>QA 쌍</th></tr></thead><tbody>
        ${rows.map((r,i) => `<tr><th>${i+1}</th><td>${fmt(r.before)}</td><td>${fmt(r.after)}</td><td>${fmt(r.improvement_pct, "%")}</td><td>${fmt(r.paired_questions)}</td></tr>`).join("")}</tbody></table></div>
        ${rows.map((r,i) => row(`${i+1}회 판정 근거`, (r.reasons?.length ? r.reasons : [r.outcome]).map(key => decisionReasons[key] || key).join(" · "))).join("")}`);
      return;
    }
    if (d.target) {
      await selectTarget(d.target);
      return;
    }
    if (d.owner) {
      await selectTarget(d.owner, d.model);
      openChat();
      await ask("이 모델의 병목을 진단해줘");
      return;
    }
    if (d.ask) {
      await ask(d.ask);
      return;
    }
    if (d.file) {
      const r = await fetch(
        "/api/targets/" + state.selected + "/trials/" + d.job + "/" + d.file,
        {
          headers: operatorMode && sessionStorage.getItem("inference-optimizer.token")
            ? { Authorization: "Bearer " + sessionStorage.getItem("inference-optimizer.token") }
            : {},
        },
      );
      if (!r.ok) throw Error("아직 결과 파일을 읽을 수 없습니다.");
      const url = URL.createObjectURL(await r.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = d.file;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      return;
    }
    if (d.run !== undefined) {
      const m = state.threads.get(threadKey())[Number(d.run)];
      b.disabled = true;
      const id = state.selected;
      const job = await api("/api/targets/" + id + "/trials", "POST", {
        model: state.model,
        recipe: m.plan,
      });
      m.job = job.id;
      m.content +=
        "\n비교 실행을 시작했습니다. 완료된 결과는 성능 리포트에 저장됩니다.";
      location.hash = "opt";
      await sync();
      return;
    }
    if (d.apply !== undefined) {
      const m = state.threads.get(threadKey())[Number(d.apply)];
      b.disabled = true;
      await api(
        "/api/targets/" + state.selected + "/policy",
        "PUT",
        m.proposal,
      );
      m.applied = true;
      m.content += "\n게이트웨이 정책을 적용했습니다.";
      await sync();
      return;
    }
    if (d.recipe) {
      state.recipe = d.recipe;
      render();
      document.querySelector('button[data-recipe="' + d.recipe + '"]')?.focus();
      return;
    }
    if (d.plan) {
      const p = await loadPlan(d.plan);
      showInfo(
        planTitle(d.plan),
        planPreview(d.plan, p, state.detail?.fixture_load),
      );
      return;
    }
    if (d.op === "diagnose") {
      await ask("병목 진단");
      return;
    }
    if (d.op === "fleet") {
      location.hash = "fleet";
      return;
    }
    if (d.op === "refresh") {
      b.disabled = true;
      await api("/api/targets/" + state.selected + "/refresh", "POST");
      await sync();
      return;
    }
    if (
      d.op === "remove" &&
      confirm("이 엔드포인트와 콘솔에 저장된 관측 이력·게이트웨이 정책을 삭제할까요?")
    ) {
      await api("/api/targets/" + state.selected, "DELETE");
      await sync();
      return;
    }
    if (b.id === "demo" || d.op === "demo") {
      b.disabled = true;
      const r = await api("/api/demo", "POST");
      await selectTarget(r.target.id);
      return;
    }
    if (b.id === "launcher" || b.id === "closeChat") {
      if ($("#chat").hidden) openChat();
      else {
        closeChat();
      }
      return;
    }
    if (b.id === "add" || d.op === "register") $("#register").showModal();
    if (b.id === "token") $("#access").showModal();
  } catch (e) {
    error(e);
  } finally {
    if (b.isConnected) b.disabled = false;
  }
});
$("#chatTarget").onchange = (e) => selectTarget(e.target.value).catch(error);
$("#chatModel").onchange = (e) => {
  state.model = e.target.value;
  chatRender();
};
$("#ask").onsubmit = (e) => {
  e.preventDefault();
  const t = $("#question").value.trim();
  if (t) {
    $("#question").value = "";
    ask(t);
  }
};
if (operatorMode) $("#authform").onsubmit = async (e) => {
  e.preventDefault();
  sessionStorage.setItem("inference-optimizer.token", $("#authvalue").value);
  $("#authvalue").value = "";
  $("#access").close();
  try {
    if (state.view === "wiki") studyWiki.open(location.hash.slice(6));
    await sync();
  } catch (x) {
    error(x);
  }
};
$("#regform").elements.kind.onchange = (e) => {
  $("#exporters").hidden = e.target.value === "api";
};
$("#regform").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target;
  f.querySelector("[type=submit]").disabled = true;
  $("#regerr").textContent = "";
  try {
    const data = Object.fromEntries(new FormData(f));
    data.auto_exporters = f.elements.auto_exporters.checked;
    if (data.kind === "api") {
      data.gpu = "";
      data.node = "";
    }
    const d = await api("/api/targets", "POST", data);
    $("#register").close();
    f.reset();
    $("#exporters").hidden = false;
    await selectTarget(d.target.id);
  } catch (x) {
    $("#regerr").textContent = x.message;
  } finally {
    f.querySelector("[type=submit]").disabled = false;
  }
};
document.addEventListener("change", (event) => {
  if (event.target.id === "configRecipe") {state.recipe=event.target.value;render();$("#configRecipe")?.focus();}
  if (event.target.id === "targetPicker")
    selectTarget(event.target.value).catch(error);
});
function navigate() {
  error(null);
  const hash = location.hash.slice(1) || workspace.pref("home") || "overview";
  const view = hash.startsWith("wiki/") ? "wiki" : hash;
  state.view = Object.hasOwn(views, view) ? view : "overview";
  render();
  if (state.view === "wiki") studyWiki.open(hash.slice(5));
  if (!state.loaded) sync().catch(error);
}
window.addEventListener("hashchange", navigate);
window.addEventListener("resize", draw);
setupMenu();
navigate();
setInterval(() => {
  if (workspace.pref("refresh")==="off" || document.querySelector("dialog[open]") || document.hidden || state.view === "wiki" || (state.view === "models" && modelBoard.pauseRefresh())) return;
  if (!document.activeElement?.matches("select,textarea,input")) sync().catch(error);
}, 10000);

document.addEventListener("keydown", e => { if(e.key==="Escape" && !$("#chat").hidden && !document.querySelector("dialog[open]")) closeChat(); });
