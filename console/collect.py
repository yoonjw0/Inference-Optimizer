"""Pull inventory and resource metrics from explicitly registered services."""

import asyncio
import json
import math
import os
from time import monotonic, time
from urllib.parse import urlsplit
from urllib.parse import urlencode
import httpx
from prometheus_client.parser import text_string_to_metric_families


def address(value):
    p = urlsplit(value)
    if (
        p.scheme not in {"http", "https"}
        or not p.hostname
        or p.username
        or p.password
        or p.query
        or p.fragment
    ):
        raise ValueError(
            "HTTP(S) URL을 입력하세요. 인증 정보는 연결 별칭으로 지정합니다."
        )
    _ = p.port
    return value.rstrip("/")


def credentials(target):
    name = target.get("credential")
    if not name:
        return {}
    item = json.loads(os.getenv("INFERENCE_OPTIMIZER_CREDENTIALS") or "{}").get(name)
    if not item or address(item["base"]) != target["base"]:
        raise ValueError("연결 별칭과 허용된 API 주소가 일치하지 않습니다.")
    if target["provider"] == "anthropic":
        return {"x-api-key": item["key"], "anthropic-version": "2023-06-01"}
    return {"Authorization": "Bearer " + item["key"]}


async def read(client, url, headers=None):
    async with client.stream("GET", url, headers=headers or {}, timeout=4) as r:
        r.raise_for_status()
        data = bytearray()
        async for chunk in r.aiter_bytes():
            data.extend(chunk)
            if len(data) > 8_000_000:
                raise ValueError("응답 크기 제한 초과")
    return data


def samples(data):
    return [
        s
        for f in text_string_to_metric_families(data.decode())
        for s in f.samples
        if math.isfinite(s.value)
    ]


def resources(rows):
    result = {}

    def vals(name):
        return [s for s in rows if s.name == name]

    for metric, field, factor in [
        ("vllm:num_requests_running", "running", 1),
        ("vllm:num_requests_waiting", "waiting", 1),
        ("vllm:kv_cache_usage_perc", "kv", 100),
        ("sglang:num_queue_reqs", "waiting", 1),
        ("sglang:num_running_reqs", "running", 1),
    ]:
        v = vals(metric)
        if v:
            result[field] = round(
                (max if field == "kv" else sum)(s.value for s in v) * factor, 2
            )
    cpu = vals("node_cpu_seconds_total")
    if cpu:
        result["cores"] = len({s.labels.get("cpu") for s in cpu})
        ticks = [s for s in cpu if s.labels.get("mode") not in ("guest", "guest_nice")]
        result["cpu_ticks"] = [
            sum(s.value for s in ticks),
            sum(s.value for s in ticks if s.labels.get("mode") == "idle"),
        ]
    for name, key in [
        ("node_memory_MemTotal_bytes", "ram_gib"),
        ("node_memory_MemAvailable_bytes", "ram_available_gib"),
    ]:
        if vals(name):
            result[key] = round(vals(name)[0].value / 2**30, 2)
    if vals("node_uname_info"):
        result["arch"] = vals("node_uname_info")[0].labels.get("machine")
    devices = {}
    for name, field in [
        ("DCGM_FI_DEV_GPU_UTIL", "util"),
        ("DCGM_FI_DEV_FB_USED", "used_mib"),
        ("DCGM_FI_DEV_FB_FREE", "free_mib"),
    ]:
        for s in vals(name):
            if s.value < 0 or s.value > 2**32 or (field == "util" and s.value > 100):
                continue
            gpu = devices.setdefault(
                s.labels.get("UUID") or s.labels.get("gpu", "0"),
                {"name": s.labels.get("modelName", "GPU")},
            )
            gpu[field] = s.value
    if devices:
        result["gpus"] = list(devices.values())
        utils = [g["util"] for g in devices.values() if "util" in g]
        if utils:
            result["gpu_util"] = round(sum(utils) / len(utils), 1)
    return result


CATALOG_GRACE_SECONDS = 120


def cached_catalog(sample, now):
    if sample.get("status") == "online":
        catalog = {"models": sample["models"], "at": sample["at"]}
    else:
        catalog = sample.get("last_catalog")
    if catalog and 0 <= now - catalog["at"] < CATALOG_GRACE_SECONDS:
        return catalog
    return None


async def collect(client, target, previous):
    base = target["base"]
    root = base.removesuffix("/v1")
    data = dict(at=time(), status="offline", models=[], issues=[])
    observations = {
        "catalog": "failed",
        "gpu": "not_exposed" if target["kind"] == "api" else "not_configured",
    }
    data["observations"] = observations
    try:
        headers = credentials(target)
        start = monotonic()
        body = json.loads(await read(client, base + "/models", headers))
        models = body["data"]
        if not isinstance(models, list):
            raise ValueError("모델 목록 형식 오류")
        if target["provider"] == "anthropic":
            while body.get("has_more") and body.get("last_id") and len(models) < 5000:
                query = urlencode({"after_id": body["last_id"], "limit": 100})
                page = json.loads(
                    await read(client, base + "/models?" + query, headers)
                )
                if not page["data"] or page.get("last_id") == body.get("last_id"):
                    break
                models.extend(page["data"])
                body = page
        if not all(
            isinstance(m, dict) and isinstance(m.get("id"), str) for m in models
        ):
            raise ValueError("모델 ID 형식 오류")
        observations["catalog"] = "observed"
        data.update(
            status="online",
            latency=round((monotonic() - start) * 1000, 1),
            models=[entry["id"] for entry in models],
            more_models=bool(body.get("has_more")),
        )
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
        msg = (
            f"HTTP {e.response.status_code}"
            if isinstance(e, httpx.HTTPStatusError)
            else type(e).__name__
        )
        data["issues"].append("models · " + msg)
        transient = isinstance(e, (httpx.TimeoutException, httpx.NetworkError)) or (
            isinstance(e, httpx.HTTPStatusError)
            and (e.response.status_code in (408, 429) or e.response.is_server_error)
        )
        if transient and target["provider"] == "openai":
            catalog = cached_catalog(previous, data["at"])
            if catalog:
                data["last_catalog"] = catalog
        headers = {}
    if target["kind"] == "api":
        return data
    owner = {m.get("owned_by") for m in models} if data["status"] == "online" else set()
    urls = dict(engine=root + "/metrics", version=root + "/version")
    urls.update({k: target[k] for k in ("node", "gpu") if target.get(k)})

    async def probe(key, url):
        try:
            content = await read(
                client, url, headers if key in ("engine", "version") else None
            )
            if key == "version":
                version = json.loads(content).get("version")
                if version:
                    data["version"] = str(version)
            else:
                rows = samples(content)
                if key == "engine":
                    names = [s.name for s in rows]
                    for prefix, label in [("vllm:", "vLLM"), ("sglang:", "SGLang")]:
                        if any(n.startswith(prefix) for n in names):
                            data["framework"] = label
                values = resources(rows)
                if key == "gpu":
                    observations["gpu"] = "no_samples"
                data.update(values)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            if key == "gpu":
                observations["gpu"] = "failed"
            data["issues"].append(key + " · 수집 불가")

    await asyncio.gather(*(probe(k, u) for k, u in urls.items()))
    if data.get("gpus"):
        observations["gpu"] = "observed"
    if "framework" not in data and "vllm" in owner:
        data["framework"] = "vLLM"
    if "framework" not in data and not owner.intersection({"vllm", "sglang"}):
        try:
            ps = json.loads(await read(client, root + "/api/ps", headers))["models"]
            if isinstance(ps, list) and all(
                isinstance(m, dict) and "name" in m for m in ps
            ):
                data.update(framework="Ollama", resident_models=[m["name"] for m in ps])
                try:
                    data["version"] = str(
                        json.loads(await read(client, root + "/api/version", headers))[
                            "version"
                        ]
                    )
                except (httpx.HTTPError, ValueError, KeyError, TypeError):
                    pass
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            pass
    if data.get("cpu_ticks") and previous.get("cpu_ticks"):
        total, idle = [a - b for a, b in zip(data["cpu_ticks"], previous["cpu_ticks"])]
        if total > 0 and 0 <= idle <= total:
            data["cpu_pct"] = round(100 * (1 - idle / total), 1)
    return data
