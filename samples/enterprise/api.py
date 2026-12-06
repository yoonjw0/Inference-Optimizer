"""Local API for the two sample agents. Uses the same workflow as the CLI."""
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from optimizer.agent import Index, ROOT
from .__main__ import HERE, execute


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=3000)
    query: str | None = Field(default=None, min_length=1, max_length=200)
    image: str | None = None


@asynccontextmanager
async def lifespan(app):
    config_path = Path(os.getenv("INFERENCE_OPTIMIZER_SAMPLE_CONFIG", HERE / "config.json"))
    app.state.config = json.loads(config_path.read_text())
    app.state.index = Index(ROOT / "samples/benchmark/documents")
    try:
        yield
    finally:
        app.state.index.close()


app = FastAPI(title="Inference-Optimizer · Sample agents", lifespan=lifespan)


@app.get("/agents")
def inventory():
    config = app.state.config
    fields = ("name", "checkpoint", "revision")
    models = {
        role: {key: model[key] for key in fields}
        for role, model in config["models"].items()
    }
    return {"agents": config["agents"], "models": models}


@app.post("/agents/{name}/ask")
def ask(name: Literal["policy-qa", "inspection"], q: Question):
    idx = app.state.index
    if q.image and (q.image not in idx.docs or idx.docs[q.image][1] is None):
        raise HTTPException(400, "Select an image in the sample corpus.")
    if name == "inspection" and not q.image:
        raise HTTPException(400, "Inspection requires an image.")
    request = (name, q.question, q.query or q.question, q.image)
    result = execute(app.state.config, idx, request, None)
    if result.get("error"):
        raise HTTPException(502, detail=result)
    return result
