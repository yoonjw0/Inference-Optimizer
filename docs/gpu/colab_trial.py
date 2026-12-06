"""Offline rehearsal by default. Explicit --allocate executes one named Colab GPU leg."""
import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]
GPU_DIR = Path(__file__).resolve().parent


def bundle(target):
    # Only benchmark code and committed workload files. Never package local credentials or runs.
    with ZipFile(target, "x", ZIP_DEFLATED) as archive:
        for name in ("agent.py", "bench.py", "engine.py", "pitstop.py"):
            archive.write(ROOT/name, name)
        for name in ("cases/qa.jsonl", "cases/faq.jsonl"):
            archive.write(ROOT/name, name)
        paths = subprocess.check_output(["git", "ls-files", "-z", "corpus"], cwd=ROOT).decode().split("\0")
        for name in filter(None, paths):
            archive.write(ROOT/name, name)
        archive.write(GPU_DIR/"worker.py", "worker.py")


def bootstrap(gpu, pair, rate, fixture):
    flags = ["--fixture"] if fixture else ["--cu-hour", str(rate)]
    argv = ["worker.py", gpu, pair, *flags]
    return f"""from pathlib import Path
import shutil, subprocess, sys
from zipfile import ZipFile
from tempfile import TemporaryDirectory
with TemporaryDirectory() as tmp:
    with ZipFile('payload.zip') as payload:
        payload.extractall(tmp)
    subprocess.run([sys.executable, *{argv!r}], cwd=tmp, check=True)
    shutil.make_archive(str(Path('results').resolve()), 'zip', Path(tmp)/'results')
"""


def live(session, gpu, minutes, payload, script, result, invoke=subprocess.run):
    deadline = time.monotonic() + minutes*60

    def call(*args):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Colab execution time budget exhausted")
        invoke(["colab", *args], check=True, timeout=remaining)

    try:
        call("new", "-s", session, "--gpu", gpu)
        call("upload", "-s", session, str(payload), "payload.zip")
        call("exec", "-s", session, "--timeout", "0", "-f", str(script))
        call("download", "-s", session, "results.zip", str(result))
    finally:
        # This unique name is retained on disk even if allocation or unassignment is interrupted.
        invoke(["colab", "stop", "-s", session], check=True, timeout=60)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gpu", choices=["A100", "H100"])
    parser.add_argument("--pair", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--allocate", action="store_true")
    parser.add_argument("--minutes", type=int)
    parser.add_argument("--cu-hour", type=float, help="Observed CU/hour for the target SKU")
    args = parser.parse_args()
    if args.allocate:
        if not shutil.which("colab"):
            parser.error("Install google-colab-cli locally")
        if not args.minutes or args.minutes <= 0 or not args.cu_hour or not 0 < args.cu_hour < math.inf:
            parser.error("Live mode requires positive --minutes and finite positive --cu-hour")
    elif args.minutes is not None or args.cu_hour is not None:
        parser.error("Resource budgets apply to --allocate only")
    args.out.mkdir(parents=True, exist_ok=False)
    session = "pit-d-" + uuid.uuid4().hex[:12]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        payload, script, result = work/"payload.zip", work/"bootstrap.py", work/"results.zip"
        bundle(payload)
        script.write_text(bootstrap(args.gpu, args.pair, args.cu_hour, not args.allocate))
        if args.allocate:
            (args.out/"session.txt").write_text(session+"\n")
            live(session, args.gpu, args.minutes, payload, script, result)
        else:
            subprocess.run([sys.executable, str(script)], cwd=work, check=True)
        with ZipFile(result) as archive:
            for repeat in range(1, 4):
                trial = json.loads(archive.read(f"r{repeat}/trial.json"))
                if trial["trial_pair_id"] != args.pair or trial["backend"] != ("live" if args.allocate else "fixture"):
                    raise ValueError("Unexpected evidence in result archive")
            archive.extractall(args.out)
    print(args.out)


if __name__ == "__main__":
    main()
