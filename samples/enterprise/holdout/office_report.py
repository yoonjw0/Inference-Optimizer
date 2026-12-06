"""Render the seven-agent regression run without starting inference servers."""
import argparse
import base64
from collections import defaultdict
from hashlib import sha256
from html import escape
import json
from pathlib import Path

from .__main__ import HERE
from ..__main__ import document_folder


def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def report(run):
    suite = HERE / "office-v3"
    summary = json.loads((run / "summary.json").read_text())
    config = {"agents": summary["agent_definitions"]}
    raw = {(r["case_id"], r["arm"]): r for r in read_rows(run / "requests.jsonl")}
    if sha256((suite / "cases.jsonl").read_bytes()).hexdigest() != summary["case_sha256"]:
        raise ValueError("Case revision differs from run")
    cases = defaultdict(list)
    for c in read_rows(suite / "cases.jsonl"):
        cases[c["agent"]].append(c)
    nav, panels = [], []
    for agent, spec in config["agents"].items():
        title = escape(spec["title"])
        scores = summary["agents"][agent]
        total = sum(not c.get("fault_stage") for c in cases[agent])
        score = " → ".join(f"{scores[arm].get('correct', 0)}/{total}" for arm in ("baseline", "candidate"))
        nav.append(f'<button data-id="{escape(agent)}">{title}<small>{score}</small></button>')
        folder = document_folder(config, agent)
        cards = []
        for p in sorted(folder.iterdir()):
            if p.suffix == ".jpg" and agent != "inspection" or p.suffix == ".md" and agent == "inspection":
                continue
            data = p.read_bytes()
            if sha256(data).hexdigest() != summary["corpus_sha256"][agent + "/" + p.name]:
                raise ValueError("Source revision differs from run")
            if p.suffix == ".jpg":
                photo = base64.b64encode(data).decode()
                content = f'<img alt="{escape(p.name)}" src="data:image/jpeg;base64,{photo}">'
            else:
                content = '<pre>' + escape(data.decode()) + '</pre>'
            cards.append(f'<article><b>{escape(p.name)}</b>{content}</article>')
        examples = []
        for case in cases[agent]:
            cols = []
            for arm, name in (("baseline","기존"),("candidate","후보")):
                r = raw[case["id"], arm]
                labels = {"fault_contained":"주입 장애 처리", "incomplete":"호출 미완료"}
                score_text = labels.get(r["status"])
                if not score_text:
                    score_text = " · ".join(k + (" ✓" if r.get(v) else " ✕") for k,v in (("답","answer_match"),("출처","source_match")))
                output = escape(str(r.get("answer") or r.get("error") or "—"))
                cols.append(f'<div><b>{name}　{score_text}</b><p>{output}</p><code>{escape(str(r.get("source") or "—"))}</code><small>{escape(r["trace_id"])}</small></div>')
            goal = "HTTP 503 · "+case["fault_stage"] if case.get("fault_stage") else case["answer"]+"　/　"+(case["source"] or "빈 출처")
            examples.append(f'<details><summary>{escape(case["label"])}　{escape(case["question"])}</summary><p>기대값　{escape(goal)}</p><section>{"".join(cols)}</section></details>')
        panels.append(f'<div data-panel="{escape(agent)}"><h2>{title}　<em>{score}</em></h2><div class="docs">{"".join(cards)}</div>{"".join(examples)}</div>')
    return TEMPLATE.replace("BUTTONS","".join(nav)).replace("PANELS","".join(panels))


TEMPLATE = """<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>업무별 모델 교체 검사</title><style>
*{box-sizing:border-box}body{margin:0;background:#f4f4f0;color:#192c31;font:16px/1.55 system-ui,sans-serif}main{max-width:1170px;margin:auto;padding:28px 22px}header{border-bottom:2px solid #263f44;padding-bottom:10px}h1{font-size:clamp(28px,4vw,42px);letter-spacing:-.055em;line-height:1.2;margin:22px 0 4px}p{margin:6px 0 12px}nav,.docs,section{display:grid;gap:8px}nav{grid-template-columns:repeat(auto-fit,minmax(125px,1fr));margin:18px 0}button{font:inherit;text-align:left;background:white;border:1px solid #bdc8c6;padding:12px;cursor:pointer}button[aria-pressed=true]{background:#214e50;color:white}small{display:block;opacity:.75;margin-top:5px;font-size:.8em;overflow-wrap:anywhere}h2{font-size:23px}em{font-size:16px;color:#527076;font-style:normal}.docs{grid-template-columns:repeat(auto-fit,minmax(205px,1fr))}article,details{background:white;border:1px solid #d4d9d5;padding:13px}article{border-top:3px solid #688885}pre{font:14px/1.55 system-ui,sans-serif;white-space:pre-wrap}img{width:100%;max-height:176px;object-fit:contain}details{margin-top:7px}summary{cursor:pointer;font-weight:600}section{grid-template-columns:1fr 1fr}section div{border-left:3px solid #78928a;padding:6px 12px;overflow-wrap:anywhere}section div+div{border-color:#bd917e}@media(max-width:600px){section{grid-template-columns:1fr}.docs{grid-template-columns:1fr}main{padding:16px}}
</style><main><header>Inference-Optimizer　/　업무별 회귀 검사</header><h1>공유 답변 모델 교체, 업무별 영향</h1><p>업무를 선택해 규정과 접수 기록, 같은 질문에 대한 두 모델의 답·출처 비교</p><nav>BUTTONS</nav>PANELS</main><script>
const buttons=document.querySelectorAll('button[data-id]');function select(id){for(const b of buttons)b.setAttribute('aria-pressed',b.dataset.id===id);for(const p of document.querySelectorAll('[data-panel]')){p.hidden=p.dataset.panel!==id;if(!p.hidden)p.querySelector('details').open=true;}}for(const b of buttons)b.onclick=()=>select(b.dataset.id);select('invoice-review');
</script></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(report(args.run))
