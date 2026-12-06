"""End-to-end CLI flow against a controlled HTTP process. No GPU results are produced."""
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import shlex
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from optimizer.autobuild import digest, read_build
from optimizer.bench import dump
from optimizer.engine import VERSION
from optimizer.autobuild import config_for
from optimizer.trial_server import serve
from optimizer.cli import parser
from test_lab import Handler
from optimizer.tuning import dispatch


def wire_server(argv):
    class ModelHandler(Handler):
        def do_GET(self):
            if self.path != "/v1/models":
                return super().do_GET()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"data":[{"id":argv[1]}]}).encode())

        def do_POST(self):
            if "--no-enable-prefix-caching" in argv:
                time.sleep(.12)
            super().do_POST()

    port = int(argv[argv.index("--port")+1])
    with open(os.environ["TEST_PORT_LOG"], "a") as log:
        log.write(f"{port}\n")
    with ThreadingHTTPServer(("127.0.0.1",port),ModelHandler) as server:
        server.captured = []
        server.serve_forever()


@contextmanager
def fake_native(root):
    shim = root/"vllm"
    script = (f"import sys;sys.path.insert(0,{str(Path(__file__).parent.resolve())!r});"
              "from test_autobuild import wire_server;wire_server(sys.argv[1:])")
    shim.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} -c {shlex.quote(script)} "$@"\n')
    shim.chmod(0o755)
    env = dict(PATH=str(root)+os.pathsep+os.environ["PATH"], TEST_PORT_LOG=str(root/"ports"),
               PYTHONPATH=str(Path(__file__).resolve().parents[1]))
    with patch.dict(os.environ, env), patch("importlib.metadata.version", return_value=VERSION):
        yield


def cli(*args):
    return dispatch(parser().parse_args([str(x) for x in args]))


class AutobuildTest(unittest.TestCase):
    def test_tune_restore_retarget_and_tamper(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            cases = root/"gold.jsonl"
            row = dict(id="q1", turn=2, question="TRV00 숙박한도 값은?", query="TRV00V0",
                       source="TRV00V0.md", answer="80000원")
            cases.write_text(json.dumps(row)+"\n")
            out = root/"source"
            with fake_native(root):
                result = cli("tune","prefix-cache","--native","--start","--device","wire-test","--repeats","2",
                             "--count","2","--warmup","0","--qps","10","--cases",cases,"--out",out)
            self.assertEqual(result["verdict"],"consistent_improvement")
            for port in (root/"ports").read_text().splitlines():
                with socket.socket() as probe:
                    self.assertNotEqual(probe.connect_ex(("127.0.0.1",int(port))),0)
            package = out/"autobuild.json"
            build = read_build(package)
            self.assertEqual(build["evidence"]["decision_sha256"],digest(json.loads((out/"decision.json").read_text())))
            plan = cli("autobuild","apply",package)["launch"]
            self.assertIn("--enable-prefix-caching",plan["argv"])
            self.assertEqual(plan["revision"],build["candidate"]["revision"])
            args = ("autobuild","verify",package,"--cases",cases)
            same = cli(*args)
            self.assertFalse(same["transfer"]["workload_changed"])
            row["answer"] = "a different answer"
            cases.write_text(json.dumps(row)+"\n")
            with self.assertRaisesRegex(ValueError,"Inputs differ"):
                cli(*args)
            target = root/"target"
            with fake_native(root):
                fresh = cli(*args,"--new-workload","--native","--start","--device","target-test","--out",target)
            self.assertNotIn(fresh["verdict"],{"consistent_improvement","single_run_improvement"})
            self.assertFalse((target/"autobuild.json").exists())
            self.assertTrue(json.loads((target/"experiment.json").read_text())["transfer"]["workload_changed"])
            build["candidate"]["engine_args"].append("--bogus")
            dump(package,{"build":build,"sha256":"tampered"})
            with self.assertRaisesRegex(ValueError,"checksum"):
                read_build(package)
            dump(package,{"build":build,"sha256":digest(build)})
            with self.assertRaisesRegex(ValueError,"engine definition"):
                read_build(package)

    def test_fixture_and_external_paths(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/"rehearsal"
            result = cli("tune","execution-mode","--rehearse","--count","2","--qps","30","--out",out)
            self.assertEqual(result["verdict"],"inconclusive")
            self.assertFalse((out/"autobuild.json").exists())
            self.assertEqual(cli("tune","draft-head")["mode"],"external_endpoints")

    def test_docker_cleanup_on_readiness_failure(self):
        calls = []

        def docker_output(args, **kwargs):
            calls.append(args)
            return {"create": "owned-id", "port": "127.0.0.1:29144"}[args[1]]

        def docker_run(args, **kwargs):
            calls.append(args)

        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"engine.log"
            with patch("optimizer.trial_server.subprocess.check_output", side_effect=docker_output), \
                 patch("optimizer.trial_server.subprocess.run", side_effect=docker_run), \
                 patch("optimizer.trial_server.wait_for_model", side_effect=TimeoutError("unready")):
                with self.assertRaises(TimeoutError):
                    with serve(config_for("apc"), path):
                        self.fail("Unready endpoint yielded")
            self.assertTrue(path.exists())
        self.assertIn("127.0.0.1::8000", calls[0])
        self.assertEqual(calls[-1], ["docker","rm","-f","owned-id"])
