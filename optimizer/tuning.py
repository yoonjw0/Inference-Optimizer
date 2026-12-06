"""Plan, apply and evaluate one optimization at a time on a user-provided host."""
import argparse
from contextlib import nullcontext
import json
import math
from pathlib import Path

from optimizer.agent import ROOT
from optimizer.autobuild import PASS, config_for, digest, make_build, read_build, spec
from optimizer.bench import dump, fingerprint, run
from optimizer.engine import launch
from optimizer.investigation import investigate, recipe_for, report
from optimizer.trial_server import serve

SCENARIOS = ["qa", "prefix", "rotated", "vision", "unknown"]


def input_paths(p):
    p.add_argument("--corpus", type=Path, default=ROOT/"samples/benchmark/documents")
    p.add_argument("--cases", type=Path)
    p.add_argument("--faq-cases", type=Path)


def execution(p):
    p.add_argument("--native", action="store_true", help="Use the local pinned vLLM instead of Docker")
    p.add_argument("--device", help="Measured accelerator label, e.g. A100-80GB")
    p.add_argument("--out", type=Path, help="New output directory for an executed comparison")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--start", action="store_true", help="Launch each engine and run the benchmark")
    mode.add_argument("--rehearse", action="store_true", help="Exercise the pipeline locally using the CPU fixture")
    input_paths(p)


def register(subs):
    tune = subs.add_parser("tune", help="Plan or run a complete baseline/candidate experiment")
    tune.add_argument("recipe")
    execution(tune)
    tune.add_argument("--scenario", choices=SCENARIOS)
    tune.add_argument("--count", type=int, default=30)
    tune.add_argument("--qps", type=float, default=1)
    tune.add_argument("--qa-workers", type=int, default=1)
    tune.add_argument("--faq-workers", type=int)
    tune.add_argument("--warmup", type=int, default=1)
    tune.add_argument("--repeats", type=int, default=1)
    tune.add_argument("--factor", type=float, default=1.2)
    tune.add_argument("--min-quality", type=float, default=.9)
    group = subs.add_parser("autobuild", help="Restore or revalidate an evidence-linked serving configuration")
    actions = group.add_subparsers(dest="action", required=True)
    apply = actions.add_parser("apply", help="Inspect or launch the accepted configuration")
    apply.add_argument("file", type=Path)
    apply.add_argument("--native", action="store_true")
    apply.add_argument("--start", action="store_true")
    apply.add_argument("--plan", default="engine-plan.json")
    verify = actions.add_parser("verify", help="Rerun baseline and candidate on the target machine")
    verify.add_argument("file", type=Path)
    verify.add_argument("--new-workload", action="store_true", help="Run a fresh comparison with different input data or scenario")
    verify.add_argument("--scenario", choices=SCENARIOS, help="Target scenario with --new-workload")
    execution(verify)


def workload(a, recipe):
    return dict(scenario=a.scenario or ("prefix" if recipe=="prefix-cache" else "qa"),
                count=a.count, qps=a.qps, qa_workers=a.qa_workers,
                faq_workers=(2 if recipe=="continuous-batching" else 0) if a.faq_workers is None else a.faq_workers,
                warmup=a.warmup, repeats=a.repeats)


def data_hashes(a, settings):
    cases = a.cases or ROOT/"samples/benchmark/cases"/(settings["scenario"]+".jsonl")
    faq = a.faq_cases or ROOT/"samples/benchmark/cases"/"faq.jsonl"
    if not a.corpus.is_dir():
        raise ValueError(f"Missing corpus: {a.corpus}")
    return dict(cases_sha=fingerprint([cases,faq]),
                corpus_sha=fingerprint(p for p in a.corpus.rglob("*") if p.is_file()))


def tune(a, build=None):
    rid = build["recipe"] if build else a.recipe
    recipe = recipe_for(rid)
    if not recipe.get("profiles"):
        if a.start or a.rehearse:
            raise ValueError(f"{rid} needs external endpoints. Use bench and investigate. {recipe['setup']}")
        return {"recipe":rid,"mode":"external_endpoints","setup":recipe["setup"],"axis":recipe["axis"]}
    settings = dict(build["workload"]) if build else workload(a,rid)
    if build and a.scenario:
        if not a.new_workload:
            raise ValueError("Changing scenario requires --new-workload")
        settings["scenario"] = a.scenario
    guards = build["guards"] if build else {"factor":a.factor,"min_quality":a.min_quality}
    if not (settings["scenario"] in SCENARIOS and settings["count"]>0 and 0<settings["qps"]<math.inf
            and settings["qa_workers"]>0 and settings["faq_workers"]>=0 and settings["warmup"]>=0
            and settings["repeats"]>0 and 0<guards["factor"]<math.inf and 0<=guards["min_quality"]<=1):
        raise ValueError("Invalid workload or quality/latency guard")
    if recipe["metric"]=="faq_goodput" and not settings["faq_workers"]:
        raise ValueError("FAQ goodput needs a positive FAQ worker count")
    revisions = [build[r]["revision"] for r in ("baseline","candidate")] if build else [None,None]
    configs = [config_for(p,a.native,rev) for p,rev in zip(recipe["profiles"],revisions)]
    hashes = data_hashes(a,settings)
    if build and hashes!=build["datasets"] and not a.new_workload:
        raise ValueError("Inputs differ from the original run. Supply the original inputs or use --new-workload for a fresh comparison.")
    preview = dict(recipe=rid,hypothesis=recipe["hypothesis"],metric=recipe["metric"],
                   workload=settings,guards=guards,datasets=hashes,baseline=spec(configs[0]),candidate=spec(configs[1]))
    if build:
        preview["transfer"] = dict(source_build_sha256=digest(build), source_device=build["source"]["device"],
                                   target_device=a.device, source_datasets=build["datasets"],
                                   workload_changed=(hashes != build["datasets"] or settings != build["workload"]))
    if not a.start and not a.rehearse:
        return dict(mode="preview",**preview)
    if not a.out or (a.start and not a.device):
        raise ValueError("Execution requires --out and live execution also requires --device")
    out = a.out
    out.mkdir(parents=True,exist_ok=False)
    dump(out/"experiment.json",preview)
    pairs, manifests = [], []
    backend = "live" if a.start else "fixture"
    status = {"status":"running","backend":backend}
    try:
        for n in range(settings["repeats"]):
            root = out/f"repeat-{n+1:02}"
            root.mkdir()
            roles = [("baseline",configs[0]),("candidate",configs[1])]
            for role,cfg in (roles if n%2==0 else reversed(roles)):
                status.update(repeat=n+1,role=role)
                dump(out/"status.json",status)
                dump(root/(role+"-plan.json"),cfg)
                context = serve(cfg,root/(role+"-engine.log")) if a.start else nullcontext("")
                with context as base:
                    args = argparse.Namespace(**settings, out=root/role,backend=backend,base=base,
                        model=cfg["model"],revision=cfg["revision"],engine=cfg["engine"],profile=cfg["profile"],
                        device=a.device or "CPU fixture",corpus=a.corpus,cases=a.cases,faq_cases=a.faq_cases)
                    run(args)
                measured = json.loads((args.out/"manifest.json").read_text())
                if any(measured[key] != value for key,value in hashes.items()):
                    raise ValueError("Input data changed during the experiment")
                if role == "candidate":
                    manifests.append(measured)
            pairs.append((root/"baseline",root/"candidate"))
        result = investigate(rid,pairs,**guards)
        dump(out/"decision.json",result)
        (out/"decision.md").write_text(report(result))
        blueprint = None
        if result["verdict"] in PASS:
            blueprint = out/"autobuild.json"
            dump(blueprint,make_build(result,configs,settings,manifests))
        status.update(status="complete",verdict=result["verdict"],autobuild=str(blueprint) if blueprint else None)
        return status
    except BaseException as error:
        status.update(status="failed",error=f"{type(error).__name__}: {error}")
        raise
    finally:
        dump(out/"status.json",status)


def dispatch(a):
    if a.task=="tune":
        return tune(a)
    build=read_build(a.file)
    if a.action=="verify":
        return tune(a,build)
    candidate=build["candidate"]
    args=argparse.Namespace(profile=candidate["profile"],revision=candidate["revision"],native=a.native,
                            start=a.start,plan=a.plan,cold_log=None)
    return {"source":build["source"],"evidence":build["evidence"],"launch":launch(args)}
