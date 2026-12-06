"""Use the same vLLM installation's official serving benchmark for engine-only measurements."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess

SHAPES = {
    "prefill":(8192,64,0),
    "decode":(128,768,0),
    "shared-prefix":(256,64,4096),
    "unique-prefix":(4352,64,0),
}


def build(plan, shape, rate, count, output, native=False):
    # Docker-exec's results are copied out after completion. Workload generation runs on the server host.
    isl,osl,shared=SHAPES[shape]
    cmd=["vllm","bench","serve","--model",plan["model"],"--dataset-name","random",
         "--backend","vllm","--base-url","http://127.0.0.1:8000",
         "--random-input-len",str(isl),"--random-output-len",str(osl),"--random-prefix-len",str(shared),
         "--num-prompts",str(count),"--request-rate",str(rate),"--seed","42","--ignore-eos",
         "--percentile-metrics","ttft,tpot,itl,e2el","--metric-percentiles","50,95,99",
         "--save-result","--result-dir",str(output.parent) if native else "/tmp",
         "--result-filename",output.name]
    return cmd if native else ["docker","exec","inference-optimizer-vllm",*cmd]


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("shape",choices=SHAPES)
    p.add_argument("--plan",default="engine-plan.json")
    p.add_argument("--native",action="store_true"); p.add_argument("--start",action="store_true")
    p.add_argument("--rate",type=float,default=1); p.add_argument("--count",type=int,default=60)
    p.add_argument("--out",required=True)
    a=p.parse_args()
    dest=Path(a.out).resolve()
    if a.rate<=0 or a.count<=0:
        p.error("rate and count must be positive")
    cmd=build(json.loads(Path(a.plan).read_text()),a.shape,a.rate,a.count,dest,a.native)
    print(shlex.join(cmd),flush=True)
    if a.start:
        if dest.exists():
            p.error("Output exists")
        dest.parent.mkdir(parents=True,exist_ok=True)
        subprocess.run(cmd,check=True)
        if not a.native:
            subprocess.run(["docker","cp","inference-optimizer-vllm:/tmp/"+dest.name,str(dest)],check=True)
