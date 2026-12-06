import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT/"docs/gpu"/(name+".py"))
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

    def test_gpu_preflight(self):
        worker = module("worker")
        for description in ["A100,81920,555,Enabled", "A100,40536,555,Disabled", "H100,81920,555,Disabled", "A100,81920,555,Disabled\nA100,81920,555,Disabled"]:
            with patch("subprocess.check_output", return_value=description), self.assertRaises(ValueError):
                worker.check_gpu("A100")
        with patch("subprocess.check_output", return_value="NVIDIA A100-SXM4-80GB, 81251, 555, Disabled"):
            self.assertEqual(worker.check_gpu("A100")["memory_mib"], 81251)
