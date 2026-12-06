import json
import unittest
from collections import Counter
from hashlib import sha256

from samples.enterprise.holdout.__main__ import HERE, correct, source_matches
from samples.enterprise.holdout.office_report import read_rows, report
from samples.enterprise.__main__ import document_folder


class OfficeAgents(unittest.TestCase):
    def test_dual_citation_requires_both_distinct_files(self):
        case = {"source": "SOP.md|AP701.md"}
        self.assertTrue(source_matches(case, {"source": "AP701.md | SOP.md"}))
        for wrong in ("AP701.md", "SOP.md|SOP.md", "SOP.md|AP702.md", None):
            self.assertFalse(source_matches(case, {"source": wrong}))

    def test_workload_and_traces(self):
        suite = HERE / "office-v3"
        run = HERE.parent / "evidence/office-v3"
        cases = {c["id"]: c for c in read_rows(suite / "cases.jsonl")}
        config = json.loads((suite / "agents.json").read_text())
        summary = json.loads((run / "summary.json").read_text())
        self.assertEqual(config["agents"], summary["agent_definitions"])
        self.assertEqual(sha256((suite / "cases.jsonl").read_bytes()).hexdigest(), summary["case_sha256"])
        self.assertEqual(set(config["agents"]), {c["agent"] for c in cases.values()})
        seen = Counter()
        for row in read_rows(run / "requests.jsonl"):
            case = cases[row["case_id"]]
            seen[(row["case_id"], row["arm"])] += 1
            self.assertEqual(case["agent"], row["agent"])
            if case.get("fault_stage"):
                self.assertEqual(row["status"], "fault_contained")
                continue
            self.assertEqual(row["status"] == "correct", correct(case, row))
            if case.get("kind") == "decision":
                folder = document_folder(config, case["agent"])
                expected = set(case["source"].split("|"))
                self.assertTrue(expected <= set(row["spans"][0]["sources"]))
                self.assertTrue(all((folder / name).exists() for name in expected))
        self.assertEqual(seen, {(i,a): 1 for i in cases for a in ("baseline","candidate")})
        html = report(run)
        self.assertEqual(html.count('data-panel="'), len(config["agents"]))
