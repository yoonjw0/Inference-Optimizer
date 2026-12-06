"""Local API for the two sample agents. Uses the same workflow as the CLI."""
from contextlib import ExitStack, asynccontextmanager, closing
import json
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from optimizer.agent import Index
from .__main__ import HERE, document_folder, execute


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=3000)
    query: str | None = Field(default=None, min_length=1, max_length=200)
    image: str | None = None


@asynccontextmanager
async def lifespan(app):
    config_path = Path(os.getenv("INFERENCE_OPTIMIZER_SAMPLE_CONFIG", HERE / "config.json"))
    app.state.config = json.loads(config_path.read_text())
    with ExitStack() as stack:
        folders = {name: document_folder(app.state.config, name) for name in app.state.config["agents"]}
        indexes = {folder: stack.enter_context(closing(Index(folder))) for folder in set(folders.values())}
        app.state.indexes = {name: indexes[folder] for name, folder in folders.items()}
        yield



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
def ask(name: str, q: Question):
    if name not in app.state.indexes:
        raise HTTPException(404, "Unknown agent")
    idx = app.state.indexes[name]
    if q.image and (q.image not in idx.docs or idx.docs[q.image][1] is None):
        raise HTTPException(400, "Select an image in the sample corpus.")
    if "vision" in app.state.config["agents"][name]["steps"] and not q.image:
        raise HTTPException(400, "Inspection requires an image.")
    request = (name, q.question, q.query or q.question, q.image)
    result = execute(app.state.config, idx, request, None)
    if result.get("error"):
        raise HTTPException(502, detail=result)
    return result
