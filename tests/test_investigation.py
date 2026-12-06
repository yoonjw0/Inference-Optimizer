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
