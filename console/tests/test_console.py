"""Exercise the service boundary using synthetic endpoints and isolated SQLite state."""

import json
import os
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

    def test_demo_executes_existing_comparison_and_returns_evidence(self):
        c = self.client
        d = c.post("/api/demo").json()
        key = d["target"]["id"]
        self.assertEqual(d["latest"]["gpu_util"], d["latest"]["gpus"][0]["util"])
        self.assertEqual(d["latest"]["cores"], 32)
        path = f"/api/targets/{key}/trials"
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
        self.assertEqual(
            c.get(path + "/" + job["id"] + "/decision.json").json()["verdict"],
            "inconclusive",
        )
        self.assertEqual(
            c.get(path + "/" + job["id"] + "/autobuild.json").status_code, 404
        )

    def test_live_trial_requires_explicit_host_assignment(self):
        d = self.register("server")
        key = d["target"]["id"]
        r = self.client.post(
            f"/api/targets/{key}/trials",
            json={"model": MODELS[0], "recipe": "kv-precision"},
        )
        self.assertEqual(r.status_code, 400)
