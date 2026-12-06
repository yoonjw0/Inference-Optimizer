"""Runnable, version-pinned vLLM launch profiles. No cloud resources are provisioned."""
import json
import os
import socket
import threading
import time
from pathlib import Path
import re
import shlex
import subprocess
from urllib.request import urlopen

VERSION = "0.32.0"
IMAGE = "vllm/vllm-openai:v"+VERSION+"@sha256:befccf0e7e4089aa23926bb6f887a85c0d46c2a99e6de5c5ffdf5cb7957c5b34"
AWQ = "Qwen/Qwen3-32B-AWQ"
VISION = "Qwen/Qwen2.5-VL-7B-Instruct"
REVISIONS = {
    AWQ:"0499c3ac83fdef8810b907a23894ba91e95eddd8",
    VISION:"cc594898137f460bfe9f0759e9844b3ce807cfb5",
    "Qwen/Qwen3-32B":"9216db5781bf21249d130ec9da846c4624c16137",
}
PROFILES = ["baseline","apc","small-batch","fp8-kv","ngram","bf16","vision",
            "page16","page32","flash-attn","flashinfer","eager","suffix"]


def plan(profile, revision, native=False):
    model = {"bf16":"Qwen/Qwen3-32B","vision":VISION}.get(profile,AWQ)
    opts = [model,"--revision",revision,"--max-model-len","16384",
            "--gpu-memory-utilization","0.90","--max-num-seqs","32",
            "--enable-chunked-prefill","--max-num-batched-tokens","1024" if profile=="small-batch" else "4096",
            "--enable-prefix-caching" if profile=="apc" else "--no-enable-prefix-caching"]
    if profile=="fp8-kv":
        opts.extend(["--kv-cache-dtype","fp8"])
    if profile=="ngram":
        opts.extend(["--speculative-config",json.dumps(dict(method="ngram",num_speculative_tokens=3,prompt_lookup_max=4))])
    if profile=="suffix":
        opts.extend(["--speculative-config",json.dumps(dict(method="suffix",num_speculative_tokens=3))])
    if profile in {"flash-attn","flashinfer"}:
        opts.extend(["--attention-config.backend",{"flash-attn":"FLASH_ATTN","flashinfer":"FLASHINFER"}[profile]])
    if profile in {"page16","page32"}:
        opts.extend(["--block-size",profile.removeprefix("page")])
    if profile=="eager":
        opts.append("--enforce-eager")
    if profile=="vision":
        opts.extend(["--limit-mm-per-prompt",json.dumps({"image":4,"video":0})])
    if native:
        cmd = ["vllm","serve",*opts,"--host","127.0.0.1","--port","8000"]
    else:
        cmd = ["docker","run","--rm","--name","inference-optimizer-vllm","--gpus","device=0","--ipc=host",
               "-p","127.0.0.1:8000:8000","-v",os.getenv("INFERENCE_OPTIMIZER_HF_VOLUME", "inference-optimizer-hf")+":/root/.cache/huggingface",IMAGE,*opts]
    return dict(profile=profile, model=model, revision=revision,engine="vllm-"+VERSION,
                image=None if native else IMAGE, argv=cmd, command=shlex.join(cmd))


def check_native_version():
    from importlib.metadata import PackageNotFoundError, version
    try:
        installed = version("vllm").split("+")[0]
    except PackageNotFoundError:
        installed = None
    if installed != VERSION:
        raise ValueError("Native launch requires vllm==" + VERSION)


def launch(a):
    rev = a.revision
    if rev and not re.fullmatch(r"[0-9a-f]{40}",rev):
        raise ValueError("Use the full model commit SHA")
    model = plan(a.profile,"main")["model"]
    result = plan(a.profile, rev or REVISIONS[model], a.native)
    if a.start:
        if a.native:
            check_native_version()
        path = Path(a.plan)
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(result,indent=2)+"\n")
        print(f"Saved {path}",flush=True)
        if a.cold_log:
            with socket.socket() as sock:
                if sock.connect_ex(("127.0.0.1",8000))==0:
                    raise ValueError("Port 8000 is already serving")
            log=Path(a.cold_log)
            with log.open("x") as f:
                f.write(json.dumps({"status":"starting","profile":a.profile}))
            thread=threading.Thread(target=cold_probe,args=(log,result,time.monotonic()),daemon=True)
            thread.start()
        subprocess.run(result["argv"],check=True)
    return result


def cold_probe(path, launch_plan, start):
    from optimizer.agent import ROOT, Index, run_agent
    record={"profile":launch_plan["profile"],"revision":launch_plan["revision"],"status":"waiting"}
    try:
        while time.monotonic()-start<1800:
            try:
                with urlopen("http://127.0.0.1:8000/health",timeout=2):
                    break
            except OSError:
                time.sleep(.25)
        else:
            raise TimeoutError("Health deadline exceeded")
        record["launch_to_health_s"]=time.monotonic()-start
        row=run_agent(Index(ROOT/"samples/benchmark/documents"),"준비코드 값은?",query="warmup",backend="live",
                      model=launch_plan["model"],base="http://127.0.0.1:8000/v1")
        record.update(launch_to_first_complete_s=time.monotonic()-start,
                      valid=row["answer"].get("answer")=="READY" and row["answer"].get("source")=="warmup.md",
                      status="failed" if row["error"] else "complete",error=row["error"])
    except Exception as exc:
        record.update(status="failed",error=str(exc))
    path.write_text(json.dumps(record,indent=2)+"\n")
