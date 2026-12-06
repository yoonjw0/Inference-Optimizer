"""Transport-only fixtures; run with unittest discovery in tests/."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import URLError

from samples.enterprise.holdout import __main__ as holdout


class SharedModelRegression(unittest.TestCase):
    def test_same_route_or_deployment_id_cannot_compare_two_weights(self):
        config = json.loads((holdout.HERE / "q4-config.json").read_text())
        original = config["models"]["text"]
        candidate = {**original, "checkpoint": "other-weights", "base": original["base"] + "/"}
        with self.assertRaisesRegex(ValueError, "same endpoint"):
            holdout.run(config, candidate, None)
        candidate["base"] = "http://localhost:20000/v1"
        with self.assertRaisesRegex(ValueError, "deployment_id"):
            holdout.run(config, candidate, None)

    def test_paired_replay(self):
        cases = [json.loads(s) for s in (holdout.HERE / "cases.jsonl").read_text().splitlines()]
        by_question = {c["question"]: c for c in cases}
        config = json.loads((holdout.workflow.HERE / "config.json").read_text())
        candidate = {**config["models"]["text"], "revision": "a" * 40, "name": "candidate"}

        def prepare(folder, _):
            for doc in (holdout.HERE / "documents").glob("*.md"):
                (folder / doc.name).write_bytes(doc.read_bytes())
            for name in holdout.PHOTOS:
                (folder / name).write_bytes(b"fixture")
            return {}

        for variant, expected in [("ok", "passed_holdout"), ("wrong-source", "quality_regression"), ("unavailable", "hold")]:
            def serve(request, **kwargs):
                body = json.loads(request.data)
                prompt = body["messages"][0]["content"]
                if isinstance(prompt, list):
                    reply = "An object is visible."
                else:
                    case = by_question[prompt.split("\nQuestion: ")[-1]]
                    answer, source = case["answer"], case["source"]
                    if body["model"] == "candidate" and case["id"] == "B-I02":
                        if variant == "wrong-source":
                            source = "another.png"
                        if variant == "unavailable":
                            raise URLError("fixture offline")
                    reply = json.dumps({"answer": answer, "source": source})
                return io.BytesIO(json.dumps({"choices": [{"message": {"content": reply}}]}).encode())

            with self.subTest(variant=variant), TemporaryDirectory() as d, patch.object(holdout, "prepare", prepare), patch.object(holdout, "urlopen", serve):
                out = Path(d) / "run"
                self.assertEqual(holdout.run(config, candidate, out), expected)
                rows = [json.loads(s) for s in (out / "requests.jsonl").read_text().splitlines()]
                self.assertEqual(len(rows), 2 * len(cases))
                self.assertEqual(len({r["trace_id"] for r in rows}), len(rows))
                self.assertEqual(sum(r["status"] == "fault_contained" for r in rows), 6)
                self.assertTrue(all(s["trace_id"] == r["trace_id"] for r in rows for s in r["spans"]))
