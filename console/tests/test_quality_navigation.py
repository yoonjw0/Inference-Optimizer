"""Exercise review links and browser history on runners with ChromeDriver installed."""
from contextlib import ExitStack
from pathlib import Path
import os
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unittest

import httpx


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for(probe):
    deadline = monotonic() + 15
    while monotonic() < deadline:
        try:
            if value := probe():
                return value
        except httpx.ConnectError:
            pass
        sleep(.1)
    raise AssertionError("Timed out waiting for browser or local server")


@unittest.skipUnless(shutil.which("chromedriver"), "ChromeDriver required for browser navigation")
class QualityNavigation(unittest.TestCase):
    def test_field_regression_and_back_at_mobile_width(self):
        with ExitStack() as stack:
            root = stack.enter_context(TemporaryDirectory())
            app_port = free_port()
            origin = f"http://127.0.0.1:{app_port}"
            def start(args, **kwargs):
                proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)
                stack.callback(proc.wait)
                stack.callback(proc.terminate)
            start([sys.executable, "-m", "uvicorn", "console.app:create", "--factory", "--port", str(app_port)],
                  env={**os.environ, "INFERENCE_OPTIMIZER_DATA": str(Path(root) / "data"),
                       "INFERENCE_OPTIMIZER_ADMIN_TOKEN": ""})
            client = stack.enter_context(httpx.Client(trust_env=False, timeout=15))
            wait_for(lambda: client.get(origin + "/healthz").is_success)
            driver_port = free_port()
            driver = f"http://127.0.0.1:{driver_port}"
            start(["chromedriver", f"--port={driver_port}"])
            wait_for(lambda: client.get(driver + "/status").is_success)
            chrome = {"args": ["--headless", "--no-sandbox", "--disable-dev-shm-usage"]}
            caps = {"capabilities": {"alwaysMatch": {"browserName": "chrome", "goog:chromeOptions": chrome}}}
            sid = client.post(driver + "/session", json=caps).raise_for_status().json()["value"]["sessionId"]
            session = driver + "/session/" + sid
            stack.callback(client.delete, session)
            def post(path, body):
                return client.post(session + path, json=body).raise_for_status().json()["value"]
            def js(script):
                return post("/execute/sync", {"script": script, "args": []})
            post("/window/rect", {"width": 390, "height": 850})
            post("/url", {"url": origin + "/#reports"})
            wait_for(lambda: js("return !!document.querySelector('[data-page=evidence]')"))
            js("document.querySelector('[data-page=evidence]').click()")
            wait_for(lambda: js("return document.querySelectorAll('.review-case').length === 12"))
            js("document.querySelector('.review-case').click()")
            wait_for(lambda: js("return document.querySelector('.review-pair')?.innerText.includes('District')"))
            self.assertIn("R41-1", js("return location.hash"))
            self.assertIn("R41.md", js("return document.querySelector('.review-pair').innerText"))
            self.assertTrue(js("return document.body.scrollWidth <= innerWidth"))
            post("/refresh", {})
            wait_for(lambda: js("return !!document.querySelector('.review-pair')"))
            post("/back", {})
            wait_for(lambda: js("return document.querySelectorAll('.review-case').length === 12"))
            js("document.querySelector('a[href*=caption-cache]').click()")
            wait_for(lambda: js("return document.querySelectorAll('.review-case').length === 6"))
