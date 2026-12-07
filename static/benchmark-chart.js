"use strict";

// Rows share one ordered x-axis. A null observation breaks its line.
class BenchmarkTrend extends HTMLElement {
  static markup(title, unit, series, rows) {
    return `<benchmark-trend aria-label="${esc(title)}" data-chart="${esc(JSON.stringify({title, unit, series, rows}))}"></benchmark-trend>`;
  }
  color(index) {
    return ["var(--plot-a)", "var(--plot-b)", "var(--plot-c)", "var(--plot-d)"][index] || `hsl(${(index*137.5)%360} 48% 48%)`;
  }
  connectedCallback() {
    this.chart = JSON.parse(this.dataset.chart);
    const {title, rows, series, unit} = this.chart;
    if (!rows.length) {
      this.textContent = "표시할 측정 기록이 없어요.";
      return;
    }
    this.visibleSeries = new Set(series.map((_, i) => i));
    this.index = rows.length - 1;
    this.innerHTML = `<div class="trend-legend">${series.map((s,i) => `<button type="button" aria-pressed="true" data-line="${i}"><i class="line-key key-${i%2}" style="background:${this.color(i)}"></i>${esc(s)}</button>`).join("")}</div>
      <div class="trend-frame"><output class="trend-tip" hidden></output><svg role="img" aria-label="${esc(title)}" class="trend-plot"></svg></div>
      <div class="trend-reader"><output aria-live="off"></output><input type="range" aria-label="그래프 지점 선택" min="0" max="${rows.length-1}" value="${this.index}"></div>
      <details class="trend-table"><summary>그래프 수치표</summary><div class="table-wrap"><table><caption>${esc(title)} · ${esc(unit)}</caption>
      <thead><tr><th scope="col">측정 지점</th>${series.map(s=>`<th scope="col">${esc(s)}</th>`).join("")}</tr></thead>
      <tbody>${rows.map(r=>`<tr><th scope="row">${esc(r.label)}</th>${r.values.map(n=>`<td>${fmt(n)}</td>`).join("")}</tr>`).join("")}</tbody></table></div></details>`;
    this.svg = this.querySelector("svg");
    this.range = this.querySelector("input");
    this.range.oninput = () => this.select(Number(this.range.value));
    this.querySelector(".trend-legend").onclick = e => {
      const b = e.target.closest("[data-line]");
      if (!b) return;
      const i = Number(b.dataset.line);
      if (this.visibleSeries.has(i)) this.visibleSeries.delete(i);
      else this.visibleSeries.add(i);
      b.setAttribute("aria-pressed", this.visibleSeries.has(i));
      this.draw();
    };
    this.svg.onpointermove = this.svg.onpointerdown = e => {
      const mouse = e.clientX - this.svg.getBoundingClientRect().left;
      const closest = this.positions.reduce((best,x,i) => Math.abs(x-mouse) < Math.abs(this.positions[best]-mouse) ? i : best, 0);
      this.select(closest);
      const tip=this.querySelector(".trend-tip");
      tip.textContent=this.querySelector(".trend-reader output").textContent;
      tip.hidden=false;
      tip.style.left=Math.max(0,Math.min(this.positions[closest],this.svg.clientWidth-tip.offsetWidth))+"px";
    };
    this.svg.onpointerleave=()=>{this.querySelector(".trend-tip").hidden=true;};
    this.resize = new ResizeObserver(() => this.draw());
    this.resize.observe(this.svg);
    this.draw();
  }
  disconnectedCallback() { this.resize?.disconnect(); }
  select(i) {
    if (this.index === i) return;
    this.index = i;
    this.draw();
  }
  draw() {
    const {rows, series, unit} = this.chart;
    const width = Math.max(220, this.svg.clientWidth), height = 205;
    const left = 44, right = width - 31, top = 14, bottom = height - 29;
    const values = rows.flatMap(r=>r.values.filter((n,i)=>this.visibleSeries.has(i) && Number.isFinite(n)));
    const peak = Math.max(1,...values);
    const step = 10 ** Math.floor(Math.log10(peak));
    const max = Math.ceil(peak / step) * step;
    const tickCount = max < 4 && Number.isInteger(max) ? max : 4;
    const start = rows[0].x, span = rows.at(-1).x - start;
    this.positions = rows.map(r=>span ? left+(r.x-start)/span*(right-left) : (right+left)/2);
    const y = n=>bottom-(bottom-top)*n/max;
    const plot = [];
    for(let i=0;i<=tickCount;i++) {
      const n = max*i/tickCount;
      plot.push(`<path class="trend-grid" d="M${left},${y(n)}H${right}"/><text x="${left-7}" y="${y(n)+4}" text-anchor="end">${fmt(n)}</text>`);
    }
    let lastLabel = -Infinity;
    rows.forEach((r,i)=>{
      const x = this.positions[i];
      if (i && i !== rows.length-1 && (x-lastLabel<76 || right-x<76)) return;
      plot.push(`<text x="${x}" y="${height-6}" text-anchor="middle">${esc(r.short || r.label)}</text>`);
      lastLabel=x;
    });
    plot.push(`<path class="trend-cursor" d="M${this.positions[this.index]},${top}V${bottom}"/>`);
    this.visibleSeries.forEach(i=>{
      let path = "", pen = "M";
      const marks = [];
      for (const [j,r] of rows.entries()) {
        const n = r.values[i];
        if (!Number.isFinite(n)) { pen="M"; continue; }
        const x = this.positions[j], h = y(n), size = j===this.index ? 4 : 2.4;
        path += `${pen}${x},${h} `; pen="L";
        marks.push(i%2 ? `<rect x="${x-size}" y="${h-size}" width="${2*size}" height="${2*size}"/>` : `<circle cx="${x}" cy="${h}" r="${size}"/>`);
      }
      plot.push(`<g class="series-${i%2}" style="color:${this.color(i)}"><path class="trend-line" d="${path}"/>${marks.join("")}</g>`);
    });
    this.svg.setAttribute("viewBox",`0 0 ${width} ${height}`);
    this.svg.innerHTML = plot.join("");
    const r=rows[this.index];
    const text = [r.label,...series.flatMap((name,i)=>this.visibleSeries.has(i)?[`${name} ${fmt(r.values[i], unit)}`]:[])].join(" · ");
    this.querySelector(".trend-reader output").textContent = text;
    this.range.value = this.index;
    this.range.setAttribute("aria-valuetext",text);
  }
}
customElements.define("benchmark-trend", BenchmarkTrend);
