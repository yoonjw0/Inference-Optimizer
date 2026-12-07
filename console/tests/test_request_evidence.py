import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from console.request_evidence import review


class RequestReviewTest(unittest.TestCase):
    def test_regression_matches_trace_when_one_question_is_replayed(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for arm in ("baseline", "candidate"):
                folder = root / arm
                folder.mkdir()
                rows = [dict(mode="qa", case_id="Q", schedule_index=i, trace_id=f"{arm}-{i}",
                             turn=i + 1, sources=["D"], question="질문", e2e_ms=i + 1,
                             answer={"answer":str(i), "source":"D"}, valid=True) for i in range(2)]
                if arm == "candidate":
                    rows[0]["valid"] = False
                (folder / "requests.jsonl").write_text("\n".join(map(json.dumps, reversed(rows))))
                (folder / "manifest.json").write_text('{"scenario":"rotated"}')
            result = {"regressions":[{"case_id":"Q", "before_trace":"baseline-0", "after_trace":"candidate-0"}]}
            evidence = review(root, result, root / "absent")
            drop, = evidence["regressions"]
            self.assertEqual(drop["candidate"]["trace"], "candidate-0")
            self.assertFalse(drop["candidate"]["valid"])
            self.assertEqual(evidence["slow"][0]["candidate"]["trace"], "candidate-1")
            self.assertEqual(evidence["slow"][0]["stages"], {})
            self.assertFalse(evidence["slow"][0]["prefix_candidate"])

    def test_backfills_original_prompt_only_for_the_archived_workload(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / "baseline"
            base.mkdir()
            row = dict(mode="qa", case_id="TRV00-3", trace_id="demo", e2e_ms=2)
            (base / "requests.jsonl").write_text(json.dumps(row))
            manifest = base / "manifest.json"
            manifest.write_text(json.dumps({
                "scenario": "prefix",
                "cases_sha": "71a557513bdf7fb7f40db9f9fb52b9ce5170b42128b82cedd4da8903c568543e",
            }))
            self.assertEqual(review(root, {}, root)["slow"][0]["question"], "TRV00의 분실증빙 값만 알려줘.")
            manifest.write_text('{"scenario":"prefix","cases_sha":"custom"}')
            self.assertIsNone(review(root, {}, root)["slow"][0]["question"])
