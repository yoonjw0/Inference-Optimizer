"""Unified CLI for chat, scheduled traffic, comparisons and repeatable case writeups."""
import argparse
from copy import copy
import json
import os
from pathlib import Path
import sys
from optimizer.agent import Index, ROOT, run_agent
from optimizer.analysis_tools import case_report, export_traces
from optimizer.bench import compare, run
from optimizer.engine import AWQ, PROFILES, launch
from optimizer.investigation import RECIPES, investigate, report
from optimizer import tuning


def add_backend(p):
    p.add_argument("--backend", choices=["fixture","live"],default="fixture")
    p.add_argument("--base",default=os.getenv("LAB_BASE","http://127.0.0.1:8000/v1"))
    p.add_argument("--model",default=os.getenv("LAB_MODEL",AWQ))
    p.add_argument("--corpus",default=str(ROOT/"samples/benchmark/documents"))
    p.add_argument("--plan",help="Read the launched model revision, profile and engine from this JSON")


def parser():
    main=argparse.ArgumentParser(description="Inference-Optimizer · Workload-driven LLM inference optimization")
    subs=main.add_subparsers(dest="task",required=True)
    chat=subs.add_parser("chat",help="One-shot JSON or interactive multi-turn chat.")
    add_backend(chat)
    chat.add_argument("question",nargs="?")
    chat.add_argument("--image",help="PNG/JPEG/WebP path to attach")
    b=argparse.ArgumentParser(add_help=False)
    add_backend(b)
    b.add_argument("--scenario",choices=["qa","vision","prefix","rotated","unknown"],default="qa")
    b.add_argument("--cases",help="Custom QA JSONL"); b.add_argument("--faq-cases",help="Custom FAQ JSONL")
    b.add_argument("--count",type=int,default=30); b.add_argument("--qps",type=float,default=1)
    b.add_argument("--qa-workers",type=int,default=8)
    b.add_argument("--warmup",type=int,default=1); b.add_argument("--device",default="unspecified")
    b.add_argument("--profile",default="baseline"); b.add_argument("--engine",default="unspecified")
    b.add_argument("--revision",default="unspecified"); b.add_argument("--out",required=True)
    single=subs.add_parser("bench",parents=[b],help="Replay scheduled QA with optional FAQ workers.")
    single.add_argument("--faq-workers",type=int,default=0)
    sweep=subs.add_parser("sweep",parents=[b],help="Find the highest valid FAQ rate within the QA latency budget.")
    sweep.add_argument("--workers",nargs="+",type=int,default=[0,1,2,4])
    sweep.add_argument("--factor",type=float,default=1.2)
    sweep.add_argument("--min-quality",type=float,default=.90)
    c=subs.add_parser("compare",help="JSON comparison or portable Markdown case report.")
    c.add_argument("runs",nargs="+"); c.add_argument("--factor",type=float,default=1.2)
    c.add_argument("--axis",choices=["load","profile","model","hardware","engine","deployment"],default="load")
    c.add_argument("--min-quality",type=float,default=.90)
    c.add_argument("--report"); c.add_argument("--hypothesis",default="백그라운드 FAQ 생성량을 늘려도 QA 지연과 품질을 유지할 수 있는가?")
    c.add_argument("--title",default="Inference-Optimizer · 추론 최적화 결과")
    recipes=subs.add_parser("recipes",help="Discover hypotheses, primary metrics and required environments.")
    recipes.add_argument("id",nargs="?",choices=[r["id"] for r in RECIPES])
    check=subs.add_parser("investigate",help="Test a specific optimization hypothesis against paired runs.")
    check.add_argument("id",choices=[r["id"] for r in RECIPES])
    check.add_argument("before"); check.add_argument("after")
    check.add_argument("--repeat",nargs=2,action="append",default=[],metavar=("BEFORE","AFTER"))
    check.add_argument("--factor",type=float,default=1.2)
    check.add_argument("--min-quality",type=float,default=.90)
    check.add_argument("--report",help="Write the evidence and verdict to a new Markdown file.")
    e=subs.add_parser("engine",help="Preview or launch a vLLM server.")
    e.add_argument("profile",choices=PROFILES); e.add_argument("--native",action="store_true")
    e.add_argument("--revision"); e.add_argument("--start",action="store_true")
    e.add_argument("--plan",default="engine-plan.json")
    e.add_argument("--cold-log",help="Measure launch through health and first real completion into a new JSON file")
    t=subs.add_parser("export-traces"); t.add_argument("run"); t.add_argument("--url",default="http://127.0.0.1:4318/v1/traces")
    k=subs.add_parser("kv",help="Dense decoder logical KV size (before allocator overhead).")
    k.add_argument("--layout",choices=["dense","mla"],default="dense")
    k.add_argument("--latent-rank",type=int,help="MLA cached latent width")
    k.add_argument("--rope-dim",type=int,help="MLA cached decoupled RoPE key width")
    for key,value in [("layers",64),("kv-heads",8),("head-dim",128),("tokens",32768),("sequences",1),("bytes",2)]:
        k.add_argument("--"+key,type=int,default=value)
    tuning.register(subs)
    return main


def ask(a):
    idx=Index(Path(a.corpus))
    image=None
    if a.image:
        p=Path(a.image).resolve()
        if p.suffix.lower() not in {".png",".jpg",".jpeg",".webp"} or not p.is_file():
            raise ValueError("Expected a readable image")
        image="attachment/"+p.name
        idx.docs[image]=(p.stem,p)
    history=[]
    query=a.question
    while True:
        if not query:
            try:
                query=input("질문 (/quit 종료)> ").strip()
            except EOFError:
                break
        if query=="/quit":
            break
        if not query:
            continue
        hints=[m["content"] for m in history[-4:] if m["role"]=="user"]
        row=run_agent(idx,query,backend=a.backend,base=a.base,model=a.model,image=image,
                      history=history[-8:],query=" ".join([query,*reversed(hints)]) if hints else query)
        row.pop("spans")
        if a.question:
            return row
        print(json.dumps(row["answer"] if not row["error"] else row["error"],ensure_ascii=False))
        history.extend([{"role":"user","content":query},{"role":"assistant","content":json.dumps(row["answer"],ensure_ascii=False)}])
        query=None
    return None


def run_sweep(args):
    if (args.workers[0] != 0 or min(args.workers) < 0 or len(args.workers)<2
            or len(set(args.workers)) != len(args.workers)):
        raise ValueError("--workers needs a QA-only 0 followed by distinct positive worker counts")
    if not 0 < args.factor < float("inf") or not 0 <= args.min_quality <= 1:
        raise ValueError("Invalid latency factor or quality floor")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=False)
    paths = []
    for workers in args.workers:
        trial = copy(args)
        trial.faq_workers = workers
        trial.out = out / f"faq-{workers}"
        run(trial)
        paths.append(trial.out)
    result = compare(paths,args.factor,min_quality=args.min_quality)
    (out/"decision.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    (out/"decision.md").write_text(case_report(result,"Inference-Optimizer · 배치 용량 판정",
                                               "대화형 QA의 지연과 품질을 유지하면서 처리할 수 있는 유효 FAQ는 분당 몇 건인가?"))
    return result


def main():
    a=parser().parse_args()
    if a.task in ("chat","bench","sweep") and a.plan:
        data=json.loads(Path(a.plan).read_text())
        for k in ["profile","model","engine","revision"]:
            setattr(a,k,data[k])
    if a.task in ("bench","sweep"):
        if a.warmup<0:
            raise ValueError("--warmup must be nonnegative")
        if a.backend=="live" and "unspecified" in (a.device,a.engine,a.revision):
            raise ValueError("Live runs need --device and --plan, or --engine plus --revision")
        obj=run_sweep(a) if a.task=="sweep" else run(a)
    elif a.task in ("tune","autobuild"):
        obj=tuning.dispatch(a)
    elif a.task=="chat":
        obj=ask(a)
    elif a.task=="compare":
        obj=compare(a.runs,a.factor,a.axis,a.min_quality)
        if a.report:
            with Path(a.report).open("x") as f:
                f.write(case_report(obj,a.title,a.hypothesis))
    elif a.task=="engine":
        obj=launch(a)
    elif a.task=="recipes":
        obj=next(r for r in RECIPES if r["id"]==a.id) if a.id else RECIPES
    elif a.task=="investigate":
        obj=investigate(a.id,[(a.before,a.after),*a.repeat],a.factor,a.min_quality)
        if a.report:
            with Path(a.report).open("x") as f:
                f.write(report(obj))
    elif a.task=="export-traces":
        obj=export_traces(a.run,a.url)
    else:
        widths=[2,a.kv_heads,a.head_dim]
        if a.layout=="mla":
            if not a.latent_rank or not a.rope_dim or min(a.latent_rank,a.rope_dim)<=0:
                raise ValueError("MLA needs positive --latent-rank and --rope-dim from the model config")
            widths=[a.latent_rank+a.rope_dim]
        dims=[*widths,a.layers,a.tokens,a.sequences,a.bytes]
        if min(dims)<=0:
            raise ValueError("All KV dimensions must be positive")
        from math import prod
        obj={"logical_kv_GiB":prod(dims)/2**30}
    if obj is not None:
        print(json.dumps(obj,indent=2,ensure_ascii=False))
    return 1 if a.task=="chat" and obj and obj.get("error") else 0


if __name__=="__main__":
    try:
        sys.exit(main())
    except (ValueError, RuntimeError, OSError) as exc:
        sys.exit(str(exc))
