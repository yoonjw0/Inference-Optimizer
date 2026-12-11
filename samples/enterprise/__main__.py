"""Two enterprise agents using shared text inference and an image-specific endpoint."""

import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from statistics import median
import time
from urllib.request import Request, urlopen
from uuid import uuid4

from optimizer.agent import Index, ROOT, image_part

HERE = Path(__file__).parent
ORIGINAL = "Identify the two main colors of the rectangular slots in this image. Only list the colors."
SPATIAL = "Describe the colors on the left and the colors on the right."
CASES = [
    (
        "policy-qa",
        "What is the lodging allowance (숙박한도) for TRV00 in won?",
        "TRV00V0",
        None,
        "80000",
        "TRV00V0.md",
    ),
    (
        "inspection",
        "List the two colors of the tray slots.",
        "tray",
        "tray.png",
        "colors",
        "tray.png",
    ),
    (
        "inspection",
        "Which colors of slots are visible in the same tray photograph?",
        "tray",
        "tray.png",
        "colors",
        "tray.png",
    ),
]


def document_folder(config, agent):
    path = config["agents"][agent].get("documents")
    return HERE / path if path else ROOT / "samples/benchmark/documents"


def invoke(model, messages, trace, stage, spans, *, opener=urlopen):
    begin = time.perf_counter()
    sid = uuid4().hex[:16]
    body = {
        "model": model["name"],
        "messages": messages,
        "max_tokens": 96,
        "temperature": 0,
        "stream": False,
    }
    headers = {
        "Content-Type": "application/json",
        "traceparent": f"00-{trace}-{sid}-01",
    }
    if model.get("key_env"):
        headers["Authorization"] = "Bearer " + os.environ[model["key_env"]]
    span = dict(
        trace_id=trace,
        span_id=sid,
        stage=stage,
        model=model["name"],
        checkpoint=model["checkpoint"],
        revision=model["revision"],
    )
    try:
        req = Request(
            model["base"].rstrip("/") + "/chat/completions",
            json.dumps(body).encode(),
            headers,
        )
        with opener(req, timeout=180) as response:
            result = json.load(response)
        span["usage"] = result.get("usage", {})
        span["served_model"] = result.get("model")
        output = result["choices"][0]["message"]["content"]
        if not isinstance(output, str) or not output.strip():
            raise ValueError("Empty model reply")
        return output.strip()
    except Exception as exc:
        span["error"] = type(exc).__name__
        raise
    finally:
        span["ms"] = round((time.perf_counter() - begin) * 1000, 2)
        spans.append(span)


def execute(config, index, case, cache, caption_prompt=SPATIAL, *, opener=urlopen):
    agent, question, query, image = case[:4]
    trace = uuid4().hex
    start = time.perf_counter()
    spans = []
    row = dict(agent=agent, question=question, trace_id=trace, spans=spans)
    models = config["models"]
    steps = config["agents"][agent]["steps"]
    try:
        if steps not in (
            ["retrieve", "text"],
            ["retrieve", "vision_if_image", "text"],
            ["retrieve", "vision", "text"],
        ):
            raise ValueError("Unsupported workflow")
        if not query.strip():
            raise ValueError("A retrieval query is required")
        t = time.perf_counter()
        ids = index.search(query)
        policy = config["agents"][agent].get("policy_document")
        if policy:
            if policy not in index.docs:
                raise ValueError("Configured policy document is missing")
            ids = [policy, *(item for item in ids if item != policy)][:3]
        spans.append(
            dict(
                stage="retrieve",
                trace_id=trace,
                sources=ids,
                ms=round((time.perf_counter() - t) * 1000, 2),
            )
        )
        facts = []
        for key in ids[:3]:
            document, picture = index.docs[key]
            if not picture:
                lines = [l for l in document.splitlines() if " = " in l]
                facts.append(f"[{key}] " + " ".join(lines or [document[:450]]))
        if "vision" in steps or ("vision_if_image" in steps and image):
            if not image:
                raise ValueError("Inspection requires an image")
            v = models["vision"]
            path = Path(image)
            if not path.is_absolute():
                path = document_folder(config, agent) / path
            image_sha = sha256(path.read_bytes()).hexdigest()
            cache_key = (v["base"], v["name"], v["revision"], image_sha, caption_prompt)
            if cache is not None and cache_key in cache:
                caption, source_trace = cache[cache_key]
                spans.append(
                    dict(
                        stage="reuse_caption",
                        trace_id=trace,
                        source_trace=source_trace,
                        image_sha=image_sha,
                    )
                )
            else:
                caption = invoke(
                    v,
                    [
                        {
                            "role": "user",
                            "content": [
                                image_part(path),
                                {"type": "text", "text": caption_prompt},
                            ],
                        }
                    ],
                    trace,
                    "describe_image",
                    spans,
                    opener=opener,
                )
                if cache is not None:
                    cache[cache_key] = (caption, trace)
            row["caption"] = caption
            facts = [f"[{path.name}] Visual observation: {caption}", *facts]
        prompt = (
            "Answer the question using only the supplied evidence. Copy the source filename exactly. "
            "Return only a JSON object with two string fields, answer and source. If the supplied evidence does not support the answer, return answer UNKNOWN and source an empty string. Never cite a file for an UNKNOWN answer.\n"
            + (config["agents"][agent].get("instruction", "") + "\n").lstrip("\n")
            + "\n".join(facts)
            + "\nQuestion: "
            + question
        )
        raw = invoke(
            models["text"],
            [{"role": "user", "content": prompt}],
            trace,
            "answer",
            spans,
            opener=opener,
        )
        row["raw"] = raw
        data = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip()))
        row.update(answer=data["answer"], source=data["source"])
    except Exception as exc:
        row["error"] = type(exc).__name__ + ": " + str(exc)
    row["e2e_ms"] = round((time.perf_counter() - start) * 1000, 2)
    return row


def grade(case, row):
    answer = str(row.get("answer", "")).lower().replace(",", "")
    match = (
        bool(re.search(r"(?<![\w.])80000(?:원)?(?![\w.])", answer))
        if case[4] == "80000"
        else "orange" in answer and bool(re.search(r"gr[ae]y", answer))
    )
    return bool(match and row.get("source") == case[5] and not row.get("error"))


def write_report(out, summary):
    before, after = summary["as_is"], summary["to_be"]
    prompt_trial = summary["change"] == "caption-prompt"
    title = "비전 지시문 변경" if prompt_trial else "동일 이미지의 판독 결과 재사용"
    next_trial = (
        "다른 사진에서도 좌우 색상을 올바르게 읽는지 확인."
        if prompt_trial else "서로 다른 사진의 비율을 바꿔 재사용률과 업무 지연을 다시 비교."
    )
    verdict = "샘플 기준 통과" if summary["verdict"] == "candidate_passed_sample" else "보류"
    lines = [
        f"# {title}", "", f"**{verdict}** · 출장 규정 및 설비 점검 Agent", "",
        "| 측정 항목 | AS-IS | TO-BE |", "|---|---:|---:|",
        f"| 정답·출처 일치 | {before['valid']}/{before['requests']} | {after['valid']}/{after['requests']} |",
        f"| 비전 호출 | {before['calls'].get('describe_image', 0)} | {after['calls'].get('describe_image', 0)} |",
        f"| 답변 모델 호출 | {before['calls'].get('answer', 0)} | {after['calls'].get('answer', 0)} |",
        f"| 업무 요청 중앙 지연 | {before['median_e2e_ms']} ms | {after['median_e2e_ms']} ms |",
        f"| 실행 오류 | {before['errors']} | {after['errors']} |", "",
        f"기준에서만 정답인 요청 쌍은 {len(summary['regressions'])}건.",
    ]
    for pair in summary["regressions"]:
        lines.append(f"- 기준 `{pair['before']}` → 후보 `{pair['after']}`")
    lines.extend(["", f"다음 검증 후보 · {next_trial}", "",
                  "[요청별 응답·근거](requests.jsonl) · [모델 revision·실험 조건](summary.json)"])
    (out / "report.md").write_text("\n".join(lines) + "\n")


def compare(config, index, out, change):
    out.mkdir(parents=True, exist_ok=False)
    groups = {"as_is": [], "to_be": []}
    # Warm both paths once before either measured arm. Each arm still gets a fresh application cache.
    for case in CASES[:2]:
        execute(config, index, case, None)
    prompts = {
        "as_is": ORIGINAL if change == "caption-prompt" else SPATIAL,
        "to_be": SPATIAL,
    }
    with (out / "requests.jsonl").open("x") as log:
        for repeat, order in enumerate((("as_is", "to_be"), ("to_be", "as_is")), 1):
            for mode in order:
                cache = {} if change == "caption-cache" and mode == "to_be" else None
                for number, case in enumerate(CASES, 1):
                    row = execute(config, index, case, cache, prompts[mode])
                    row.update(
                        mode=mode, repeat=repeat, case=number, valid=grade(case, row)
                    )
                    groups[mode].append(row)
                    log.write(json.dumps(row, ensure_ascii=False) + "\n")
                    log.flush()
    summary = {}
    for mode, rows in groups.items():
        calls = [s for r in rows for s in r["spans"] if "model" in s]
        summary[mode] = dict(
            requests=len(rows),
            valid=sum(r["valid"] for r in rows),
            calls=dict(Counter(s["stage"] for s in calls)),
            model_ms=round(sum(s["ms"] for s in calls), 1),
            median_e2e_ms=round(median(r["e2e_ms"] for r in rows), 1),
            image_ms=round(
                sum(s["ms"] for s in calls if s["stage"] == "describe_image"), 1
            ),
            errors=sum("error" in r for r in rows),
        )
    pairs = []
    for b, c in zip(groups["as_is"], groups["to_be"]):
        if b["valid"] and not c["valid"]:
            pairs.append({"before": b["trace_id"], "after": c["trace_id"]})
    improved = (
        summary["to_be"]["valid"] > summary["as_is"]["valid"]
        if change == "caption-prompt"
        else summary["to_be"]["calls"].get("describe_image", 0)
        < summary["as_is"]["calls"].get("describe_image", 0)
    )
    approved = improved and not pairs and all(r["valid"] for r in groups["to_be"])
    summary.update(
        verdict="candidate_passed_sample" if approved else "hold",
        regressions=pairs,
        change=change,
        prompts=prompts,
        warmup="one text and one image request before measurement",
        order=["as_is,to_be", "to_be,as_is"],
        workload_sha256=sha256(json.dumps(CASES).encode()).hexdigest(),
        image_sha256=sha256((ROOT / "samples/benchmark/documents/tray.png").read_bytes()).hexdigest(),
        models={
            k: {i: v[i] for i in ("checkpoint", "revision", "name")}
            for k, v in config["models"].items()
        },
    )
    (out / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n"
    )
    write_report(out, summary)
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", type=Path, default=HERE / "config.json")
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("ask")
    a.add_argument("agent")
    a.add_argument("question")
    a.add_argument("--query", required=True)
    a.add_argument("--image")
    b = sub.add_parser("compare")
    b.add_argument("--out", type=Path, required=True)
    b.add_argument(
        "--change", choices=["caption-prompt", "caption-cache"], default="caption-cache"
    )
    args = p.parse_args()
    config = json.loads(args.config.read_text())
    if args.command == "ask" and args.agent not in config["agents"]:
        p.error("Unknown agent")
    folder = document_folder(config, args.agent) if args.command == "ask" else ROOT / "samples/benchmark/documents"
    with closing(Index(folder)) as idx:
        if args.command == "ask":
            result = execute(
                config, idx, (args.agent, args.question, args.query, args.image), None
            )
        else:
            result = compare(config, idx, args.out, args.change)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int("error" in result)


if __name__ == "__main__":
    raise SystemExit(main())
