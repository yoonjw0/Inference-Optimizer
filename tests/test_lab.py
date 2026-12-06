"""Offline regression tests; localhost server only mimics the wire protocol."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from optimizer.agent import ROOT, Index, Trace, image_part, run_agent, stream_chat
from optimizer.analysis_tools import case_report, export_traces
from optimizer.bench import compare, load_rows, run, score, summarize
from optimizer.engine import PROFILES, plan
from optimizer.cli import parser


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'vllm:prefix_cache_queries_total 10\n' if self.path=="/metrics" else b'{}')

    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.captured.append(body)
        self.send_response(200)
        self.end_headers()
        if self.path.endswith("/traces"):
            self.wfile.write(b"{}")
            return
        prompt=body["messages"][-1]["content"]
        blocks=body["messages"][1]["content"]
        if "rescue" in prompt and not any("TRV00V0.md" in str(b) for b in blocks):
            obj={"search":"TRV00V0"}
        elif "bogus" in prompt:
            obj={"answer":"NA","source":"invented"}
        else:
            source=blocks[0]["text"].splitlines()[0][1:-1] if isinstance(blocks,list) else ""
            obj={"answer":"80000원","source":source}
        data=json.dumps(obj)
        for part in ["",data[:5],data[5:]]:
            self.wfile.write(b"data: "+json.dumps({"choices":[{"delta":{"content":part}}]}).encode()+b"\n\n")
        self.wfile.write(b'data: {"choices":[],"usage":{"prompt_tokens":20,"completion_tokens":7}}\n\n')
        if "broken" not in prompt:
            self.wfile.write(b'data: [DONE]\n\n')


class LabTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        cls.s.captured=[]
        cls.thread=threading.Thread(target=cls.s.serve_forever,daemon=True)
        cls.thread.start()
        cls.url=f"http://127.0.0.1:{cls.s.server_port}"
        cls.idx=Index(ROOT/"samples/benchmark/documents")

    @classmethod
    def tearDownClass(cls):
        cls.idx.close()
        cls.s.shutdown()
        cls.s.server_close()
        cls.thread.join()

    def live(self,q,**kw):
        return run_agent(self.idx,q,backend="live",base=self.url+"/v1",model="wire-test",**kw)

    def test_cases_and_negative(self):
        for suite in ["qa","prefix","rotated","unknown","faq"]:
            for c in load_rows(ROOT/"samples/benchmark/cases"/(suite+".jsonl")):
                r=run_agent(self.idx,c["question"],backend="fixture",base="",model="",query=c.get("query"),
                            mode="faq" if suite=="faq" else "qa",history=c.get("history",[]))
                self.assertTrue(score(c,r),c)
                self.assertIsNone(r["ttft_ms"])

    def test_image_bytes_and_abstention(self):
        case=load_rows(ROOT/"samples/benchmark/cases/vision.jsonl")[0]
        r=self.live("picture",image=case["image"])
        blocks=self.s.captured[-1]["messages"][1]["content"]
        self.assertTrue(any(b.get("image_url",{}).get("url","").startswith("data:image/png;base64,") for b in blocks))
        r=run_agent(self.idx,case["question"],backend="fixture",base="",model="",image=case["image"])
        self.assertFalse(score(case,r))
        self.assertTrue(any(s["name"]=="inspect_image" for s in r["spans"]))

    def test_real_http_stream_and_tool_retry(self):
        row=self.live("rescue",query="missing123")
        self.assertIsNone(row["error"])
        self.assertEqual(row["model_calls"],2)
        self.assertEqual(row["completion_tokens"],14)
        self.assertLessEqual(row["llm_ttft_ms"],row["ttft_ms"])
        self.assertLessEqual(row["ttft_ms"],row["e2e_ms"])
        root=row["spans"][-1]
        self.assertTrue(all(s["parentSpanId"]==root["spanId"] for s in row["spans"][:-1]))
        self.assertIsNotNone(row["tpot_ms"])

    def test_failures(self):
        self.assertIn("Citation outside",self.live("bogus",query="TRV00V0")["error"])
        self.assertIn("Incomplete stream",self.live("broken",query="TRV00V0")["error"])
        c=load_rows(ROOT/"samples/benchmark/cases/faq.jsonl")[0]
        self.assertFalse(score(c,dict(error=None,mode="faq",answer={"answer":c["answer"],"source":c["source"],"question":"다른 질문?"})))

    def test_run_compare_report_export(self):
        with TemporaryDirectory() as tmp:
            dirs=[Path(tmp)/s for s in ["ref","cand"]]
            for i,p in enumerate(dirs):
                a=parser().parse_args(["bench","--backend","live","--base",self.url+"/v1","--count","4","--qps","20",
                    "--warmup","0","--faq-workers",str(i),"--out",str(p)])
                s=run(a)
                self.assertEqual(s["qa_ttft_samples"],4)
                self.assertTrue((p/"before.prom").exists())
                self.assertTrue((p/"telemetry.jsonl").exists())
            cmp=compare(dirs,1.2)
            self.assertIn("QA P95",case_report(cmp,"case","hypothesis"))
            export=export_traces(dirs[0],self.url+"/v1/traces")
            self.assertEqual(export["sent_spans"],len(load_rows(dirs[0]/"traces.jsonl")))
            manifest=json.loads((dirs[1]/"manifest.json").read_text())
            manifest["qps"]=91
            (dirs[1]/"manifest.json").write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError,"qps"):
                compare(dirs,1.2)

    def test_drain_rule(self):
        base=dict(valid=True,error=None,turn=1,ttft_ms=10,llm_ttft_ms=5,tpot_ms=1,e2e_ms=15,dispatch_ms=0,
                  model_calls=1,completion_tokens=4,retrieval_hit=True)
        rows=[dict(base,mode="qa",in_window=True),dict(base,mode="faq",in_window=True),dict(base,mode="faq",in_window=False)]
        result=summarize(rows,30)
        self.assertEqual((result["valid_faq_per_minute"],result["faq_drained"]),(2,1))

    def test_parallel_retrieval(self):
        queries=[f"TRV{i%10:02}V0" for i in range(500)]
        with ThreadPoolExecutor(max_workers=8) as pool:
            for query,ids in zip(queries,pool.map(self.idx.search,queries)):
                self.assertEqual(ids,[query+".md"])

    def test_decision_needs_quality_latency_and_real_backend(self):
        with TemporaryDirectory() as tmp:
            paths=[Path(tmp)/s for s in ["ref","ok","slow","wrong"]]
            common=dict(backend="live",model="test",device_label="unit",engine_label="test",revision="a",
                        gpu=None,scenario="qa",qa_workers=2,qa_count=100,qps=1,warmup=0,cases_sha="a",
                        corpus_sha="a",code_sha="a",profile="baseline")
            for i,p in enumerate(paths):
                p.mkdir()
                (p/"manifest.json").write_text(json.dumps(dict(common,faq_workers=i)))
                s=dict(qa_ttft_samples=100,qa_count=100,qa_quality=[1,1,1,.99][i],
                       qa_p95_ttft_ms=[100,120,121,105][i],errors=0,valid_faq_per_minute=i*10)
                (p/"summary.json").write_text(json.dumps(s))
            res=compare(paths,1.2)
            self.assertEqual(res["best_in_this_set"],str(paths[1]))
            self.assertEqual([r["passes"] for r in res["runs"]],[True,True,False,False])
            for p in paths:
                m=json.loads((p/"manifest.json").read_text())
                m["backend"]="fixture"
                (p/"manifest.json").write_text(json.dumps(m))
            self.assertIsNone(compare(paths,1.2)["best_in_this_set"])

    def test_profiles(self):
        plans={p:plan(p,"d"*40) for p in PROFILES}
        self.assertIn("--no-enable-prefix-caching",plans["baseline"]["argv"])
        self.assertIn("--enable-prefix-caching",plans["apc"]["argv"])
        self.assertIn("--limit-mm-per-prompt",plans["vision"]["argv"])
        self.assertEqual(plan("ngram","d"*40,True)["argv"][:2],["vllm","serve"])


if __name__=="__main__":
    unittest.main()
