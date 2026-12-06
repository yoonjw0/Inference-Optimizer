"""Check session ownership and validate the shared trial examples."""
import json
import os
from pathlib import Path
import subprocess

from jsonschema import Draft202012Validator

ROOT = Path("contracts/v1")
SCOPE = {
    "b": ("samples/enterprise/", "cases/", "tests/test_enterprise"),
    "d": ("recipes.json", "tuning.py", "engine.py", "engine_bench.py", "bench.py",
          "docs/catalog.md", "docs/subscriptions.md", "docs/gpu/", "tests/test_gpu"),
}


def allowed(path, rule):
    if rule.endswith("/"):
        return path.startswith(rule)
    if rule.startswith("tests/"):
        return Path(path).parent == Path("tests") and Path(path).name.startswith(Path(rule).name)
    return path == rule


def check_scope():
    branch = os.environ.get("REVIEW_BRANCH", "")
    parts = branch.split("/")
    if len(parts) < 2 or parts[0] != "session":
        return
    role = parts[1]
    if role not in {"a", *SCOPE}:
        raise ValueError(f"Unknown session branch: {branch}")
    if role == "a":
        return
    paths = subprocess.check_output([
        "git", "diff", "--no-renames", "--name-only", "-z",
        os.environ["REVIEW_BASE"] + "..." + os.environ["REVIEW_HEAD"],
    ]).decode().split("\0")
    outside = [p for p in paths if p and not any(allowed(p, rule) for rule in SCOPE[role])]
    if outside:
        raise ValueError(f"Session {role} requests shared files: {outside}")


def verify_measured(record):
    folder = Path("samples/enterprise/evidence/caption-cache")
    summary = json.loads((folder / "summary.json").read_text())
    assert record["evidence"] == "measured"
    assert summary["verdict"] == "candidate_passed_sample"
    assert record["changed_variable"] == summary["change"]
    assert record["workload_sha256"] == summary["workload_sha256"]
    rows = [json.loads(line) for line in (folder / "requests.jsonl").read_text().splitlines()]
    by_id = {row["trace_id"]: row for row in rows}
    used = []
    for pair in record["pairs"]:
        for side, mode in (("baseline", "as_is"), ("candidate", "to_be")):
            observation = pair[side]
            row = by_id[observation["trace_id"]]
            used.append(row["trace_id"])
            assert (row["mode"], row["valid"]) == (mode, pair[side + "_pass"])
            assert pair["case_id"] == f"{row['case']}/{row['repeat']}"
            assert observation["agent_version"] == row["agent"] + "@sample-v1"
            assert observation["steps"] == [
                {"step": span["stage"], "deployment_id": span["model"] + "@" + span["revision"]}
                for span in row["spans"] if "model" in span
            ]
    assert sorted(used) == sorted(row["trace_id"] for row in rows)


def validate():
    schema = json.loads((ROOT / "trial-decision.schema.json").read_text())
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    for name in ("pass", "reject", "hold"):
        record = json.loads((ROOT / f"examples/{name}.json").read_text())
        validator.validate(record)
        assert record["verdict"] == name
        pairs = record["pairs"]
        assert len({p["case_id"] for p in pairs}) == len(pairs)
        for pair in pairs:
            assert pair["baseline"]["agent_version"] == pair["candidate"]["agent_version"]
            assert pair["baseline"]["trace_id"] != pair["candidate"]["trace_id"]
        if name == "pass":
            verify_measured(record)
            assert pairs and all(p["candidate_pass"] for p in pairs)
        if name == "reject":
            assert any(p["baseline_pass"] and not p["candidate_pass"] for p in pairs)


if __name__ == "__main__":
    check_scope()
    validate()
    print("Session ownership and decision contract passed.")
