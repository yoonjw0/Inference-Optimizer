"""Validate trial decisions against their schema and recorded requests."""
import json
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path("contracts/v1")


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


def verify_holdout(validator):
    folder = Path("samples/enterprise/evidence/shared-text-holdout")
    record = json.loads((folder / "decision.json").read_text())
    validator.validate(record)
    assert record["verdict"] == "reject" and record["evidence"] == "measured"
    rows = [json.loads(line) for line in (folder / "requests.jsonl").read_text().splitlines()]
    quality = [row for row in rows if not row["fault_injected"]]
    by_trace = {row["trace_id"]: row for row in quality}
    used = []
    for pair in record["pairs"]:
        for arm in ("baseline", "candidate"):
            observation = pair[arm]
            row = by_trace[observation["trace_id"]]
            used.append(row["trace_id"])
            assert (row["case_id"], row["arm"]) == (pair["case_id"], arm)
            assert observation["steps"] == row["steps"]
            assert observation["agent_version"] == row["agent_version"]
            assert pair[arm + "_pass"] == (row["status"] == "correct")
    assert sorted(used) == sorted(row["trace_id"] for row in quality)
    assert any(pair["baseline_pass"] and not pair["candidate_pass"] for pair in record["pairs"])


def validate():
    schema = json.loads((ROOT / "trial-decision.schema.json").read_text())
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    verify_holdout(validator)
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
    validate()
    print("Trial decision schema and trace checks passed.")
