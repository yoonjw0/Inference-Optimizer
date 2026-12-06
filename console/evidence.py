"""Read the bundled CPU comparisons using their recorded decision and trace IDs."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples/enterprise"
RUNS = SAMPLES / "evidence"
REVIEWS = {
    "field-v2": (
        "공유 답변 모델 교체", RUNS / "field-v2/decision.json",
        "동일 문서·사진과 비전 배포를 유지하고 출장·설비 12문항 전체의 답과 출처를 재검증",
        "python3 -m samples.enterprise.holdout --suite field-v2 "
        "--config samples/enterprise/holdout/q4-config.json "
        "--candidate-text samples/enterprise/holdout/q2-text.json --out runs/field-v2-recheck",
    ),
    "caption-cache": (
        "사진 판독 캐시", ROOT / "contracts/v1/examples/pass.json",
        "같은 이미지·판독 지시문·모델 버전으로 두 업무의 정답·출처와 비전 호출 수를 재검증",
        "python3 -m samples.enterprise compare --change caption-cache --out runs/caption-cache-recheck",
    ),
}


def recorded_review(key):
    title, decision_file, retest, command = REVIEWS[key]
    decision = json.loads(decision_file.read_text())
    logs = (RUNS / key / "requests.jsonl").read_text().splitlines()
    by_trace = {r["trace_id"]: r for r in map(json.loads, logs)}
    cases = {}
    if key == "field-v2":
        path = SAMPLES / "holdout/field-v2/cases.jsonl"
        cases = {c["id"]: c for c in map(json.loads, path.read_text().splitlines())}

    pairs = []
    for pair in decision["pairs"]:
        case_id = pair["case_id"]
        item = {"case_id": case_id, "regression": pair["baseline_pass"] and not pair["candidate_pass"]}
        if case_id in cases:
            item["expected"] = {k: cases[case_id][k] for k in ("answer", "source")}
        for side in ("baseline", "candidate"):
            ref = pair[side]
            record = by_trace[ref["trace_id"]]
            item[side] = {**ref, "passed": pair[side + "_pass"],
                          **{k: record.get(k) for k in ("answer", "source", "question", "raw")}}
        pairs.append(item)
    return {**decision, "pairs": pairs, "title": title, "retest": retest, "replay_command": command}
