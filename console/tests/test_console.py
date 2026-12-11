"""Exercise the service boundary using synthetic endpoints and isolated SQLite state."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
import httpx
from fastapi.testclient import TestClient
from console.app import create
from console.demo import endpoint, MODELS
from console.registry import Registry


class ConsoleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        config = {
            "primary": {"base": "https://example.test/v1", "key": "example-test-secret"}
        }
        env = patch.dict(
            os.environ,
            {
                "INFERENCE_OPTIMIZER_ADMIN_TOKEN": "test-admin",
                "INFERENCE_OPTIMIZER_GATEWAY_TOKEN": "test-gateway",
                "INFERENCE_OPTIMIZER_MCP_TOKEN": "test-mcp",
                "INFERENCE_OPTIMIZER_CREDENTIALS": json.dumps(config),
                "INFERENCE_OPTIMIZER_AGENT_MODEL": "",
                "INFERENCE_OPTIMIZER_AGENT_BASE": "",
            },
        )
        env.start()
        self.addCleanup(env.stop)
        self.seen = []
        self.fail = False
        self.failed_paths = set()

        def upstream(req):
            self.seen.append(req)
            if self.fail or req.url.path in self.failed_paths:
                return httpx.Response(503)
            if req.url.host == "operator.test":
                return httpx.Response(
                    200,
                    json={
                        "choices": [{"message": {"content": "근거를 확인했습니다."}}]
                    },
                )
            return endpoint(req)

        c = TestClient(
            create(self.tmp.name, httpx.MockTransport(upstream), polling=False)
        )
        self.client = c.__enter__()
        self.addCleanup(c.__exit__, None, None, None)
        self.client.headers.update({"authorization": "Bearer test-admin"})

    def register(self, kind="api", **cfg):
        r = self.client.post(
            "/api/targets",
            json={
                "name": "Example",
                "base": "https://example.test/v1",
                "kind": kind,
                "credential": "primary",
                **cfg,
            },
        )
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def test_sample_reviews_resolve_the_recorded_request_pairs(self):
        field = self.client.get("/api/sample-reviews/field-v2").json()
        self.assertEqual(field["verdict"], "reject")
        self.assertEqual([p["case_id"] for p in field["pairs"] if p["regression"]],
                         ["R41-1", "R41-2", "R58-1"])
        case = field["pairs"][0]
        self.assertEqual(case["expected"]["source"], "R41.md")
        self.assertEqual(case["baseline"]["answer"], case["candidate"]["answer"])
        self.assertEqual(case["baseline"]["source"], "R41.md")
        self.assertEqual(case["candidate"]["source"], "District")
        self.assertNotEqual(case["baseline"]["trace_id"], case["candidate"]["trace_id"])
        cache = self.client.get("/api/sample-reviews/caption-cache").json()
        self.assertEqual(cache["verdict"], "pass")
        self.assertEqual(len(cache["pairs"]), 6)
        self.assertTrue(all(p["candidate"]["passed"] for p in cache["pairs"]))
        self.assertEqual(self.client.get("/api/sample-reviews/unknown").status_code, 422)

    def test_discovery_scope_partial_failure_and_persistence(self):
        d = self.register("server")
        key = d["target"]["id"]
        self.assertEqual(d["latest"]["framework"], "vLLM")
        self.assertEqual(
            {r.url.port for r in self.seen if r.url.path == "/metrics"},
            {None, 9100, 9400},
        )
        for req in self.seen:
            if req.url.port in (9100, 9400):
                self.assertNotIn("authorization", req.headers)
        self.assertNotIn(
            "example-test-secret", str(self.client.get("/api/inventory").json())
        )
        self.fail = True
        latest = self.client.post(f"/api/targets/{key}/refresh").json()["latest"]
        self.assertEqual(latest["status"], "offline")
        self.assertIsNone(latest.get("gpu_util"))
        self.assertEqual(len(Registry(self.tmp.name).detail(key)["history"]), 2)

    def test_catalog_gpu_and_gateway_have_independent_evidence(self):
        self.failed_paths.add("/dcgm")
        d = self.register("server", gpu="https://example.test/dcgm")
        key = d["target"]["id"]
        self.assertEqual(d["latest"]["observations"], {"catalog": "observed", "gpu": "failed"})
        self.assertFalse(d["traffic"])
        self.failed_paths = {"/v1/chat/completions"}
        response = self.client.post(
            f"/v1/{key}/chat/completions",
            headers={"Authorization": "Bearer test-gateway"},
            json={"model": MODELS[0], "messages": []},
        )
        self.assertEqual(response.status_code, 503)
        self.failed_paths = {"/v1/models"}
        detail = self.client.post(f"/api/targets/{key}/refresh").json()
        self.assertEqual(detail["latest"]["observations"], {"catalog": "failed", "gpu": "observed"})
        self.assertEqual(detail["traffic"][0]["errors"], 1)

    def test_gpu_samples_can_arrive_through_a_shared_exporter(self):
        self.failed_paths.add("/broken-gpu")
        detail = self.register(
            "server", node="https://example.test/dcgm", gpu="https://example.test/broken-gpu"
        )
        latest = detail["latest"]
        self.assertTrue(latest["gpus"])
        self.assertEqual(latest["observations"]["gpu"], "observed")
        self.assertIn("gpu · 수집 불가", latest["issues"])

    def test_anthropic_only_reads_catalog(self):
        d = self.register(provider="anthropic")
        self.assertEqual(len(self.seen), 1)
        self.assertEqual(self.seen[0].headers["x-api-key"], "example-test-secret")
        self.assertNotIn("gpus", d["latest"])
        self.assertEqual(d["latest"]["observations"]["gpu"], "not_exposed")
        self.assertNotIn("credential", d["target"])

    def test_token_scope_origin_and_credential_binding(self):
        c = self.client
        self.assertEqual(
            c.get(
                "/api/inventory", headers={"Authorization": "Bearer test-mcp"}
            ).status_code,
            401,
        )
        self.assertEqual(
            c.post("/api/demo", headers={"Origin": "https://foreign.test"}).status_code,
            403,
        )
        bad = c.post(
            "/api/targets",
            json={
                "name": "fake",
                "kind": "api",
                "base": "https://other.test",
                "credential": "primary",
            },
        )
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(len(self.seen), 0)

    def test_context_policy_and_actual_forwarded_request(self):
        key = self.register()["target"]["id"]
        m = MODELS[0]
        c = self.client
        msg = {"target": key, "model": m, "text": "출력 한도 128 적용"}
        a = c.post("/api/chat", json=msg).json()
        self.assertEqual(a["proposal"], {"model": m, "cap": 128})
        self.assertEqual(c.get("/api/targets/" + key).json()["policies"], {})
        self.assertEqual(
            c.put(f"/api/targets/{key}/policy", json=a["proposal"]).status_code, 200
        )
        headers = {"Authorization": "Bearer test-gateway"}
        body = {
            "model": m,
            "messages": [{"role": "user", "content": "항목 정리"}],
            "max_tokens": 999,
        }
        self.assertEqual(
            c.post(
                f"/v1/{key}/chat/completions", json=body, headers=headers
            ).status_code,
            200,
        )
        sample = c.get("/api/targets/" + key).json()["slow_gateway"][0]
        self.assertEqual((sample["model"], sample["failed"]), (m, 0))
        self.assertGreaterEqual(sample["ms"], 0)
        self.assertNotIn("messages", sample)
        sent = json.loads(self.seen[-1].content)
        self.assertEqual(sent["max_completion_tokens"], 128)
        self.assertNotIn("max_tokens", sent)
        self.assertEqual(
            c.get("/api/targets/" + key).json()["traffic"][0]["requests"], 1
        )
        self.assertEqual(
            c.put(
                f"/api/targets/{key}/policy", json={"model": m, "cap": None}
            ).status_code,
            200,
        )
        self.assertEqual(c.get("/api/targets/" + key).json()["policies"], {})
        with patch.dict(
            os.environ,
            {
                "INFERENCE_OPTIMIZER_AGENT_BASE": "http://operator.test/v1",
                "INFERENCE_OPTIMIZER_AGENT_MODEL": "local-model",
            },
        ):
            answer = c.post("/api/chat", json={**msg, "text": "왜 이 가설인가?"}).json()
            self.assertEqual(answer["mode"], "llm")
            self.assertIn(
                m, json.loads(self.seen[-1].content)["messages"][0]["content"]
            )

    def test_product_vocabulary_in_console_and_bundled_chapters(self):
        root = Path(__file__).resolve().parents[1]
        sources = [root / "static/index.html", *(root / "static").glob("*.js"),
                   *(root / "whitepaper").rglob("*.md")]
        for source in sources:
            with self.subTest(path=source.name):
                self.assertNotRegex(source.read_text(), "스터디|실험")

    def test_whitepaper_import_search_and_workspace_persistence(self):
        client = self.client
        md = "# 측정 일지\n\n첫 비교 기록\n\n## 조건\n\n토큰도착률 <script>x</script>"
        data = {"category": "record", "markdown": md}
        article = client.post("/api/wiki", json=data).json()["id"]
        self.assertEqual(client.post("/api/wiki", json=data).json()["id"], article)
        self.assertEqual([a["id"] for a in client.get("/api/wiki?q=토큰도착률&category=record").json()], [article])
        self.assertEqual(client.get("/api/wiki?q=토큰도착률&category=lab").json(), [])
        with TestClient(create(self.tmp.name, polling=False)) as reopened:
            saved = reopened.get("/api/wiki/" + article, headers=client.headers).json()
        self.assertEqual(saved["outline"][0]["text"], "조건")
        self.assertNotIn("<script>", saved["html"])
        self.assertEqual(client.post("/api/wiki", json={**data, "markdown": "본문만"}).status_code, 400)
        self.assertEqual(client.get("/api/wiki/missing").status_code, 404)

    def test_demo_executes_existing_comparison_and_returns_evidence(self):
        c = self.client
        d = c.post("/api/demo").json()
        key = d["target"]["id"]
        self.assertEqual(d["latest"]["gpu_util"], d["latest"]["gpus"][0]["util"])
        self.assertEqual(d["latest"]["cores"], 32)
        path = f"/api/targets/{key}/trials"
        plan = f"/api/targets/{key}/planned/kv-precision"
        for _ in range(2):
            self.assertEqual(c.put(plan).status_code, 200)
        self.assertEqual(c.post(f"/api/targets/{key}/notes", json={"body":"다음 실행 조건 확인"}).status_code, 201)
        self.assertEqual(len(c.get("/api/targets/"+key).json()["planned"]), 1)
        bad = c.post(path, json={"model": MODELS[1], "recipe": "kv-precision"})
        self.assertEqual(bad.status_code, 400)
        job = c.post(path, json={"model": MODELS[0], "recipe": "kv-precision"}).json()
        self.assertEqual(job["mode"], "fixture")
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            info = c.get("/api/targets/" + key).json()["trials"][0]
            if info["status"] != "running":
                break
            time.sleep(0.1)
        self.assertEqual(info["verdict"], "inconclusive")
        detail = c.get("/api/targets/"+key).json()
        self.assertEqual(detail["planned"], [])
        self.assertEqual(len(detail["plan_history"]), 1)
        self.assertEqual(detail["notes"][0]["body"], "다음 실행 조건 확인")
        url = f"/api/reports/{key}/{job['id']}"
        requests = c.get(url + "/requests/1").json()
        self.assertEqual(requests["count"], 6)
        self.assertEqual(requests["regressions"], [])
        slow = requests["slow"]
        self.assertEqual(len(slow), 5)
        self.assertGreaterEqual(slow[0]["baseline"]["e2e"], slow[-1]["baseline"]["e2e"])
        self.assertTrue(slow[0]["question"])
        self.assertIn("build_prompt", slow[0]["stages"])
        self.assertTrue(slow[0]["candidate"]["valid"])
        self.assertIsNone(slow[0]["ttft"])
        self.assertEqual(c.get(url + "/requests/0").status_code, 404)
        self.assertEqual(c.get(url.replace(key, "other") + "/requests/1").status_code, 404)
        report = c.get(url).json()
        for pair in report["repetitions"]:
            self.assertIsNone(pair["baseline"]["qa_p95_ttft_ms"])
            self.assertIsNotNone(pair["candidate"]["qa_p95_e2e_ms"])
            self.assertEqual(pair["candidate"]["qa_quality"], 1)
        self.assertEqual(c.get(url.replace(key,"unknown")).status_code, 404)
        decision = c.get(path + "/" + job["id"] + "/decision.json").json()
        self.assertEqual(decision["verdict"], "inconclusive")
        load = c.get("/api/targets/" + key).json()["fixture_load"]
        self.assertEqual(len(decision["repetitions"]), load["repeats"])
        for run in decision["repetitions"]:
            self.assertEqual(run["paired_questions"], load["count"])
        self.assertEqual(
            c.get(path + "/" + job["id"] + "/autobuild.json").status_code, 404
        )

    def test_regression_trace_is_scoped_to_target_run_and_repeat(self):
        key = self.register()["target"]["id"]
        with Registry(self.tmp.name).connection() as conn:
            conn.execute("insert into trials values (?,?,?,?,?,?,?,?)",
                         ("run-one", key, MODELS[0], "kv-precision", "fixture", 1, "complete", "rejected"))
        folder = Path(self.tmp.name) / "trials" / "run-one"
        folder.mkdir()
        drop = dict(case_id="Q2", position=1, before_trace="trace-a", after_trace="trace-b")
        (folder / "decision.json").write_text(json.dumps({
            "metric": "ttft", "verdict": "rejected", "repetitions": [{"regressions": [drop]}]
        }))
        for side, trace in (("baseline", "trace-a"), ("candidate", "trace-b")):
            arm = folder / "repeat-01" / side
            arm.mkdir(parents=True)
            row = dict(case_id="Q2", schedule_index=1, trace_id=trace, answer={"answer": side})
            (arm / "requests.jsonl").write_text(json.dumps(row))
            (arm / "traces.jsonl").write_text(json.dumps({"traceId": "unrelated"}) + "\n" +
                                              json.dumps({"traceId": trace, "name": "generate"}))
        report = f"/api/reports/{key}/run-one"
        self.assertEqual(self.client.get(report).json()["repetitions"][0]["failed_cases"], ["Q2"])
        url = report + "/regressions/1/0"
        data = self.client.get(url).json()
        self.assertEqual(data["baseline"]["spans"], [{"traceId": "trace-a", "name": "generate"}])
        self.assertEqual(data["candidate"]["request"]["answer"]["answer"], "candidate")
        for invalid in (url.replace(key, "another"), report + "/regressions/0/0", report + "/regressions/1/-1"):
            self.assertEqual(self.client.get(invalid).status_code, 404)
        (arm / "requests.jsonl").unlink()
        self.assertIsNone(self.client.get(url).json()["candidate"]["request"])

    def test_live_trial_requires_explicit_host_assignment(self):
        d = self.register("server")
        key = d["target"]["id"]
        r = self.client.post(
            f"/api/targets/{key}/trials",
            json={"model": MODELS[0], "recipe": "kv-precision"},
        )
        self.assertEqual(r.status_code, 400)


    def test_gateway_catalog_grace_expires_and_clears_on_denial(self):
        from console.collect import CATALOG_GRACE_SECONDS

        detail = self.register()
        at = detail["latest"]["at"]
        key = detail["target"]["id"]

        def call(model):
            return self.client.post(
                f"/v1/{key}/chat/completions",
                headers={"Authorization": "Bearer test-gateway"},
                json={"model": model, "messages": []},
            ).status_code

        def refresh(status):
            error = httpx.HTTPStatusError(
                "catalog", request=httpx.Request("GET", "https://example.test/v1/models"),
                response=httpx.Response(status),
            )
            with patch("console.collect.read", side_effect=error):
                return self.client.post(f"/api/targets/{key}/refresh").json()["latest"]

        self.assertEqual(refresh(503)["models"], [])
        self.assertEqual(refresh(429)["last_catalog"]["at"], at)
        self.assertEqual(call(MODELS[0]), 200)
        self.assertEqual(call("unknown"), 400)
        with patch("console.app.time", return_value=at + CATALOG_GRACE_SECONDS):
            self.assertEqual(call(MODELS[0]), 400)
        self.assertNotIn("last_catalog", refresh(403))
        self.assertNotIn("last_catalog", refresh(503))
        self.assertEqual(call(MODELS[0]), 400)
