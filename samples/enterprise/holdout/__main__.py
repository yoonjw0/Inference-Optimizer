"""Replay a pinned, independent two-agent workload against two text models."""
import argparse
from collections import Counter
from contextlib import ExitStack, closing
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import urlopen
from uuid import uuid4

from optimizer.agent import Index
from .. import __main__ as workflow

HERE = Path(__file__).resolve().parent
PHOTOS = {
    "bay17.jpg": ("rocket.jpg", "c2dd0de7c538df8d111e479619b129464d0269d0ae5fd18ca91d33a7fdfea95c"),
    "yard04.png": ("camera.png", "b0793d2adda0fa6ae899c03989482bff9a42d3d5690fc7e3648f2795d730c23a"),
}
URL = "https://raw.githubusercontent.com/scikit-image/scikit-image/v0.24.0/skimage/data/"
CAPTION = "Describe visible objects and equipment. Do not infer any facts outside the photograph."


def prepare(folder, photo_dir):
    hashes = {}
    for name, (original, digest) in PHOTOS.items():
        if photo_dir:
            data = (photo_dir / original).read_bytes()
        else:
            with urlopen(URL + original, timeout=45) as response:
                data = response.read()
        if sha256(data).hexdigest() != digest:
            raise ValueError("Photo SHA-256 mismatch: " + original)
        (folder / name).write_bytes(data)
        hashes[name] = digest
    for doc in sorted((HERE / "documents").glob("*.md")):
        data = doc.read_bytes()
        (folder / doc.name).write_bytes(data)
        hashes[doc.name] = sha256(data).hexdigest()
    return hashes


def deployment_id(model):
    return model.get("deployment_id", model["name"] + "@" + model["revision"])


def replay(config, index, folder, case, version="holdout-v1"):
    stage = case.get("fault_stage")
    injected = False

    def transport(req, **kwargs):
        nonlocal injected
        message = json.loads(req.data)["messages"][0]["content"]
        call_stage = "describe_image" if isinstance(message, list) else "answer"
        if stage == call_stage:
            injected = True
            with HTTPError(req.full_url, 503, "holdout injected outage", {}, None) as failure:
                raise failure
        return urlopen(req, **kwargs)

    image = str(folder / case["image"]) if "image" in case else None
    request = (case["agent"], case["question"], case["query"], image)
    row = workflow.execute(config, index, request, None, CAPTION, opener=transport)
    row["case_id"] = case["id"]
    row["agent_version"] = case["agent"] + "@" + version
    row["steps"] = []
    for span in row["spans"]:
        if "model" in span:
            model = config["models"]["vision" if span["stage"] == "describe_image" else "text"]
            # Allow an operator-assigned deployment ID when aliases span multiple hosts.
            deployment = deployment_id(model)
            row["steps"].append({"step": span["stage"], "deployment_id": deployment})
    row["fault_injected"] = injected
    last = row["spans"][-1] if row["spans"] else {}
    if not stage and last.get("stage") == "answer" and not last.get("error"):
        row["answer_match"] = answer_matches(case, row)
        row["source_match"] = source_matches(case, row)
    if stage and injected and last["stage"] == stage and last.get("error") == "HTTPError" and "error" in row and "answer" not in row:
        status = "fault_contained"
    elif last.get("error") or stage or last.get("stage") != "answer":
        status = "incomplete"
    elif correct(case, row):
        status = "correct"
    else:
        status = "incorrect"
    row["status"] = status
    return row


def source_matches(case, row):
    expected = case["source"]
    actual = row.get("source")
    if "|" in expected and isinstance(actual, str):
        return sorted(part.strip() for part in actual.split("|")) == sorted(expected.split("|"))
    return actual == expected


def correct(case, row):
    return answer_matches(case, row) and source_matches(case, row)


def answer_matches(case, row):
    answer = row.get("answer")
    if "error" in row or not isinstance(answer, str):
        return False
    value = answer.strip().casefold().rstrip(".")
    value = re.sub(r"(?<=\d),(?=\d{3}\b)", "", value)
    allowed = {
        "17500 KRW": {"17500 krw", "krw 17500", "17500 won", "₩17500"},
        "camera": {"camera", "a camera"},
        "rocket": {"rocket", "a rocket"},
    }
    if "aliases" in case:
        return value in {a.casefold() for a in [case["answer"], *case["aliases"]]}
    return value in allowed.get(case["answer"], {case["answer"].casefold()})


def decision(summary, rows):
    """Export completed quality comparisons. Injected faults stay in the raw log."""
    pairs = []
    for pair in summary["pairs"]:
        if any(pair[arm]["status"] not in {"correct", "incorrect"} for arm in ("baseline", "candidate")):
            continue
        item = {"case_id": pair["case_id"]}
        for arm in ("baseline", "candidate"):
            row = rows[pair[arm]["trace_id"]]
            item[arm] = {key: row[key] for key in ("trace_id", "agent_version", "steps")}
            item[arm + "_pass"] = row["status"] == "correct"
        pairs.append(item)
    verdict, reason = {
        "quality_regression": ("reject", "기준 정답 중 후보의 정답·출처 불일치"),
        "hold": ("hold", "요청 미완료 또는 후보의 품질 기준 미달"),
        "passed_holdout": ("pass", "참여 업무의 후보 정답·출처 및 장애 처리 기준 충족"),
    }[summary["verdict"]]
    inputs = {"cases": summary["case_sha256"], "corpus": summary["corpus_sha256"], "caption": CAPTION}
    if "agent_definitions" in summary:
        inputs["agents"] = summary["agent_definitions"]
    return {
        "version": 1,
        "trial_pair_id": "shared-text-" + uuid4().hex,
        "workload_sha256": sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest(),
        "changed_variable": "shared_text_weights",
        "pairs": pairs, "verdict": verdict, "reason": reason, "evidence": "measured",
    }


def run(config, candidate, out, photo_dir=None, suite="original"):
    for model in [*config["models"].values(), candidate]:
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", model["revision"]):
            raise ValueError("Supply an immutable model revision")
    original = config["models"]["text"]
    if (original["checkpoint"], original["revision"]) == (candidate["checkpoint"], candidate["revision"]):
        raise ValueError("Candidate must identify different pinned weights")
    if original["base"].rstrip("/") == candidate["base"].rstrip("/") and original["name"] == candidate["name"]:
        raise ValueError("Both arms send requests to the same endpoint and model alias")
    if deployment_id(original) == deployment_id(candidate):
        raise ValueError("Distinct text deployments require distinct deployment_id values")
    arms = {"baseline": config, "candidate": {**config, "models": {**config["models"], "text": candidate}}}
    field = suite == "field-v2"
    office = suite == "office-v3"
    suite_dir = HERE / suite if (field or office) else HERE
    raw = (suite_dir / "cases.jsonl").read_bytes()
    cases = [json.loads(line) for line in raw.splitlines()]
    summary = {"axis": "model", "case_sha256": sha256(raw).hexdigest(), "pairs": [], "agents": {},
               "models": {a: {role: {k: m[k] for k in ("name", "checkpoint", "revision")} for role, m in c["models"].items()} for a, c in arms.items()}}
    by_trace = {}
    with ExitStack() as stack:
        temp = stack.enter_context(TemporaryDirectory())
        if office:
            folders = {r["agent"]: workflow.document_folder(config, r["agent"]) for r in cases}
            if any(not f.is_dir() for f in folders.values()):
                raise ValueError("Missing agent evidence directory")
            summary["corpus_sha256"] = {
                agent + "/" + p.name: sha256(p.read_bytes()).hexdigest()
                for agent, folder in folders.items() for p in sorted(folder.iterdir()) if p.is_file()
            }
            summary["agent_definitions"] = config["agents"]
            indexes = {f: stack.enter_context(closing(Index(f))) for f in set(folders.values())}

        elif field:
            folder = suite_dir / "inputs"
            summary["corpus_sha256"] = {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir())}
        else:
            folder = Path(temp)
            summary["corpus_sha256"] = prepare(folder, photo_dir)
        out.mkdir(exist_ok=False, parents=True)
        if not office:
            index = stack.enter_context(closing(Index(folder)))
        with (out / "requests.jsonl").open("x") as log:
            for n, case in enumerate(cases):
                if office:
                    folder = folders[case["agent"]]
                    index = indexes[folder]
                pair = {"case_id": case["id"], "agent": case["agent"]}
                for arm in (("baseline", "candidate") if n % 2 == 0 else ("candidate", "baseline")):
                    row = replay(arms[arm], index, folder, case, suite if field or office else "holdout-v1")
                    log.write(json.dumps({**row, "arm": arm}, ensure_ascii=False) + "\n")
                    log.flush()
                    by_trace[row["trace_id"]] = row
                    pair[arm] = {"trace_id": row["trace_id"], "status": row["status"]}
                pair["regression"] = pair["baseline"]["status"] == "correct" and pair["candidate"]["status"] == "incorrect"
                summary["pairs"].append(pair)
    for agent in sorted({c["agent"] for c in cases}):
        pairs = [p for p in summary["pairs"] if p["agent"] == agent]
        summary["agents"][agent] = {arm: dict(Counter(p[arm]["status"] for p in pairs)) for arm in arms}
    statuses = [p[a]["status"] for p in summary["pairs"] for a in arms]
    if any(p["regression"] for p in summary["pairs"]):
        verdict = "quality_regression"
    elif "incomplete" in statuses or any(p["candidate"]["status"] == "incorrect" for p in summary["pairs"]):
        verdict = "hold"
    else:
        verdict = "passed_holdout"
    summary["verdict"] = verdict
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (out / "decision.json").write_text(json.dumps(decision(summary, by_trace), indent=2, ensure_ascii=False) + "\n")
    return verdict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--candidate-text", type=Path, required=True)
    parser.add_argument("--photo-dir", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--suite", choices=["original", "field-v2", "office-v3"], default="original")
    args = parser.parse_args()
    config = args.config or (HERE / "office-v3/agents.json" if args.suite == "office-v3" else workflow.HERE / "config.json")
    verdict = run(json.loads(config.read_text()), json.loads(args.candidate_text.read_text()), args.out, args.photo_dir, args.suite)
    print(verdict)
    return {"passed_holdout": 0, "quality_regression": 1, "hold": 2}[verdict]


if __name__ == "__main__":
    raise SystemExit(main())
