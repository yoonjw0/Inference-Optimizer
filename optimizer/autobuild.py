"""Portable, evidence-linked serving configurations for Inference-Optimizer."""
import hashlib
import json
import re
from pathlib import Path

from optimizer.engine import PROFILES, plan, REVISIONS
from optimizer.investigation import recipe_for

FORMAT = "inference-optimizer.autobuild/v1"
PASS = {"consistent_improvement", "single_run_improvement"}


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(data).hexdigest()


def config_for(profile, native=False, revision=None):
    model = plan(profile, "main")["model"]
    return plan(profile, revision or REVISIONS[model], native)


def spec(config):
    """A portable engine spec excludes host addressing and transient container identity."""
    if config["profile"] not in PROFILES or not re.fullmatch(r"[0-9a-f]{40}", config["revision"]):
        raise ValueError("Invalid profile or model revision")
    docker = config_for(config["profile"], revision=config["revision"])
    if "argv" in config:
        expected = config_for(config["profile"], config["image"] is None, config["revision"])
        if any(config[k] != expected[k] for k in ("model","engine","image","argv")):
            raise ValueError("Measured engine plan differs from the pinned profile")
    return {k: docker[k] for k in ("model", "revision", "engine", "image", "profile")} | {
        "engine_args": docker["argv"][docker["argv"].index(docker["image"])+1:]}


def make_build(decision, configs, settings, manifests):
    if decision["verdict"] not in PASS or not manifests or any(m["backend"]!="live" for m in manifests):
        raise ValueError("Autobuild requires an improvement from live paired trials")
    ref, cand = configs
    case = recipe_for(decision["recipe"])
    if case.get("profiles") != [ref["profile"], cand["profile"]]:
        raise ValueError("Recipe profiles do not match the plans")
    for m in manifests:
        if (m["profile"],m["model"],m["revision"],m["engine_label"]) != (
                cand["profile"],cand["model"],cand["revision"],cand["engine"]):
            raise ValueError("Measurement and serving configuration disagree")
    m = manifests[0]
    payload = dict(format=FORMAT, recipe=case["id"], baseline=spec(ref), candidate=spec(cand),
                   workload=settings, datasets={k:m[k] for k in ("cases_sha","corpus_sha")},
                   source=dict(device=m["device_label"],gpu=m["gpu"],code_sha=m["code_sha"],
                               runtime="native" if cand["image"] is None else "docker"),
                   evidence=dict(verdict=decision["verdict"], metric=decision["metric"],
                                 pairs=len(decision["repetitions"]), improvement_pct=decision["median_improvement_pct"],
                                 decision_sha256=digest(decision)),
                   guards=dict(factor=decision["ttft_factor"],min_quality=decision["min_quality"]))
    return {"sha256":digest(payload),"build":payload}


def read_build(path):
    envelope = json.loads(Path(path).read_text())
    try:
        return validate(envelope)
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError("Malformed Autobuild document") from error


def validate(envelope):
    payload = envelope["build"]
    if envelope["sha256"] != digest(payload) or payload.get("format") not in (FORMAT, "pit-droid.autobuild/v1"):
        raise ValueError("Invalid Autobuild format or content checksum")
    if payload["evidence"]["verdict"] not in PASS:
        raise ValueError("Build lacks a passing verdict")
    profiles = []
    for role in ("baseline","candidate"):
        item=payload[role]
        if item != spec(item):
            raise ValueError(f"{role} no longer matches the installed engine definition")
        profiles.append(item["profile"])
    if recipe_for(payload["recipe"]).get("profiles") != profiles:
        raise ValueError("Recipe and pinned configuration differ")
    return payload
