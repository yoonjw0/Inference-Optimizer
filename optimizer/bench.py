"""Scheduled QA traffic with bounded background FAQ generation and per-request evidence."""
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
import hashlib
import json
import math
from pathlib import Path
import platform
import re
import subprocess
import shutil
import threading
import time
from urllib.parse import urlsplit, urlunsplit
from urllib.request import urlopen

from optimizer.agent import ROOT, Index, run_agent


def load_rows(path):
    return [json.loads(s) for s in Path(path).read_text().splitlines() if s.strip()]


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False)+"\n")


def workload_digest(manifest):
    inputs = {k: manifest[k] for k in (
        "scenario", "qps", "qa_workers", "faq_workers", "warmup", "cases_sha", "corpus_sha"
    )}
    inputs["count"] = manifest["qa_count"]
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


def fingerprint(paths):
    h = hashlib.sha256()
    for p in sorted(paths):
        h.update(p.name.encode()+b"\0"+p.read_bytes()+b"\0")
    return h.hexdigest()


def norm(s):
    return re.sub(r"[\s,。.!?]+","",str(s)).casefold()


def score(row, result):
    response = result["answer"]
    if result["error"] or not isinstance(response, Mapping):
        return False
    exact = norm(response.get("answer")) == norm(row["answer"])
    cited = response.get("source") == row["source"]
    if result["mode"] == "faq":
        q = response.get("question", "")
        return bool(exact and cited and isinstance(q,str) and row["field"] in q and
                    (not row.get("entity") or row["entity"].casefold() in q.casefold()) and len(q) >= 5)
    return exact and cited


def pct(seq, q):
    seq = sorted(v for v in seq if v is not None)
    return seq[max(0,math.ceil(q*len(seq))-1)] if seq else None


def endpoint(base, suffix):
    u = urlsplit(base)
    return urlunsplit((u.scheme,u.netloc,u.path.rstrip("/").removesuffix("/v1")+suffix,"",""))


def snapshot(base, suffix, out):
    try:
        with urlopen(endpoint(base,suffix),timeout=4) as r:
            out.write_bytes(r.read())
    except OSError as exc:
        out.with_suffix(out.suffix+".error").write_text(str(exc))


def gpu_info():
    try:
        return subprocess.check_output(["nvidia-smi","--query-gpu=name,uuid,memory.total,driver_version",
                                        "--format=csv,noheader"],text=True,timeout=5).strip()
    except (OSError, subprocess.SubprocessError):
        return None


@contextmanager
def monitor(base, out, enabled):
    stop=threading.Event()
    def sample():
        names=("vllm:num_requests_running","vllm:num_requests_waiting","vllm:kv_cache_usage_perc")
        smi=shutil.which("nvidia-smi")
        with (out/"telemetry.jsonl").open("w") as f:
            while not stop.is_set():
                entry={"unix_s":time.time()}
                try:
                    with urlopen(endpoint(base,"/metrics"),timeout=2) as r:
                        entry["gauges"]=[line for line in r.read().decode().splitlines() if line.startswith(names)]
                    if smi:
                        entry["gpu_util_pct_and_used_MiB"]=subprocess.check_output(
                            [smi,"--query-gpu=utilization.gpu,memory.used","--format=csv,noheader,nounits"],
                            text=True,timeout=2).strip().splitlines()
                except (OSError,subprocess.SubprocessError) as exc:
                    entry["error"]=str(exc)
                f.write(json.dumps(entry)+"\n")
                f.flush()
                stop.wait(2)
    thread=threading.Thread(target=sample,daemon=True) if enabled else None
    if thread:
        thread.start()
    try:
        yield
    finally:
        stop.set()
        if thread:
            thread.join()


def run(a):
    with closing(Index(Path(a.corpus))) as idx:
        return run_workload(a,idx)


def run_workload(a,idx):
    out = Path(a.out)
    cases = Path(a.cases) if a.cases else ROOT/"samples/benchmark/cases"/(a.scenario+".jsonl")
    faq_path = Path(a.faq_cases) if a.faq_cases else ROOT/"samples/benchmark/cases/faq.jsonl"
    qa, faq = load_rows(cases), load_rows(faq_path)
    if not qa or (a.faq_workers and not faq):
        raise ValueError("Empty workload")
    if min(a.count,a.qa_workers,a.qps)<=0 or a.faq_workers<0:
        raise ValueError("Check count, qps and worker limits")
    corpus = Path(a.corpus)
    out.mkdir(parents=True,exist_ok=False)
    manifest = dict(backend=a.backend, model=a.model, platform=platform.platform(), gpu=gpu_info(),
                    device_label=a.device, engine_label=a.engine, revision=a.revision, scenario=a.scenario,
                    profile=a.profile, faq_workers=a.faq_workers, qa_workers=a.qa_workers, qa_count=a.count,
                    qps=a.qps, warmup=a.warmup, cases_sha=fingerprint([cases,faq_path]),
                    corpus_sha=fingerprint(p for p in corpus.rglob("*") if p.is_file()),
                    code_sha=fingerprint(Path(__file__).parent.glob("*.py")), started_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()))
    dump(out/"manifest.json",manifest)
    common = dict(backend=a.backend,base=a.base,model=a.model)
    if a.backend=="live":
        snapshot(a.base,"/version",out/"server-version.json")
        snapshot(a.base,"/v1/models",out/"models.json")
    for _ in range(a.warmup):
        row = run_agent(idx, "준비코드 값은?", query="warmup", **common)
        if row["error"]:
            raise RuntimeError("Warmup failed: "+row["error"])
    if a.backend=="live":
        snapshot(a.base,"/metrics",out/"before.prom")
    lock = threading.Lock()
    records = []
    with monitor(a.base,out,a.backend=="live"), (out/"requests.jsonl").open("w") as req, (out/"traces.jsonl").open("w") as traces:
        start = time.monotonic()
        deadline = start + a.count/a.qps

        def execute(case, mode, origin=None, schedule_index=None):
            row = run_agent(idx,case["question"],mode=mode,query=case.get("query"),image=case.get("image"),
                            history=case.get("history",()),scheduled=origin,**common)
            completed = time.monotonic()
            row.update(case_id=case["id"],question=case["question"],schedule_index=schedule_index,turn=case.get("turn"),valid=score(case,row),
                       retrieval_hit=case["source"] in row["sources"] if case["source"] else None,
                       in_window=completed <= deadline, finish_s=completed-start)
            spans = row.pop("spans")
            for span in spans:
                if span["name"]=="agent":
                    span["attributes"].extend([{"key":k,"value":{"stringValue":str(v)}} for k,v in
                                              {"case.id":case["id"],"eval.valid":row["valid"],"lab.profile":a.profile}.items()])
            with lock:
                for span in spans:
                    traces.write(json.dumps(span,ensure_ascii=False)+"\n")
                req.write(json.dumps(row,ensure_ascii=False)+"\n")
                req.flush()
                records.append(row)

        def background(worker):
            i = worker
            while time.monotonic()<deadline:
                execute(faq[i%len(faq)],"faq")
                i += a.faq_workers
                if a.backend=="fixture":
                    time.sleep(.008)  # bound I/O in functional rehearsals
        with ThreadPoolExecutor(max_workers=a.qa_workers) as front, ThreadPoolExecutor(max_workers=max(a.faq_workers,1)) as back:
            bg = [back.submit(background,j) for j in range(a.faq_workers)]
            jobs = []
            for i in range(a.count):
                target = start+i/a.qps
                time.sleep(max(0,target-time.monotonic()))
                jobs.append(front.submit(execute,qa[i%len(qa)],"qa",target,i))
            for f in jobs+bg:
                f.result()
            time.sleep(max(0,deadline-time.monotonic()))
    if a.backend=="live":
        snapshot(a.base,"/metrics",out/"after.prom")
    summary = summarize(records, deadline-start)
    dump(out/"summary.json",summary)
    return summary


def summarize(records, window):
    q = [r for r in records if r["mode"]=="qa"]
    f = [r for r in records if r["mode"]=="faq"]
    good = [r for r in f if r["valid"] and r["in_window"]]
    all_tokens = [r["completion_tokens"] for r in records if r["in_window"]]
    retrieved=[r["retrieval_hit"] for r in q if r["retrieval_hit"] is not None]
    return dict(qa_count=len(q),qa_correct=sum(r["valid"] for r in q),errors=sum(bool(r["error"]) for r in records),
                qa_retrieval_hit_rate=sum(retrieved)/len(retrieved) if retrieved else None,
                qa_mean_model_calls=sum(r["model_calls"] for r in q)/len(q),
                qa_quality=sum(r["valid"] for r in q)/len(q),qa_ttft_samples=sum(r["ttft_ms"] is not None for r in q),
                qa_p95_ttft_ms=pct([r["ttft_ms"] for r in q],.95),
                qa_p95_model_ttft_ms=pct([r["llm_ttft_ms"] for r in q],.95),
                qa_p95_e2e_ms=pct([r["e2e_ms"] for r in q],.95),
                qa_p95_tpot_ms=pct([r["tpot_ms"] for r in q],.95),
                qa_p95_dispatch_ms=pct([r["dispatch_ms"] for r in q],.95),
                faq_valid_in_window=len(good),faq_completed_in_window=sum(r["in_window"] for r in f),
                faq_drained=sum(not r["in_window"] for r in f),valid_faq_per_minute=len(good)*60/window,
                completed_output_tokens_per_s=sum(all_tokens)/window if all_tokens and all(v is not None for v in all_tokens) else None,
                window_s=window,qa_p50_ttft_by_turn={str(t):pct([r["ttft_ms"] for r in q if r["turn"]==t],.5)
                    for t in sorted({r["turn"] for r in q if r["turn"] is not None})})


def compare(paths, factor, axis="load", min_quality=.9):
    if factor<=0:
        raise ValueError("TTFT factor must be positive")
    runs = [(Path(p),json.loads((Path(p)/"manifest.json").read_text()),
             json.loads((Path(p)/"summary.json").read_text())) for p in paths]
    _, base, ref = runs[0]
    if not 0 <= min_quality <= 1:
        raise ValueError("min_quality must be in [0,1]")
    if axis=="load" and base["faq_workers"]!=0:
        raise ValueError("First run must be QA-only")
    keys = ["backend","model","device_label","engine_label","revision","gpu","scenario","qa_workers","qa_count",
            "qps","warmup","cases_sha","corpus_sha","code_sha"]
    keys += ["profile"] if axis=="load" else ["faq_workers"]
    if axis=="model":
        keys=[k for k in keys if k not in ("model","revision")]
    if axis in {"engine","hardware","deployment"}:
        varying = {"engine":{"engine_label"}, "hardware":{"device_label","gpu"},
                   "deployment":{"engine_label","device_label","gpu"}}[axis]
        keys=[k for k in keys if k not in varying]
        if axis != "deployment":
            keys.append("profile")
    rows = []
    for path,m,s in runs:
        mismatch = [k for k in keys if m[k]!=base[k]]
        if mismatch:
            raise ValueError(f"{path}: incompatible {mismatch}")
        budget = ref["qa_p95_ttft_ms"] * factor if ref["qa_p95_ttft_ms"] is not None else None
        measured = s["qa_p95_ttft_ms"]
        margin = budget - measured if budget is not None and measured is not None else None
        pending = []
        failures = []
        if base["backend"] != "live":
            pending.append("fixture_only")
        if ref["errors"] or not ref["qa_count"] or ref["qa_quality"] <= 0 or not budget or ref["qa_ttft_samples"] != ref["qa_count"]:
            pending.append("baseline_unusable")
        if s["qa_ttft_samples"] != s["qa_count"] or measured is None:
            pending.append("missing_ttft")
        if s["errors"]:
            failures.append("request_errors")
        if s["qa_quality"] < max(ref["qa_quality"], min_quality):
            failures.append("answer_or_citation_regression")
        if margin is not None and margin < 0:
            failures.append("ttft_budget_exceeded")
        gate = None if pending else not failures
        rows.append(dict(run=str(path),profile=m["profile"],faq_workers=m["faq_workers"],passes=gate,
                    reasons=pending+failures,ttft_margin_ms=margin,
                    qa_quality=s["qa_quality"],p95_ttft_ms=s["qa_p95_ttft_ms"],valid_faq_per_min=s["valid_faq_per_minute"]))
    candidates=[r for r in rows if r["passes"] and r["faq_workers"] and r["valid_faq_per_min"]>0]
    return {"axis":axis,"min_quality":min_quality,"ttft_factor":factor,"runs":rows,
            "best_in_this_set":max(candidates,key=lambda r:(r["valid_faq_per_min"],-r["faq_workers"]))["run"] if axis=="load" and candidates else None}
