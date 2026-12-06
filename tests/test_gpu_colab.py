import importlib.util
from pathlib import Path
import json
import shutil
import sys
import tempfile
from zipfile import ZipFile
import subprocess
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT/"tools/colab"/(name+".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ColabTest(unittest.TestCase):
    def test_lifecycle(self):
        runner = module("colab_trial")
        expected = ["new", "upload", "exec", "download", "stop"]
        for failure in [None, *expected[:-1]]:
            calls = []
            def cli(argv, check, timeout):
                self.assertIn("unique-session", argv)
                self.assertGreater(timeout, 0)
                calls.append(argv[1])
                if argv[1] == failure:
                    raise subprocess.TimeoutExpired(argv, timeout)
            with self.subTest(failure=failure):
                args = ("unique-session", "A100", 10, "in.zip", "job.py", "out.zip", cli)
                if failure:
                    with self.assertRaises(subprocess.TimeoutExpired):
                        runner.live(*args)
                    self.assertEqual(calls, expected[:expected.index(failure)+1]+["stop"])
                else:
                    runner.live(*args)
                    self.assertEqual(calls, expected)

    def test_stop_failure_preserves_primary_error(self):
        runner = module("colab_trial")
        calls = []
        def cli(argv, check, timeout):
            calls.append(argv[1])
            if argv[1] in {"upload", "stop"}:
                raise subprocess.CalledProcessError(1, argv)
        with self.assertRaises(subprocess.CalledProcessError) as failure:
            runner.live("unique-session", "A100", 1, "in.zip", "job.py", "out.zip", cli)
        self.assertIn("upload", failure.exception.cmd)
        self.assertEqual(calls[-2:], ["stop", "stop"])

    def test_local_transfer_and_worker(self):
        runner = module("colab_trial")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remote = root/"remote"
            remote.mkdir()
            payload, script, result = root/"input.zip", root/"job.py", root/"output.zip"
            runner.bundle(payload)
            script.write_text(runner.bootstrap("A100", "test-pair", None, True))

            def cli(argv, check, timeout):
                command = argv[1]
                if command == "upload":
                    shutil.copy(argv[-2], remote/argv[-1])
                elif command == "exec":
                    subprocess.run([sys.executable, argv[-1]], cwd=remote, check=True, timeout=timeout)
                elif command == "download":
                    shutil.copy(remote/argv[-2], argv[-1])

            runner.live("mock-session", "A100", 1, payload, script, result, cli)
            with ZipFile(result) as archive:
                for repeat in range(1, 4):
                    trial = json.loads(archive.read(f"r{repeat}/trial.json"))
                    self.assertEqual(trial["backend"], "fixture")
                    self.assertEqual(trial["trial_pair_id"], "test-pair")
                    self.assertIsNone(trial["cu_per_valid"])
                    self.assertEqual(len(archive.read(f"r{repeat}/requests.jsonl").splitlines()), 60)

    def test_hardware_report_binds_each_repeat_to_the_same_trial(self):
        from optimizer.investigation import investigate, report

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for gpu in ("A100", "H100"):
                subprocess.run([sys.executable, str(ROOT/"tools/colab/colab_trial.py"), gpu,
                                "--pair", "offline", "--out", str(root/gpu)], check=True)
            pairs = [(root/"A100"/f"r{i}", root/"H100"/f"r{i}") for i in (1, 2, 3)]
            result = investigate("accelerator", pairs)
            self.assertEqual(result["verdict"], "inconclusive")
            self.assertEqual(result["trial_pair_id"], "offline")
            self.assertIn(result["workload_sha256"], report(result))
            path = pairs[-1][1]/"trial.json"
            trial = json.loads(path.read_text())
            for key, value in (("trial_pair_id", "different"), ("workload_sha256", "incorrect")):
                path.write_text(json.dumps({**trial, key: value}))
                with self.assertRaises(ValueError):
                    investigate("accelerator", pairs)
            for malformed in (None, [], {**trial, "device": {}}):
                path.write_text(json.dumps(malformed))
                with self.assertRaises(ValueError):
                    investigate("accelerator", pairs)
            path.unlink()
            with self.assertRaises(ValueError):
                investigate("accelerator", pairs)

    def test_gpu_preflight(self):
        worker = module("worker")
        for description in ["A100,81920,555,Enabled", "A100,40536,555,Disabled", "H100,81920,555,Disabled", "A100,81920,555,Disabled\nA100,81920,555,Disabled"]:
            with patch("subprocess.check_output", return_value=description), self.assertRaises(ValueError):
                worker.check_gpu("A100")
        with patch("subprocess.check_output", return_value="NVIDIA A100-SXM4-80GB, 81251, 555, Disabled"):
            self.assertEqual(worker.check_gpu("A100")["memory_mib"], 81251)
