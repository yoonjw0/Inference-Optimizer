"""One side of the accelerator comparison, inside a fresh working directory."""
import argparse
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from optimizer.agent import ROOT
from optimizer.bench import dump, load_rows, run
from optimizer.engine import AWQ, REVISIONS, VERSION, plan
from optimizer.trial_server import serve


def check_gpu(requested):
    raw = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=name,memory.total,driver_version,mig.mode.current", "--format=csv,noheader,nounits"],
        text=True, timeout=10).strip()
    rows = raw.splitlines()
    if len(rows) != 1:
        raise ValueError("Expected exactly one GPU")
    name, memory, driver, mig = [field.strip() for field in rows[0].split(",")]
    if requested not in name or not 79000 <= int(memory) <= 83000 or mig != "Disabled":
        raise ValueError(f"Expected {requested} 80GB. Assigned: {raw}")
    return dict(name=name, memory_mib=int(memory), driver=driver, mig=mig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("gpu", choices=["A100", "H100"])
    parser.add_argument("pair")
    parser.add_argument("--fixture", action="store_true")
    parser.add_argument("--cu-hour", type=float)
    args = parser.parse_args()
    out = Path("results")
    out.mkdir()
    if args.fixture:
        hardware = {"name": "fixture-" + args.gpu}
    else:
        hardware = check_gpu(args.gpu)
        dump(out/"hardware.json", hardware)
        subprocess.run([sys.executable, "-m", "pip", "install", "vllm==" + VERSION], check=True)
    config = plan("baseline", REVISIONS[AWQ], native=True)
    dump(out/"engine-plan.json", config)
    workload = dict(scenario="qa", count=60, qps=60 if args.fixture else 1,
                    qa_workers=4, faq_workers=0, warmup=3)
    for repeat in range(1, 4):
        folder = out/f"r{repeat}"
        server = nullcontext("") if args.fixture else serve(config, out/f"r{repeat}.log", timeout=600)
        with server as base:
            settings = argparse.Namespace(**workload, out=folder, base=base, corpus=ROOT/"samples/benchmark/documents",
                cases=None, faq_cases=None, backend="fixture" if args.fixture else "live",
                model=AWQ, revision=config["revision"], engine=config["engine"],
                profile=config["profile"], device=hardware["name"])
            summary = run(settings)
        manifest = json.loads((folder/"manifest.json").read_text())
        inputs = dict(workload, cases_sha=manifest["cases_sha"], corpus_sha=manifest["corpus_sha"])
        workload_hash = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        rows = load_rows(folder/"requests.jsonl")
        valid = sum(row["valid"] and row["in_window"] and not row["error"] for row in rows)
        duration = summary["window_s"]
        cu = duration*args.cu_hour/3600 if not args.fixture and args.cu_hour is not None else None
        dump(folder/"trial.json", dict(trial_pair_id=args.pair, workload_sha256=workload_hash,
            changed_variable="hardware", backend=settings.backend, device=hardware,
            valid_in_window=valid, valid_per_s=valid/duration, tpot_samples=sum(row["tpot_ms"] is not None for row in rows),
            cu_per_hour=args.cu_hour, window_cu=cu, cu_per_valid=cu/valid if cu is not None and valid else None))


if __name__ == "__main__":
    main()
