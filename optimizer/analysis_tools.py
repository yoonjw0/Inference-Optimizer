"""Portable Markdown comparison and optional OTLP/HTTP trace replay."""
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen
from optimizer.bench import load_rows


def counter(path,name):
    if not path.exists():
        return None
    values = []
    for line in path.read_text().splitlines():
        m = re.match(r"^"+re.escape(name)+r"(?:\{[^}]*\})?\s+([-+\deE.]+)(?:\s|$)",line)
        if m:
            values.append(float(m.group(1)))
    return sum(values) if values else None


def delta(path,name):
    a,b = [counter(path/p,name) for p in ("before.prom","after.prom")]
    return b-a if None not in (a,b) and b>=a else None


def fmt(v):
    return "—" if v is None else f"{v:.2f}"


def case_report(comparison, title, hypothesis):
    lines = ["# "+title,"",hypothesis,"",
        f"비교 변수 {comparison['axis']}. 첫 실행 대비 P95 TTFT 상한 {comparison['ttft_factor']:.2f}배, QA 정답·인용 일치율 유지(최소 {comparison['min_quality']:.0%}), 오류 0건.","",
        "| 실행 | 설정 | FAQ 동시성 | QA 정답 | QA P95 TTFT (ms) | QA P95 E2E (ms) | 유효 FAQ/분 | prefix hit/query | 판정 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|"]
    notes = []
    turns = []
    for r in comparison["runs"]:
        p=Path(r["run"])
        s=json.loads((p/"summary.json").read_text())
        meta=json.loads((p/"manifest.json").read_text())
        if len(turns)==0 and not notes:
            lines.insert(2, f"실행 환경 · {meta['backend']} / {meta['model']} / {meta['device_label']}\n")
            if meta["backend"]=="fixture":
                lines.insert(3, "CPU 기능 리허설. 아래 시간과 FAQ 처리량은 모델 성능을 나타내지 않음.\n")
        hits=delta(p,"vllm:prefix_cache_hits_total")
        queries=delta(p,"vllm:prefix_cache_queries_total")
        rate=fmt(hits/queries) if hits is not None and queries else "—"
        decision={True:"통과",False:"미달",None:"판정 보류"}[r["passes"]]
        lines.append(f"| {p.name} | {r['profile']} | {r['faq_workers']} | {s['qa_correct']}/{s['qa_count']} | {fmt(r['p95_ttft_ms'])} | {fmt(s['qa_p95_e2e_ms'])} | {fmt(r['valid_faq_per_min'])} | {rate} | {decision} |")
        rows=load_rows(p/"requests.jsonl")
        exemplar=next((x for x in rows if not x["valid"]),max((x for x in rows if x["mode"]=="qa"),key=lambda x:x["e2e_ms"]))
        notes.append(f"- {p.name} · {exemplar['case_id']} · trace {exemplar['trace_id']} · 정답/인용 일치 {exemplar['valid']} · 오류 {exemplar['error'] or '없음'}")
        if r.get("reasons"):
            notes.append(f"  - 판정 근거 · {', '.join(r['reasons'])}")
        for t,val in s['qa_p50_ttft_by_turn'].items():
            turns.append(f"| {p.name} | {t} | {fmt(val)} |")
    best=comparison["best_in_this_set"]
    outcome=("제약을 통과한 최대 유효 FAQ/분 후보 · "+(str(best) if best else "선정 보류")) if comparison["axis"]=="load" else "동일 부하에서 개별 지표의 변화와 품질 제약 통과 여부를 비교."
    if turns:
        lines.extend(["","| 실행 | 턴 | TTFT 중앙값 (ms) |","|---|---:|---:|",*turns])
    lines.extend(["",outcome,
                  "","## 확인할 요청","",*notes,"","## 사례 기록","",
                  "- 바꾼 변수와 통제 조건 —","- 가설을 지지하거나 반박하는 엔진 카운터와 trace —",
                  "- 다른 반복에서도 같은 방향이었는지 —","- 적용할 부하 범위와 다음 가설 —",""])
    return "\n".join(lines)


def export_traces(path, url):
    rows=load_rows(Path(path)/"traces.jsonl")
    count=0
    for i in range(0,len(rows),250):
        body={"resourceSpans":[{"resource":{"attributes":[{"key":"service.name","value":{"stringValue":"inference-optimizer"}},
               {"key":"openinference.project.name","value":{"stringValue":"inference-optimizer"}}]},
               "scopeSpans":[{"scope":{"name":"inference-optimizer.agent"},"spans":rows[i:i+250]}]}]}
        request=Request(url,json.dumps(body).encode(),{"Content-Type":"application/json"})
        with urlopen(request,timeout=10) as response:
            raw=response.read()
            reply=json.loads(raw) if raw else {}
            if int(reply.get("partialSuccess",{}).get("rejectedSpans",0)):
                raise RuntimeError("Collector rejected spans: "+str(reply))
        count+=len(rows[i:i+250])
    return {"sent_spans":count}
