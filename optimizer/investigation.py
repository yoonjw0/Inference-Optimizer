"""Evaluate a technique against a workload-specific hypothesis and paired QA evidence."""
import json
from pathlib import Path
from statistics import median

from optimizer.bench import compare, load_rows, pct, workload_digest

RECIPES = json.loads(Path(__file__).with_name("recipes.json").read_text())
METRICS = {
    "ttft": ("첫 응답 P95", "ms", "ttft_ms"),
    "followup_ttft": ("후속 턴 첫 응답 중앙값", "ms", "ttft_ms"),
    "tpot": ("출력 토큰당 시간 P95", "ms", "tpot_ms"),
    "e2e": ("요청 완료 P95", "ms", "e2e_ms"),
    "faq_goodput": ("유효 FAQ", "건/분", None),
}


def recipe_for(key):
    for recipe in RECIPES:
        if recipe["id"] == key:
            return recipe
    raise ValueError(f"Unknown recipe: {key}")


def request_pairs(folder):
    pairs = {}
    for row in load_rows(folder/"requests.jsonl"):
        if row["mode"] != "qa":
            continue
        key = row["case_id"], row.get("schedule_index")
        if key in pairs:
            raise ValueError("Repeated QA without distinct schedule indices. Replay both workloads.")
        pairs[key] = row
    return pairs


def metric_value(metric, rows, summary):
    if metric == "faq_goodput":
        return summary["valid_faq_per_minute"]
    field = METRICS[metric][2]
    selected = [r for r in rows if metric != "followup_ttft" or (r.get("turn") or 0) > 1]
    values = [r.get(field) for r in selected]
    if not values or any(v is None for v in values):
        return None
    return pct(values, .50 if metric == "followup_ttft" else .95)


def evaluate_pair(recipe, before, after, factor, min_quality):
    folders = [Path(before), Path(after)]
    meta = [json.loads((p/"manifest.json").read_text()) for p in folders]
    sums = [json.loads((p/"summary.json").read_text()) for p in folders]
    reference, candidate = meta
    guard = compare(folders, factor, recipe["axis"], min_quality)["runs"][1]
    profiles = [m["profile"] for m in meta]
    if "profiles" in recipe and profiles != recipe["profiles"]:
        raise ValueError(f"Expected profile order {recipe['profiles']}, got {profiles}")
    varying = {"profile":["profile"],"model":["model","revision"],"engine":["engine_label"],
               "hardware":["device_label","gpu"],"deployment":["profile","device_label","engine_label","gpu"]}
    if not any(reference[k] != candidate[k] for k in varying[recipe["axis"]]):
        raise ValueError(f"No recorded change on {recipe['axis']} axis")
    if recipe["metric"] == "faq_goodput" and not reference["faq_workers"]:
        raise ValueError("A goodput comparison needs positive FAQ concurrency in both runs")
    a,b = [request_pairs(p) for p in folders]
    if not a or a.keys() != b.keys() or len(a)!=reference["qa_count"]:
        raise ValueError("Mismatched or incomplete paired QA requests")
    regressions = [dict(case_id=key[0],position=key[1],before_trace=a[key]["trace_id"],after_trace=b[key]["trace_id"],
                        request_error=bool(b[key].get("error")))
                   for key in a if a[key]["valid"] and not b[key]["valid"]]
    metric = recipe["metric"]
    old,new = [metric_value(metric, rows.values(), summary) for rows,summary in zip((a,b),sums)]
    gain = None
    if old is not None and old > 0 and new is not None:
        gain = (new-old)/old*100 * (1 if metric=="faq_goodput" else -1)
    reasons = list(guard["reasons"])
    if regressions:
        reasons.append("paired_qa_regression")
    if gain is None:
        reasons.append("objective_unavailable")
    elif gain <= 0:
        reasons.append("objective_did_not_improve")
    # A measured request that lost its answer or citation remains evidence even
    # when latency instrumentation is incomplete. Fixtures only verify the path.
    quality_regression = any(not r["request_error"] for r in regressions)
    if quality_regression and reference["backend"] == "live":
        outcome = "rejected"
    elif guard["passes"] is None or gain is None:
        outcome = "inconclusive"
    elif reasons:
        outcome = "rejected"
    else:
        outcome = "improved"
    return dict(reference=str(before),candidate=str(after),outcome=outcome,reasons=reasons,
                measured_quality_regression=quality_regression and reference["backend"] == "live",
                before=old,after=new,improvement_pct=gain,paired_questions=len(a),regressions=regressions,
                ttft_margin_ms=guard["ttft_margin_ms"]), meta


def hardware_trial(folder, manifest):
    path = Path(folder) / "trial.json"
    if not path.exists():
        return None
    trial = json.loads(path.read_text())
    if not isinstance(trial, dict) or not isinstance(trial.get("device"), dict):
        raise ValueError(f"{path}: invalid hardware trial record")
    digest = workload_digest(manifest)
    if (not isinstance(trial.get("trial_pair_id"), str) or not trial["trial_pair_id"].strip()
            or trial.get("workload_sha256") != digest
            or trial.get("changed_variable") != "hardware"
            or trial.get("backend") != manifest["backend"]
            or trial["device"].get("name") != manifest["device_label"]):
        raise ValueError(f"{path}: hardware trial does not match the run manifest")
    return {"trial_pair_id": trial["trial_pair_id"], "workload_sha256": digest}


def investigate(recipe_id, pairs, factor=1.2, min_quality=.9):
    recipe = recipe_for(recipe_id)
    results = []
    signatures = None
    seen = set()
    hardware_records = []
    for before,after in pairs:
        paths = {Path(before).resolve(), Path(after).resolve()}
        if len(paths)!=2 or paths & seen:
            raise ValueError("Independent repetitions require distinct run directories")
        seen.update(paths)
        row,meta = evaluate_pair(recipe,before,after,factor,min_quality)
        if recipe["axis"] == "hardware":
            for folder, manifest in zip((before, after), meta):
                hardware_records.append(hardware_trial(folder, manifest))
        current=[{k:v for k,v in m.items() if k != "started_utc"} for m in meta]
        if signatures is not None and current != signatures:
            raise ValueError("Conditions changed between repetitions")
        signatures=current
        results.append(row)
    if not results:
        raise ValueError("At least one paired comparison is required")
    states={r["outcome"] for r in results}
    if any(row["measured_quality_regression"] for row in results):
        verdict="rejected"
    elif "inconclusive" in states:
        verdict="inconclusive"
    elif "rejected" in states:
        verdict="rejected"
    else:
        verdict="consistent_improvement" if len(results)>1 else "single_run_improvement"
    gains=[r["improvement_pct"] for r in results if r["improvement_pct"] is not None]
    evidence = {}
    if any(hardware_records):
        if not all(record == hardware_records[0] for record in hardware_records):
            raise ValueError("All hardware runs must share the same trial pair and workload")
        evidence = hardware_records[0]
    return dict(**evidence, recipe=recipe_id,hypothesis=recipe["hypothesis"],axis=recipe["axis"],metric=recipe["metric"],
                verdict=verdict,median_improvement_pct=median(gains) if gains and len(gains)==len(results) else None,
                ttft_factor=factor,min_quality=min_quality,repetitions=results,
                controls={k: value for k, value in signatures[0].items()
                          if value == signatures[1].get(k)
                          and k in ("backend", "model", "revision", "profile", "engine_label",
                                   "device_label", "cases_sha", "corpus_sha", "scenario", "qa_workers",
                                   "faq_workers", "qa_count", "qps", "warmup", "code_sha")},
                retest=retest_condition(verdict, results))


def retest_condition(verdict, results):
    reasons = {reason for row in results for reason in row["reasons"]}
    if "fixture_only" in reasons:
        return "동일 입력과 부하로 승인된 실측을 수행하고 품질·지연 표본을 다시 확인"
    if any(row["measured_quality_regression"] for row in results):
        return "회귀 문항의 답과 출처를 대조하고 후보 설정을 조정한 뒤 같은 전체 워크로드로 재검증"
    if "request_errors" in reasons:
        return "실패한 요청의 연결·서빙 오류를 확인하고 같은 워크로드를 다시 실행"
    if verdict == "inconclusive":
        return "누락된 기준·후보 측정값을 확보한 뒤 같은 조건으로 다시 비교"
    if verdict == "rejected":
        return "실패한 품질·지연 기준과 변경 설정을 확인한 뒤 같은 워크로드로 재검증"
    return "적용할 배포에서 같은 품질 기준과 대표 부하로 개선 재현 여부 확인"


def report(result):
    from optimizer.analysis_tools import fmt
    name,unit,_=METRICS[result["metric"]]
    lines=["# Inference-Optimizer · "+result["recipe"],"",result["hypothesis"],"",
           f"판정 **{result['verdict']}** · 목표 지표 **{name} ({unit})**","",
           "| 기준 → 후보 | 기준값 | 후보값 | 개선율 (%) | TTFT 여유 (ms) | 판정 근거 |",
           "|---|---:|---:|---:|---:|---|"]
    if "trial_pair_id" in result:
        lines[3:3] = [
            f"비교 ID · {result['trial_pair_id']}",
            f"워크로드 SHA-256 · {result['workload_sha256']}", "",
        ]
    for r in result["repetitions"]:
        why=", ".join(r["reasons"]) or "passed"
        lines.append(f"| {r['reference']} → {r['candidate']} | {fmt(r['before'])} | {fmt(r['after'])} | {fmt(r['improvement_pct'])} | {fmt(r['ttft_margin_ms'])} | {why} |")
    for r in result["repetitions"]:
        for drop in r["regressions"]:
            lines.append(f"\n- {drop['case_id']} · 기준 trace {drop['before_trace']} → 후보 trace {drop['after_trace']}")
    if result.get("controls"):
        lines.extend(["", "고정한 조건", ""])
        lines.extend(f"- {key} · {value}" for key, value in result["controls"].items())
    if result.get("retest"):
        lines.extend(["", "재검증 · " + result["retest"]])
    return "\n".join(lines)+"\n"
