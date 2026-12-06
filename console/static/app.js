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
const state = {
  view: "overview",
  rows: [],
  selected: "",
  detail: null,
  model: "",
  threads: new Map(),
  busy: new Set(),
  poll: 30,
  agent: null,
};
const views = {
  overview: ["서빙 관제", "OPERATIONS CONSOLE"],
  fleet: ["등록 대상", "TARGET INVENTORY"],
  models: ["모델 목록", "MODEL INVENTORY"],
  opt: ["최적화", "INFERENCE TUNING"],
  mcp: ["MCP 연결", "MODEL CONTEXT PROTOCOL"],
};
const fmt = (v, unit = "") =>
  v == null
    ? "—"
    : Number(v).toLocaleString("ko-KR", { maximumFractionDigits: 1 }) + unit;
const when = (t) =>
  t ? new Date(t * 1000).toLocaleTimeString("ko-KR", { hour12: false }) : "—";
function error(e) {
  $("#error").hidden = !e;
  $("#error").textContent = e?.message || "";
}
async function api(path, method = "GET", data) {
  const token = sessionStorage.getItem("inference-optimizer.token");
  const r = await fetch(path, {
    method,
    headers: {
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...(data ? { "Content-Type": "application/json" } : {}),
    },
    body: data ? JSON.stringify(data) : undefined,
  });
  if (r.status === 401 && !$("#access").open) $("#access").showModal();
  if (!r.ok) {
    const obj = await r.json().catch(() => ({}));
    throw Error(
      typeof obj.detail === "string"
        ? obj.detail
        : "입력값과 연결 상태를 확인하세요. HTTP " + r.status,
    );
  }
  return r.json();
}
let generation = 0;
async function sync() {
  const mine = ++generation,
    data = await api("/api/inventory");
  if (mine !== generation) return;
  state.rows = data.targets;
  state.poll = data.poll_seconds;
  state.agent = data.agent_model;
  if (!state.rows.some((r) => r.target.id === state.selected))
    state.selected = state.rows[0]?.target.id || "";
  const d = state.selected ? await api("/api/targets/" + state.selected) : null;
  if (mine !== generation) return;
  state.detail = d;
  if (!d?.latest.models?.includes(state.model))
    state.model = d?.latest.models?.[0] || "";
  $("#clock").textContent = "동기화 " + when(data.now);
  error(null);
  render();
}
const pill = (s) =>
  '<span class="pill ' +
  (s === "online" ? "" : "offline") +
  '">' +
  (s === "online" ? "● 연결" : "○ 미연결") +
  "</span>";
const moduleHead = (code, title, action = "") =>
  '<div class="panelhead"><div><div class="module">' +
  code +
  "</div><h2>" +
  title +
  "</h2></div>" +
  action +
  "</div>";
const empty = (msg) => '<div class="empty">' + msg + "</div>";
const inline = (op, label) =>
  '<button class="inline" data-op="' + op + '">' + label + "</button>";
function list() {
  if (!state.rows.length)
    return empty(
      "추론 서버나 모델 API를 등록하면 모델과 연결 상태가 여기에 표시됩니다.",
    );
  return state.rows
    .map(
      ({ target: t, latest: s }) =>
        '<button class="target ' +
        (t.id === state.selected ? "selected" : "") +
        '" data-target="' +
        esc(t.id) +
        '"><span class="cluster"><i class="tile">' +
        (t.kind === "api" ? "◇" : "▤") +
        "</i><span><b>" +
        esc(t.name) +
        "</b><small>" +
        esc(
          [
            t.demo ? "DEMO" : t.kind === "api" ? "API" : "HOST",
            s.framework || t.provider,
            s.models?.length + " models",
          ].join(" · "),
        ) +
        "</small></span></span>" +
        pill(s.status) +
        "</button>",
    )
    .join("");
}
function models(all = false) {
  const rows = all
    ? state.rows
    : state.rows.filter((r) => r.target.id === state.selected);
  return (
    rows
      .flatMap(({ target: t, latest: s }) =>
        (s.models || []).map(
          (m) =>
            '<div class="modelrow"><div class="stack"><b>' +
            esc(m) +
            '</b><small class="sub">' +
            esc(t.name) +
            (t.demo ? " · DEMO" : "") +
            '</small></div><button class="quiet" data-model="' +
            esc(m) +
            '" data-owner="' +
            esc(t.id) +
            '">진단</button></div>',
        ),
      )
      .join("") || empty("최근 수집된 모델이 없습니다.")
  );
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
      "등록 대상",
      total,
      "서버 " +
        state.rows.filter((r) => r.target.kind === "server").length +
        " · API " +
        state.rows.filter((r) => r.target.kind === "api").length,
    ],
    ["연결된 대상", online, "모델 목록 API 기준"],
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
    moduleHead(
      "TELEMETRY",
      "리소스 모니터링",
      "<small>" + esc(t?.name || "") + "</small>",
    ) +
    (t ? lines : empty("대상을 선택하면 수집된 리소스를 확인할 수 있습니다.")) +
    (s.issues?.length
      ? '<p class="micro warn">' + esc(s.issues.join(" / ")) + "</p>"
      : "") +
    "</section>"
  );
}
function trend() {
  const d = state.detail,
    history = d?.history || [];
  const gpu = history.some((v) => v.gpu_util != null);
  const label = gpu ? "GPU 사용률" : "모델 목록 응답 시간";
  const key = gpu ? "gpu_util" : "latency";
  const points = history.slice(-60);
  return (
    '<section class="panel">' +
    moduleHead(
      "SIGNAL HISTORY",
      label,
      "<small>" + fmt(d?.latest[key], gpu ? "%" : " ms") + "</small>",
    ) +
    '<div class="chartframe"><canvas id="chart" aria-label="' +
    label +
    ' 추이"></canvas>' +
    (points.length < 2
      ? '<div class="hint">' +
        (points.length ? "다음 수집부터 추이를 표시합니다." : "수집 대기 중") +
        "</div>"
      : "") +
    '</div><div class="chartfoot"><span>' +
    when(points[0]?.at) +
    "</span><span>" +
    when(points.at(-1)?.at) +
    "</span></div></section>"
  );
}
function draw() {
  const c = $("#chart");
  if (!c) return;
  const h = (state.detail?.history || []).slice(-60);
  const k = h.some((r) => r.gpu_util != null) ? "gpu_util" : "latency";
  const vals = h.filter((r) => r[k] != null).map((r) => r[k]);
  if (!vals.length) return;
  const w = c.clientWidth,
    hi = c.clientHeight,
    dpr = window.devicePixelRatio || 1;
  c.width = w * dpr;
  c.height = hi * dpr;
  const ctx = c.getContext("2d");
  ctx.scale(dpr, dpr);
  const top = k === "gpu_util" ? 100 : Math.max(1, ...vals) * 1.15;
  ctx.lineWidth = 2.5;
  ctx.strokeStyle = "#39775b";
  ctx.fillStyle = "#39775b";
  let last = false;
  ctx.beginPath();
  for (const [i, v] of h.entries()) {
    if (v[k] == null) {
      last = false;
      continue;
    }
    const x = 6 + ((w - 12) * i) / Math.max(1, h.length - 1),
      y = hi - 8 - ((hi - 16) * v[k]) / top;
    if (last) ctx.lineTo(x, y);
    else ctx.moveTo(x, y);
    last = true;
    if (h.length === 1) ctx.fillRect(x - 2, y - 2, 4, 4);
  }
  ctx.stroke();
}
function trialPanel() {
  const d = state.detail;
  if (!d) return "";
  return (
    '<section class="panel">' +
    moduleHead("AUTOBUILD", "설정 비교 이력") +
    (d.trials || [])
      .map(
        (r) =>
          '<div class="modelrow"><div class="stack"><b>' +
          esc(r.recipe) +
          "</b><small>" +
          esc(r.mode === "live" ? "GPU" : "CPU 리허설") +
          " · " +
          esc(r.verdict || r.status) +
          "</small></div><div>" +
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
      : empty("판정서와 통과한 GPU 구성은 비교가 끝나면 여기에 표시됩니다.")) +
    "</section>"
  );
}
function workflow() {
  const d = state.detail;
  return (
    '<section class="panel">' +
    moduleHead("진단", "대상별 진단") +
    (d
      ? "<p>" +
        esc(d.target.name) +
        "에서 수집된 지표와 모델을 기준으로 비교할 가설을 선택합니다.</p>" +
        inline("diagnose", "현재 대상 진단 ↗")
      : empty("먼저 대상 하나를 등록하세요.")) +
    "</section>" +
    '<section class="panel">' +
    moduleHead("EXPERIMENTS", "서빙 설정 비교") +
    '<p class="sub">비교 계획에는 고정된 기준·후보 모델과 엔진 인자가 들어 있습니다.</p>' +
    [
      "prefix-cache",
      "kv-precision",
      "ngram",
      "weight-precision",
      "attention-kernel",
    ]
      .map(
        (r) =>
          '<div class="modelrow"><b>' +
          r +
          '</b><button class="quiet" data-plan="' +
          r +
          '">계획 보기</button></div>',
      )
      .join("") +
    "</section>"
  );
}
function detailPanel() {
  const d = state.detail;
  if (!d) return "";
  const s = d.latest;
  return (
    '<section class="panel">' +
    moduleHead("CONNECTION", esc(d.target.name), pill(s.status)) +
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
    moduleHead("GATEWAY", "모델별 사용 현황") +
    (d.traffic
      .map((r) =>
        row(
          esc(r.model),
          r.requests +
            "건 · 오류 " +
            r.errors +
            " · 출력 " +
            r.tokens +
            " tokens",
        ),
      )
      .join("") || empty("게이트웨이를 경유한 요청이 아직 없습니다.")) +
    Object.entries(d.policies)
      .map(([m, c]) => row(esc(m), "출력 한도 " + c))
      .join("") +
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
  const [title, code] = views[state.view];
  $("#heading").textContent = $("#crumb").textContent = title;
  $("#eyebrow").textContent = code;
  document
    .querySelectorAll("[data-nav]")
    .forEach((b) => b.classList.toggle("active", b.dataset.nav === state.view));
  const fleet =
    '<section class="panel">' +
    moduleHead("FLEET INVENTORY", "등록 대상", inline("fleet", "전체 보기 ↗")) +
    list() +
    "</section>";
  const hero =
    '<div class="hero"><div><div class="module">Inference-Optimizer / FLEET</div><h2>' +
    (!state.rows.length
      ? "첫 추론 서버를 연결하세요"
      : state.rows.some((r) => r.latest.status !== "online")
        ? "연결 상태를 확인하세요"
        : "모델 목록이 정상 수집되고 있습니다") +
    "</h2><p>" +
    (state.rows.length
      ? "수집 주기 " +
        state.poll +
        "초 · " +
        (state.detail?.target.demo
          ? "선택한 대상은 합성 데모입니다."
          : "각 대상을 선택하면 모델과 리소스를 확인할 수 있습니다.")
      : "등록한 서버와 모델 API의 상태를 한곳에서 확인합니다.") +
    '</p></div></div>';
  const body = {
    overview: () =>
      hero +
      cards() +
      '<div class="grid"><div>' +
      fleet +
      telemetry() +
      "</div><div>" +
      trend() +
      '<section class="panel">' +
      moduleHead("MODEL ROSTER", "서빙 모델") +
      models() +
      "</section></div></div>",
    fleet: () =>
      '<div class="grid"><div>' +
      fleet +
      detailPanel() +
      "</div><div>" +
      telemetry() +
      trend() +
      "</div></div>",
    models: () =>
      '<section class="panel">' +
      moduleHead("MODEL ROSTER", "전체 모델") +
      models(true) +
      "</section>" +
      gatewayPanel(),
    opt: () => workflow() + trialPanel() + gatewayPanel(),
    mcp: () =>
      '<section class="panel">' +
      moduleHead("MCP INTERFACE", "도구 연결") +
      "<p>선택한 서버의 모델·리소스를 조회하고 최적화 가설의 실행 계획을 가져옵니다.</p>" +
      row("Streamable HTTP", location.origin + "/mcp") +
      row("로컬 stdio", "python -m console.mcp_tools") +
      '<p class="sub">ChatGPT·Claude 원격 연결은 접근 가능한 HTTPS 또는 지원 터널과 조직 인증 설정이 필요합니다. 설치 가이드에 클라이언트별 연결 예시가 있습니다.</p>' +
      ["list_targets", "inspect_target", "diagnose_target", "plan_optimization"]
        .map(
          (t) =>
            '<div class="modelrow"><b>' +
            t +
            '</b><span class="pill">READ</span></div>',
        )
        .join("") +
      "</section>",
  };
  $("#body").innerHTML = body[state.view]();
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
    '<div class="empty">' +
      (state.selected
        ? (state.agent
            ? "운영 모델 · " + esc(state.agent)
            : "수집값 기반 진단 모드") +
          "<br>현재 선택한 대상의 상태를 물어보세요."
        : "대상을 먼저 등록하거나 데모를 연결하세요.") +
      "</div>";
  $("#chips").innerHTML = state.selected
    ? ["병목 진단", "GPU 사양", "출력 한도 512 적용"]
        .map((x) => '<button data-ask="' + x + '">' + x + "</button>")
        .join("")
    : "";
  $("#ask button").disabled = !state.selected || state.busy.has(key);
  $("#question").disabled = !state.selected;
  $("#thread").scrollTop = $("#thread").scrollHeight;
}
function openChat() {
  $("#chat").hidden = false;
  $("#launcher").setAttribute("aria-expanded", "true");
  chatRender();
  $("#question").focus();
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
  const b = e.target.closest("button");
  if (!b) return;
  const d = b.dataset;
  try {
    if (d.close !== undefined) {
      b.closest("dialog").close();
      return;
    }
    if (d.nav) {
      state.view = d.nav;
      render();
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
          headers: sessionStorage.getItem("inference-optimizer.token")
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
        "\n비교를 시작했습니다. 최적화 화면에서 판정서를 확인할 수 있습니다.";
      state.view = "opt";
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
    if (d.plan) {
      const p = await api("/api/plans/" + d.plan);
      showInfo(
        d.plan,
        "<p>" +
          esc(p.hypothesis) +
          "</p>" +
          row("기준", p.baseline?.profile) +
          row("후보", p.candidate?.profile) +
          row("계획 대상 모델", p.candidate?.model) +
          '<p class="sub">준비한 GPU 호스트에서 실행하면 기준·후보를 기동해 비교합니다.</p><pre>' +
          esc(
            "python3 inference_optimizer.py tune " +
              d.plan +
              " --start --device GPU --repeats 2 --out runs/" +
              d.plan,
          ) +
          "</pre>",
      );
      return;
    }
    if (d.op === "diagnose") {
      await ask("병목 진단");
      return;
    }
    if (d.op === "fleet") {
      state.view = "fleet";
      render();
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
      confirm("이 대상과 콘솔에 저장된 관측 이력·게이트웨이 정책을 삭제할까요?")
    ) {
      await api("/api/targets/" + state.selected, "DELETE");
      await sync();
      return;
    }
    if (b.id === "demo") {
      b.disabled = true;
      const r = await api("/api/demo", "POST");
      await selectTarget(r.target.id);
      return;
    }
    if (b.id === "launcher" || b.id === "closeChat") {
      if ($("#chat").hidden) openChat();
      else {
        $("#chat").hidden = true;
        $("#launcher").setAttribute("aria-expanded", "false");
      }
      return;
    }
    if (b.id === "add") $("#register").showModal();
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
$("#authform").onsubmit = async (e) => {
  e.preventDefault();
  sessionStorage.setItem("inference-optimizer.token", $("#authvalue").value);
  $("#authvalue").value = "";
  $("#access").close();
  try {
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
window.addEventListener("resize", draw);
render();
sync().catch(error);
setInterval(() => {
  if (!document.hidden) sync().catch(error);
}, 10000);
