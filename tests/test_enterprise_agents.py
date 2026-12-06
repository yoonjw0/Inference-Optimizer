import json
from collections import Counter
from statistics import median
import unittest

from samples.enterprise.__main__ import CASES, HERE, grade


class EnterpriseEvidenceTests(unittest.TestCase):
    def test_each_summary_can_be_rebuilt_from_the_requests(self):
        for change in ("caption-prompt", "caption-cache"):
            folder = HERE / "evidence" / change
            summary = json.loads((folder / "summary.json").read_text())
            rows = [json.loads(line) for line in (folder / "requests.jsonl").read_text().splitlines()]
            by_trace = {row["trace_id"]: row for row in rows}
            self.assertEqual(len(by_trace), 12)
            for mode in ("as_is", "to_be"):
                arm = [row for row in rows if row["mode"] == mode]
                self.assertEqual(len(arm), summary[mode]["requests"])
                valid = sum(grade(CASES[row["case"] - 1], row) for row in arm)
                self.assertEqual(valid, summary[mode]["valid"])
                spans = [span for row in arm for span in row["spans"]]
                calls = Counter(span["stage"] for span in spans if "model" in span)
                self.assertEqual(calls, summary[mode]["calls"])
                self.assertEqual(round(median(row["e2e_ms"] for row in arm), 1), summary[mode]["median_e2e_ms"])
                for row in arm:
                    for span in row["spans"]:
                        self.assertEqual(span["trace_id"], row["trace_id"])
                        if span["stage"] == "reuse_caption":
                            origin = by_trace[span["source_trace"]]
                            self.assertEqual((origin["repeat"], origin["mode"]), (row["repeat"], mode))
                            self.assertTrue(any(s["stage"] == "describe_image" for s in origin["spans"]))

    def test_allowance_requires_the_amount_and_its_source(self):
        case = CASES[0]
        self.assertFalse(grade(case, {"answer": "180000원", "source": case[5]}))
        self.assertFalse(grade(case, {"answer": "80000원", "source": "other.md"}))
        self.assertTrue(grade(case, {"answer": "80,000원", "source": case[5]}))
