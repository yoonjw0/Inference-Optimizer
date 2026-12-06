"""Controlled metric records exercise the verdict; they are not GPU benchmark results."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from optimizer.investigation import investigate, RECIPES, METRICS
from optimizer.engine import PROFILES
from optimizer.cli import parser, run_sweep


def trial(folder, profile, latency, correct=(True,False), backend="live"):
    folder.mkdir()
    manifest=dict(backend=backend,model="test-model",device_label="test-device",engine_label="test-engine",
                  revision="test-revision",gpu=None,scenario="prefix",qa_workers=1,qa_count=2,qps=1,
                  warmup=0,cases_sha="fixture",corpus_sha="fixture",code_sha="fixture",profile=profile,faq_workers=0)
    summary=dict(qa_quality=sum(correct)/2,qa_ttft_samples=2,qa_count=2,qa_p95_ttft_ms=latency,
                 valid_faq_per_minute=0,errors=0)
    for name,value in [("manifest",manifest),("summary",summary)]:
        (folder/(name+".json")).write_text(json.dumps(value))
    rows=[dict(mode="qa",case_id="Q"+str(i),schedule_index=i,valid=c,turn=i+1,trace_id=profile+str(i),
               ttft_ms=latency if i else 10,tpot_ms=latency/2,e2e_ms=2*latency) for i,c in enumerate(correct)]
    (folder/"requests.jsonl").write_text("".join(json.dumps(r)+"\n" for r in reversed(rows)))


class InvestigationTest(unittest.TestCase):
    def test_unchanged_total_quality_can_hide_regression(self):
        with TemporaryDirectory() as temp:
            a,b=[Path(temp)/s for s in ["a","b"]]
            trial(a,"baseline",100)
            trial(b,"apc",75,correct=(False,True))
            result=investigate("prefix-cache",[(a,b)],min_quality=.5)
            self.assertEqual(result["verdict"],"rejected")
            row=result["repetitions"][0]
            self.assertEqual(row["improvement_pct"],25)
            self.assertEqual(row["regressions"][0]["before_trace"],"baseline0")
            self.assertIn("paired_qa_regression",row["reasons"])

    def test_measured_regression_wins_over_missing_latency(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for backend in ("live", "fixture"):
                with self.subTest(backend=backend):
                    pairs = []
                    for repeat in range(2):
                        before = root / f"{backend}-{repeat}-before"
                        after = root / f"{backend}-{repeat}-after"
                        trial(before, "baseline", 100, correct=(True, True), backend=backend)
                        trial(after, "apc", 75, correct=(repeat == 0, True), backend=backend)
                        summary = json.loads((after / "summary.json").read_text())
                        summary.update(qa_p95_ttft_ms=None, qa_ttft_samples=0)
                        (after / "summary.json").write_text(json.dumps(summary))
                        pairs.append((before, after))
                    decision = investigate("prefix-cache", pairs)
                    self.assertEqual(decision["repetitions"][0]["outcome"], "inconclusive")
                    self.assertEqual(decision["verdict"], "rejected" if backend == "live" else "inconclusive")
                    self.assertEqual(decision["controls"]["cases_sha"], "fixture")
                    self.assertTrue(decision["retest"])

    def test_incomplete_response_with_missing_timing_is_not_measured_quality(self):
        with TemporaryDirectory() as temp:
            before, after = [Path(temp) / role for role in ("before", "after")]
            trial(before, "baseline", 100, correct=(True, True))
            trial(after, "apc", 75, correct=(False, True))
            path = after / "requests.jsonl"
            rows = list(map(json.loads, path.read_text().splitlines()))
            next(row for row in rows if not row["valid"])["error"] = "connection timeout"
            path.write_text("".join(json.dumps(row) + "\n" for row in rows))
            summary = json.loads((after / "summary.json").read_text())
            summary.update(errors=1, qa_p95_ttft_ms=None, qa_ttft_samples=1)
            (after / "summary.json").write_text(json.dumps(summary))
            decision = investigate("prefix-cache", [(before, after)])
            self.assertEqual(decision["verdict"], "inconclusive")
            self.assertFalse(decision["repetitions"][0]["measured_quality_regression"])
            self.assertIn("오류", decision["retest"])

    def test_controlled_repeats_and_invalid_pair(self):
        with TemporaryDirectory() as temp:
            a,b,c,d=[Path(temp)/s for s in "abcd"]
            for p in [a,c]:
                trial(p,"baseline",100,correct=(True,True))
            for p in [b,d]:
                trial(p,"apc",75,correct=(True,True))
            result=investigate("prefix-cache",[(a,b),(c,d)])
            self.assertEqual(result["verdict"],"consistent_improvement")
            with self.assertRaises(ValueError):
                investigate("prefix-cache",[(a,b),(a,b)])
            m=json.loads((d/"manifest.json").read_text());m["qps"]=99
            (d/"manifest.json").write_text(json.dumps(m))
            with self.assertRaisesRegex(ValueError,"qps"):
                investigate("prefix-cache",[(c,d)])

    def test_suite_catalog_and_fixture(self):
        self.assertEqual(len({r["area"] for r in RECIPES}),6)
        for r in RECIPES:
            self.assertIn(r["metric"],METRICS)
            for profile in r.get("profiles",[]):
                self.assertIn(profile,PROFILES)
        with TemporaryDirectory() as temp:
            root=Path(temp)/"sweep"
            args=parser().parse_args(["sweep","--count","2","--qps","20","--workers","0","1","--out",str(root)])
            self.assertIsNone(run_sweep(args)["best_in_this_set"])
            self.assertTrue((root/"decision.md").exists())
            self.assertTrue((root/"decision.json").exists())
            a,b=[Path(temp)/s for s in "ab"]
            trial(a,"baseline",100,backend="fixture");trial(b,"apc",75,backend="fixture")
            self.assertEqual(investigate("prefix-cache",[(a,b)])["verdict"],"inconclusive")
