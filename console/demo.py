"""Opt-in synthetic endpoint for exploring the console without hardware or an API key."""

import math
from time import time
import httpx

MODELS = ["Qwen/Qwen3-32B-AWQ", "Qwen/Qwen2.5-VL-7B-Instruct"]
CONFIG = dict(
    name="Ceramic · GPU 01",
    kind="server",
    provider="openai",
    base="http://inference-demo.invalid/v1",
    node="http://inference-demo.invalid/node",
    gpu="http://inference-demo.invalid/dcgm",
    credential="",
    token_field="max_tokens",
    demo=True,
)


def endpoint(req):
    path = req.url.path
    t = time()
    if path == "/v1/models":
        return httpx.Response(
            200, json={"data": [{"id": m, "owned_by": "vllm"} for m in MODELS]}
        )
    if path == "/version":
        return httpx.Response(200, json={"version": "0.32.0"})
    if path == "/v1/chat/completions":
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"role": "assistant", "content": "Inference-Optimizer 데모 응답"}}
                ],
                "usage": {"completion_tokens": 6},
            },
        )
    metrics = {
        "/metrics": f"vllm:num_requests_running {int(5 + 2 * math.sin(t / 20))}\nvllm:num_requests_waiting 1\nvllm:kv_cache_usage_perc 0.84",
        "/node": f'node_uname_info{{machine="x86_64"}} 1\nnode_memory_MemTotal_bytes {256 * 2**30}\nnode_memory_MemAvailable_bytes {143 * 2**30}\n'
        + "\n".join(
            f'node_cpu_seconds_total{{cpu="{i}",mode="{mode}"}} {t * f}'
            for i in range(32)
            for mode, f in (("idle", 0.72), ("user", 0.28))
        ),
        "/dcgm": "\n".join(
            f'{k}{{gpu="0",modelName="NVIDIA A100 80GB",UUID="demo-gpu"}} {v}'
            for k, v in (
                ("DCGM_FI_DEV_GPU_UTIL", round(65 + 17 * math.sin(t / 22))),
                ("DCGM_FI_DEV_FB_USED", 58624),
                ("DCGM_FI_DEV_FB_FREE", 23296),
            )
        ),
    }
    return (
        httpx.Response(200, text=metrics[path] + "\n")
        if path in metrics
        else httpx.Response(404)
    )
