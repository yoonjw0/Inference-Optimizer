"""Run the two sides of a tuning experiment on an isolated local vLLM endpoint."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import subprocess
import time
from urllib.error import URLError
from urllib.request import urlopen

from optimizer.engine import check_native_version


def wait_for_model(base, model, alive, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not alive():
            raise RuntimeError("Engine exited before readiness. See the trial engine log.")
        try:
            with urlopen(base + "/models", timeout=2) as response:
                ids = {item["id"] for item in json.load(response)["data"]}
            if model not in ids:
                raise RuntimeError(f"Unexpected model on managed endpoint: {ids}")
            return
        except (URLError, TimeoutError, ConnectionError):
            time.sleep(.5)
    raise TimeoutError(f"Model readiness exceeded {timeout} seconds")


@contextmanager
def serve(config, log_path, timeout=1800):
    """Use a random host port. Only clean up the process or container created here."""
    argv = list(config["argv"])
    if config["image"] is None:
        check_native_version()
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        argv[argv.index("--port") + 1] = str(port)
        with Path(log_path).open("x") as log:
            proc = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                base = f"http://127.0.0.1:{port}/v1"
                wait_for_model(base, config["model"], lambda: proc.poll() is None, timeout)
                yield base
            finally:
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
        return

    argv[1] = "create"
    argv.remove("--rm")
    argv[argv.index("--name") + 1] = "inference-optimizer-" + secrets.token_hex(8)
    argv[argv.index("-p") + 1] = "127.0.0.1::8000"
    cid = subprocess.check_output(argv, text=True).strip()
    try:
        subprocess.run(["docker", "start", cid], check=True, stdout=subprocess.DEVNULL)
        address = subprocess.check_output(["docker", "port", cid, "8000/tcp"], text=True).strip()
        base = "http://" + address + "/v1"
        def running():
            state = subprocess.check_output(["docker", "inspect", "-f", "{{.State.Running}}", cid], text=True)
            return state.strip() == "true"
        wait_for_model(base, config["model"], running, timeout)
        yield base
    finally:
        try:
            with Path(log_path).open("x") as log:
                subprocess.run(["docker", "logs", cid], stdout=log, stderr=subprocess.STDOUT, check=False)
        finally:
            subprocess.run(["docker", "rm", "-f", cid], check=True, stdout=subprocess.DEVNULL)
