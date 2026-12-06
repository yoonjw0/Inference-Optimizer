"""Read request evidence for one completed comparison and repetition."""

from collections import Counter, defaultdict
import json
from statistics import median

from optimizer.bench import fingerprint


def records(path):
    if path.is_file():
        with path.open() as stream:
            for line in stream:
                if line.strip():
                    yield json.loads(line)


def review(folder, result, cases_dir):
    base = folder / "baseline"
    manifest_file = base / "manifest.json"
    manifest = json.loads(manifest_file.read_text()) if manifest_file.is_file() else {}
    scenario = manifest.get("scenario")
    questions = {}
    # An older run may omit original questions. Only use an identical input set.
    if scenario in {"qa", "prefix", "rotated", "vision", "unknown"}:
        inputs = [cases_dir / (scenario + ".jsonl"), cases_dir / "faq.jsonl"]
        if all(p.is_file() for p in inputs) and fingerprint(inputs) == manifest.get("cases_sha"):
            questions = {r["id"]: r["question"] for r in records(inputs[0])}
    baseline = [r for r in records(base / "requests.jsonl") if r.get("mode") == "qa"]
    slow = sorted((r for r in baseline if r.get("e2e_ms") is not None),
                  key=lambda r: r["e2e_ms"], reverse=True)[:5]
    regressions = result.get("regressions") or []
    before_by_id = {r["trace_id"]: r for r in baseline}
    after_ids = {r["after_trace"] for r in regressions}
    def identity(r):
        return r["case_id"], r.get("schedule_index")
    selected_keys = {identity(r) for r in slow}
    candidates = [r for r in records(folder / "candidate" / "requests.jsonl")
                  if r.get("mode") == "qa" and (identity(r) in selected_keys or r["trace_id"] in after_ids)]
    after_by_key = {identity(r): r for r in candidates}
    after_by_id = {r["trace_id"]: r for r in candidates}
    source_counts = Counter(tuple(r["sources"]) for r in baseline if r.get("sources"))
    slow_ids = {r["trace_id"] for r in slow}
    durations = defaultdict(dict)
    for span in records(base / "traces.jsonl"):
        trace, name = span.get("traceId"), span.get("name")
        if trace in slow_ids and name in {"retrieve", "build_prompt", "generate"}:
            elapsed = int(span["endTimeUnixNano"]) - int(span["startTimeUnixNano"])
            times = durations[trace]
            times[name] = times.get(name, 0) + elapsed / 1e6

    def response(r):
        if r is None:
            return None
        answer = r.get("answer") or {}
        return dict(trace=r["trace_id"], valid=r.get("valid"), answer=answer.get("answer"),
                    source=answer.get("source"), error=r.get("error"), e2e=r.get("e2e_ms"))

    def pair(case, before, after):
        question = (before or {}).get("question") or (after or {}).get("question") or questions.get(case)
        return dict(case=case, question=question, baseline=response(before), candidate=response(after))

    requests = []
    for r in slow:
        sources = tuple(r.get("sources") or ())
        # Retrieved files can repeat even when their token prefixes differ.
        comparable = [x for x in baseline if sources and tuple(x.get("sources") or ()) == sources
                      and (x.get("turn") or 0) > 1]
        measured = [x["ttft_ms"] for x in comparable if x.get("ttft_ms") is not None]
        item = pair(r["case_id"], r, after_by_key.get(identity(r)))
        requests.append(dict(**item, stages=durations[r["trace_id"]], ttft=r.get("ttft_ms"),
                             dispatch=r.get("dispatch_ms"), sources=list(sources),
                             same_sources=source_counts[sources], followups=len(comparable),
                             followup_ttft=median(measured) if measured else None,
                             prefix_candidate=scenario != "rotated" and source_counts[sources] >= 2
                             and len({x.get("turn") for x in baseline if tuple(x.get("sources") or ()) == sources
                                      and x.get("turn")}) >= 2 and bool(comparable)))
    drops = [pair(r["case_id"], before_by_id.get(r["before_trace"]), after_by_id.get(r["after_trace"]))
             for r in regressions]
    candidate_manifest = folder / "candidate" / "manifest.json"
    candidate_model = json.loads(candidate_manifest.read_text()).get("model") if candidate_manifest.is_file() else None
    return dict(scenario=scenario, baseline_model=manifest.get("model"), candidate_model=candidate_model, count=len(baseline), slow=requests, regressions=drops,
                regression_count=len(regressions) if "regressions" in result else None)
