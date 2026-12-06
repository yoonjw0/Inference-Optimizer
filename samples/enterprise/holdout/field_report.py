"""Build the field evaluation review from the frozen inputs and request log."""
import argparse
import base64
from collections import defaultdict
from html import escape
import json
from pathlib import Path


SUITE = Path(__file__).parent / "field-v2"


def render(run):
    cases = [json.loads(line) for line in (SUITE / "cases.jsonl").read_text().splitlines()]
    observations = defaultdict(dict)
    for line in (run / "requests.jsonl").read_text().splitlines():
        row = json.loads(line)
        observations[row["case_id"]][row["arm"]] = row
    verdict = json.loads((run / "decision.json").read_text())["verdict"]
    names = {"reject": "후보 교체 기각", "hold": "판정 보류", "pass": "평가셋 통과"}
    totals = []
    for agent, title in [("policy-qa", "출장"), ("inspection", "설비")]:
        ids = [c["id"] for c in cases if c["agent"] == agent and not c.get("fault_stage")]
        scores = [sum(observations[i][arm]["status"] == "correct" for i in ids) for arm in ("baseline", "candidate")]
        totals.append(f"{title} {scores[0]}/{len(ids)} → {scores[1]}/{len(ids)}")
    panels = []
    for case in cases:
        case_id = case["id"]
        group = case_id.split("-")[0]
        if group not in ("F17", "F29", "R41", "R58"):
            raise ValueError(case_id)
        columns = []
        for arm, label in [("baseline", "기존 · Q4_K_M"), ("candidate", "후보 · Q2_K")]:
            row = observations[case_id][arm]
            def fmt(key):
                return escape(str(row.get(key) or "—"))
            if case.get("fault_stage"):
                score = "장애 처리 통과" if row["status"] == "fault_contained" else "장애 처리 실패"
            elif row["status"] == "incomplete":
                score = "실행 미완료"
            else:
                score = " · ".join(title + (" ✓" if row[k] else " ✕") for title, k in
                                   [("답", "answer_match"), ("출처", "source_match")])
            columns.append(f'<div><small>{label}</small><p>{fmt("answer")}</p><code>{fmt("source")}</code><p><b>{score}</b></p></div>')
        detail = []
        for arm in ("baseline", "candidate"):
            row = observations[case_id][arm]
            detail.append(escape(json.dumps({k: row[k] for k in ("trace_id", "answer", "source", "caption", "raw", "error", "steps") if k in row}, ensure_ascii=False, indent=2)))
        expected = "지정 단계에서 503 처리" if case.get("fault_stage") else case["answer"] + " / " + (case["source"] or "빈 출처")
        panels.append(f'<article class="record" data-group="{group}"><h3>{escape(case["label"])}</h3><p>{escape(case["question"])}</p><p>기대값　<b>{escape(expected)}</b></p><section>{"".join(columns)}</section><details><summary>호출 순서와 원본 응답</summary><pre>{"<hr>".join(detail)}</pre></details></article>')
    sources = []
    for key, title, caption in [("F17", "착륙 다리", "회전날과 가느다란 지지대"), ("F29", "바퀴", "차체 아래의 바퀴"), ("R41", "Delta 출장 규정", "택시비 상한과 제출 기한"), ("R58", "Cedar 출장 규정", "택시비 상한과 제출 기한")]:
        if key.startswith("F"):
            data = base64.b64encode((SUITE / "inputs" / (key+".jpg")).read_bytes()).decode()
            content = f'<img alt="{caption}" src="data:image/jpeg;base64,{data}">'
        else:
            doc = (SUITE / "inputs" / (key+".md")).read_text().strip()
            content = '<pre>'+escape(doc)+'</pre>'
        sources.append(f'<button data-id="{key}" aria-pressed="false">{content}<strong>{title}</strong><small>{key} · 평가 문항 보기</small></button>')
    return TEMPLATE.replace("VERDICT", names[verdict]).replace("TOTALS", "　·　".join(totals)).replace("SOURCES", "".join(sources)).replace("RECORDS", "".join(panels))


TEMPLATE = """<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>업무 Agent 평가 · 근거별 비교</title>
<style>*{box-sizing:border-box}body{margin:0;background:#f5f4f0;color:#202b2d;font:16px/1.55 system-ui,sans-serif}main{max-width:1100px;margin:auto;padding:30px 24px}header{display:flex;justify-content:space-between;border-bottom:2px solid #283939;padding-bottom:10px}header b{color:#963725}h1{font-size:clamp(26px,4vw,41px);line-height:1.15;letter-spacing:-.055em;margin:22px 0 6px}p{margin:5px 0 10px}.sources{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:20px 0}button{font:inherit;cursor:pointer;text-align:left;background:white;color:inherit;border:1px solid #b8bfba;padding:0 0 10px;overflow:hidden}button[aria-pressed=true]{outline:3px solid #177261;outline-offset:-3px}img,button pre{width:100%;height:148px;object-fit:contain;background:#272822;display:block;margin:0}button pre{background:#ebe7d7;color:#32332c;font:13px/1.6 monospace;padding:12px;white-space:pre-wrap}strong,button small{display:block;padding:0 12px}strong{margin-top:8px}small{color:#4e605b}article{background:white;border-top:1px solid #b9bfbb;padding:14px 20px;margin:0 0 8px}h3{margin:0}section{display:grid;grid-template-columns:1fr 1fr;gap:18px}section div{border-left:3px solid #8aa99e;padding:4px 12px;overflow-wrap:anywhere}section div+div{border-color:#ba8068}details{margin-top:8px}summary{cursor:pointer;color:#44544e}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}code{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;background:#eee;padding:2px 4px}@media(max-width:680px){.sources{grid-template-columns:1fr 1fr}main{padding:16px 12px}img,button pre{height:130px}section{grid-template-columns:1fr}}</style>
<main><header><span>Inference-Optimizer　/　업무 Agent 평가</span><b>VERDICT</b></header><h1>공유 모델을 줄이면 어느 답이 깨질까?</h1><p><b>TOTALS</b>　|　근거를 선택해 실제 답변 비교</p><div class="sources">SOURCES</div>RECORDS</main><script>const buttons=document.querySelectorAll('button[data-id]');function select(id){buttons.forEach(b=>b.setAttribute('aria-pressed',b.dataset.id===id));document.querySelectorAll('.record').forEach(r=>r.hidden=r.dataset.group!==id)}buttons.forEach(b=>b.onclick=()=>select(b.dataset.id));select('F17')</script></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(render(args.run))
