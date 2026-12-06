import json
import unittest
from hashlib import sha256
from pathlib import Path

from samples.enterprise.holdout.__main__ import answer_matches
from samples.enterprise.holdout.field_report import SUITE, render

RUN = Path("samples/enterprise/evidence/field-v2")


class FieldEvidence(unittest.TestCase):
    def test_paired_sources_and_measured_grades(self):
        cases = {c["id"]: c for c in map(json.loads, (SUITE / "cases.jsonl").read_text().splitlines())}
        for left, right in (("F17", "F29"), ("R41", "R58")):
            for i in (1, 2, 3):
                a, b = (cases[f"{key}-{i}"] for key in (left, right))
                self.assertEqual(a["question"], b["question"])
                self.assertEqual(a["answer"] == b["answer"], i == 3)
        rows = list(map(json.loads, (RUN / "requests.jsonl").read_text().splitlines()))
        self.assertEqual({(c, arm) for c in cases for arm in ("baseline", "candidate")},
                         {(r["case_id"], r["arm"]) for r in rows})
        self.assertEqual(len(rows), len({r["trace_id"] for r in rows}))
        for row in rows:
            c = cases[row["case_id"]]
            if c.get("fault_stage"):
                self.assertTrue(row["fault_injected"])
                self.assertEqual(row["spans"][-1]["stage"], c["fault_stage"])
            else:
                self.assertEqual(row["answer_match"], answer_matches(c, row))
                self.assertEqual(row["source_match"], row.get("source") == c["source"])
        summary = json.loads((RUN / "summary.json").read_text())
        for filename, digest in summary["corpus_sha256"].items():
            self.assertEqual(sha256((SUITE / "inputs" / filename).read_bytes()).hexdigest(), digest)
        self.assertEqual(summary["case_sha256"], sha256((SUITE / "cases.jsonl").read_bytes()).hexdigest())
        self.assertEqual((RUN / "review.html").read_text(), render(RUN))
