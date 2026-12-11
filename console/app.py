"""On-prem inference fleet console. Run one ASGI worker per SQLite workspace."""

import asyncio
from contextlib import asynccontextmanager, suppress
import hmac
import os
from pathlib import Path
from time import monotonic, time
from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from console.demo import CONFIG as DEMO, endpoint as demo_endpoint

from console.advisor import converse, diagnose
from console.collect import address, cached_catalog, collect, credentials
from console.mcp_tools import make_mcp
from console.evidence import recorded_review
from console.registry import Registry
from console.trials import Trials
from console.wiki import routes as wiki_routes
from optimizer.investigation import RECIPES
from optimizer.cli import parser
from optimizer.tuning import dispatch

ROOT = Path(__file__).resolve().parent


class Target(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal["api", "server"]
    provider: Literal["openai", "anthropic"] = "openai"
    base: str
    auto_exporters: bool = True
    credential: str = ""
    node: str = ""
    gpu: str = ""
    token_field: Literal["max_tokens", "max_completion_tokens"] = (
        "max_completion_tokens"
    )


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=6000)


class Chat(BaseModel):
    target: str
    model: str | None = None
    text: str = Field(min_length=1, max_length=4000)
    history: list[Turn] = Field(default_factory=list, max_length=12)


class Trial(BaseModel):
    model: str
    recipe: str


class Policy(BaseModel):
    model: str
    cap: int | None = Field(ge=1, le=131072)


def public(detail):
    return {
        **detail,
        "target": {k: v for k, v in detail["target"].items() if k != "credential"},
    }


class OperatorNote(BaseModel):
    body: str = Field(min_length=1, max_length=1200)


def create(directory=None, transport=None, polling=True):
    db = Registry(directory)
    trials = Trials(db)
    locks = {}

    async def refresh(key):
        lock = locks.setdefault(key, asyncio.Lock())
        async with lock:
            d = db.current(key)
            client = app.state.demo if d["target"].get("demo") else app.state.client
            sample = await collect(client, d["target"], d["latest"])
            db.record(key, sample)
        return public(db.detail(key))

    interval = max(5, int(os.getenv("INFERENCE_OPTIMIZER_POLL_SECONDS", "30")))

    async def poll():
        while True:
            keys = [t["id"] for t in db.targets()]
            for i in range(0, len(keys), 8):
                await asyncio.gather(
                    *(refresh(k) for k in keys[i : i + 8]), return_exceptions=True
                )
            await asyncio.sleep(interval)

    async def reader(op, key, model):
        if op == "inventory":
            rows = [public(d) for d in db.inventory()]
            return dict(
                targets=rows,
                recipes=[{k: r[k] for k in ("id", "name", "hypothesis", "metric")} for r in RECIPES],
                poll_seconds=interval,
                now=time(),
                agent_model=os.getenv("INFERENCE_OPTIMIZER_AGENT_MODEL")
                if os.getenv("INFERENCE_OPTIMIZER_AGENT_BASE")
                else None,
            )
        if op == "plan":
            if key not in {r["id"] for r in RECIPES}:
                raise ValueError("등록되지 않은 가설입니다.")
            return dispatch(parser().parse_args(["tune", key]))
        d = public(db.detail(key))
        if op == "detail":
            return dict(d, **trials.runner_details(d["target"]), trials=trials.rows(key))
        return diagnose(d, model)

    mcp = make_mcp(reader)
    mcp_app = mcp.streamable_http_app()

    @asynccontextmanager
    async def lifespan(app):
        async with (
            httpx.AsyncClient(
                transport=transport, trust_env=False, follow_redirects=False
            ) as client,
            httpx.AsyncClient(transport=httpx.MockTransport(demo_endpoint)) as demo,
            mcp.session_manager.run(),
        ):
            trials.recover()
            app.state.demo = demo
            app.state.client = client
            task = asyncio.create_task(poll()) if polling else None
            try:
                yield
            finally:
                await trials.close()
                if task:
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task

    app = FastAPI(
        title="Inference-Optimizer",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    app.include_router(wiki_routes(db))

    @app.middleware("http")
    async def access(req, call_next):
        path = req.url.path
        if path.startswith(("/api/", "/mcp", "/v1/")):
            token = os.getenv("INFERENCE_OPTIMIZER_GATEWAY_TOKEN") if path.startswith("/v1/") else None
            if path.startswith("/mcp"):
                token = os.getenv("INFERENCE_OPTIMIZER_MCP_TOKEN")
            secret = token or os.getenv("INFERENCE_OPTIMIZER_ADMIN_TOKEN")
            origin = req.headers.get("origin")
            if origin and urlsplit(origin).netloc != req.headers.get("host"):
                return JSONResponse({"detail": "허용되지 않은 Origin"}, 403)
            local = {"127.0.0.1", "::1", "localhost"}
            local_only = (
                req.client and req.client.host in local and req.url.hostname in local
            )
            auth = req.headers.get("authorization", "")
            if (
                secret
                and not hmac.compare_digest(
                    auth.encode(), ("Bearer " + secret).encode()
                )
            ) or (not secret and not local_only):
                return JSONResponse({"detail": "운영 토큰이 필요합니다."}, 401)
        return await call_next(req)

    @app.exception_handler(ValueError)
    async def bad(req, exc):
        return JSONResponse({"detail": str(exc)}, 400)

    @app.exception_handler(KeyError)
    async def missing(req, exc):
        return JSONResponse({"detail": "등록 대상을 찾을 수 없습니다."}, 404)

    @app.get("/")
    async def index():
        return FileResponse(ROOT / "static/index.html")

    @app.get("/healthz")
    async def health():
        return {"ok": True}

    @app.get("/api/sample-reviews/{sample}")
    def sample_review(sample: Literal["field-v2", "caption-cache"]):
        return recorded_review(sample)

    @app.get("/api/inventory")
    async def inventory():
        return await reader("inventory", None, None)

    @app.post("/api/targets", status_code=201)
    async def register(t: Target):
        cfg = t.model_dump()
        cfg["base"] = address(t.base)
        url = urlsplit(cfg["base"])
        if not url.path.strip("/"):
            cfg["base"] += "/v1"
        if t.kind == "server" and t.auto_exporters:
            host = f"[{url.hostname}]" if ":" in url.hostname else url.hostname
            for k, port in (("node", 9100), ("gpu", 9400)):
                cfg[k] = cfg[k] or f"{url.scheme}://{host}:{port}/metrics"
        if t.kind == "api" and (t.node or t.gpu):
            raise ValueError("호스트 수집기는 추론 서버에 등록하세요.")
        for k in ("node", "gpu"):
            if cfg[k]:
                cfg[k] = address(cfg[k])
        credentials(cfg)
        key = db.register(cfg)
        return await refresh(key)

    @app.post("/api/demo")
    async def demo():
        return await refresh(db.register(DEMO, "demo-gpu"))

    @app.get("/api/targets/{key}")
    async def detail(key: str):
        return {**await reader("detail", key, None), **db.workspace(key)}

    @app.delete("/api/targets/{key}")
    async def remove(key: str):
        db.target(key)
        if any(r["status"] == "running" for r in trials.rows(key)):
            raise ValueError("실행 중인 비교가 끝난 뒤 등록을 해제하세요.")
        db.remove(key)
        return {"removed": key}

    @app.put("/api/targets/{key}/planned/{recipe}")
    async def queue_plan(key: str, recipe: str):
        if recipe not in {r["id"] for r in RECIPES}:
            raise ValueError("등록되지 않은 가설입니다.")
        db.queue_plan(key, recipe)
        return {"recipe": recipe}

    @app.post("/api/targets/{key}/notes", status_code=201)
    async def note(key: str, note: OperatorNote):
        db.note(key, note.body)
        return {"saved": True}

    @app.post("/api/targets/{key}/refresh")
    async def sample(key: str):
        return await refresh(key)

    @app.get("/api/diagnosis/{key}")
    async def diagnosis(key: str, model: str | None = None):
        return await reader("diagnose", key, model)

    @app.get("/api/plans/{recipe}")
    async def plan(recipe: str):
        return await reader("plan", recipe, None)

    @app.post("/api/chat")
    async def chat(q: Chat):
        return await converse(
            app.state.client,
            public(db.detail(q.target)),
            q.model,
            q.text,
            [m.model_dump() for m in q.history],
        )

    @app.post("/api/targets/{key}/trials", status_code=202)
    async def trial(key: str, q: Trial):
        return trials.start(db.detail(key), q.model, q.recipe)

    @app.get("/api/targets/{key}/trials/{job}/{name}")
    async def artifact(key: str, job: str, name: str):
        return FileResponse(trials.artifact(key, job, name), filename=name)

    @app.get("/api/reports/{key}/{job}")
    def performance(key: str, job: str):
        return trials.performance(key, job)

    @app.get("/api/reports/{key}/{job}/requests/{repeat}")
    def request_review(key: str, job: str, repeat: int):
        return trials.request_review(key, job, repeat)

    @app.get("/api/reports/{key}/{job}/regressions/{repeat}/{index}")
    def regression(key: str, job: str, repeat: int, index: int):
        return trials.regression(key, job, repeat, index)

    @app.put("/api/targets/{key}/policy")
    async def policy(key: str, q: Policy):
        d = db.detail(key)
        if d["target"]["provider"] != "openai" or (
            q.cap is not None and q.model not in d["latest"].get("models", [])
        ):
            raise ValueError("현재 목록에 있는 OpenAI 호환 모델을 선택하세요.")
        db.policy(key, q.model, q.cap)
        return {"model": q.model, "cap": q.cap}

    @app.post("/v1/{key}/chat/completions")
    async def gateway(key: str, req: Request):
        body = await req.json()
        if not isinstance(body, dict) or not isinstance(body.get("model"), str):
            raise ValueError("모델을 지정하세요.")
        d = db.current(key)
        t = d["target"]
        model = body["model"]
        latest = d["latest"]
        models = latest.get("models", [])
        if latest.get("last_catalog"):
            catalog = cached_catalog(latest, time())
            models = catalog["models"] if catalog else []
        if t["provider"] != "openai" or model not in models:
            raise ValueError("지원되는 등록 모델을 선택하세요.")
        if body.get("stream"):
            raise ValueError("현재 게이트웨이는 비스트리밍 요청을 지원합니다.")
        cap = d["policies"].get(model)
        if cap:
            field = t["token_field"]
            budgets = [
                body.pop(k)
                for k in ("max_tokens", "max_completion_tokens")
                if k in body
            ]
            if any(type(n) is not int or n < 1 for n in budgets):
                raise ValueError("출력 토큰 수를 확인하세요.")
            body[field] = min([cap, *budgets])
        start = monotonic()
        tokens = 0
        failed = True
        try:
            client = app.state.demo if t.get("demo") else app.state.client
            r = await client.post(
                t["base"] + "/chat/completions",
                headers=credentials(t),
                json=body,
                timeout=120,
            )
            if r.is_error:
                return JSONResponse(
                    {"detail": "모델 API 오류", "upstream_status": r.status_code},
                    r.status_code,
                )
            obj = r.json()
            if not isinstance(obj.get("choices"), list):
                raise ValueError("모델 API 응답 형식 오류")
            tokens = (obj.get("usage") or {}).get("completion_tokens") or 0
            failed = False
            return obj
        except httpx.HTTPError as e:
            raise HTTPException(502, "모델 API 연결 실패") from e
        finally:
            db.usage(key, model, failed, tokens, round((monotonic() - start) * 1000, 1))

    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
    app.mount("/", mcp_app)
    return app
