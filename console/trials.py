"""Run the existing paired CLI on an explicitly assigned local host; retain its evidence."""

import asyncio
import json
import os
from pathlib import Path
import signal
import sys
from time import time
from uuid import uuid4

from console.request_evidence import review
from optimizer.autobuild import config_for
from optimizer.investigation import recipe_for


TRIAL_REPEATS = 2
FIXTURE_LOAD = {"count": 6, "qps": 20}


class Trials:
    def __init__(self, db):
        self.db = db
        self.root = db.path.parent / "trials"
        self.root.mkdir(exist_ok=True)
        self.task = None
        self.process = None
        with db.connection() as conn:
            conn.execute("""create table if not exists trials(
                id text primary key, target text references targets on delete cascade, model text,
                recipe text, mode text, started real, status text, verdict text)""")

    def runner_details(self, target):
        mode = self.mode(target)
        load = {**FIXTURE_LOAD, "repeats": TRIAL_REPEATS} if mode == "fixture" else None
        return {"runner": mode, "fixture_load": load}

    def mode(self, target):
        if target.get("demo"):
            return "fixture"
        if (
            target["kind"] == "server"
            and target["base"] == os.getenv("INFERENCE_OPTIMIZER_TUNING_BASE")
            and os.getenv("INFERENCE_OPTIMIZER_TUNING_DEVICE")
            and os.getenv("INFERENCE_OPTIMIZER_TUNING_GPU")
        ):
            return "live"
        return None

    def rows(self, target):
        with self.db.connection() as conn:
            records = conn.execute(
                "select id,model,recipe,mode,started,status,verdict from trials where target=? order by started desc limit 20",
                (target,),
            )
            return [
                dict(
                    zip(
                        (
                            "id",
                            "model",
                            "recipe",
                            "mode",
                            "started",
                            "status",
                            "verdict",
                        ),
                        r,
                    )
                )
                for r in records
            ]

    def start(self, detail, model, recipe):
        mode = self.mode(detail["target"])
        if not mode or self.task and not self.task.done():
            raise ValueError("현재 연결된 실행기가 없거나 비교가 진행 중입니다.")
        r = recipe_for(recipe)
        profiles = r.get("profiles", [])
        if model not in detail["latest"].get("models", []) or model not in {
            config_for(p)["model"] for p in profiles
        }:
            raise ValueError("선택한 모델과 가설의 기동 프로필이 일치하지 않습니다.")
        key = uuid4().hex
        with self.db.connection() as conn:
            conn.execute(
                "insert into trials values (?,?,?,?,?,?,?,null)",
                (key, detail["target"]["id"], model, recipe, mode, time(), "running"),
            )
            conn.execute("delete from planned where target=? and recipe=?", (detail["target"]["id"],recipe))
        self.task = asyncio.create_task(self.execute(key, mode, recipe))
        return {"id": key, "mode": mode, "status": "running"}

    async def execute(self, key, mode, recipe):
        folder = self.root / key
        args = ["tune", recipe, "--out", str(folder.resolve()), "--repeats", str(TRIAL_REPEATS)]
        env = os.environ.copy()
        env.pop("LAB_API_KEY", None)
        if mode == "live":
            args += ["--start", "--native", "--device", os.environ["INFERENCE_OPTIMIZER_TUNING_DEVICE"]]
            env["CUDA_VISIBLE_DEVICES"] = os.environ["INFERENCE_OPTIMIZER_TUNING_GPU"]
        else:
            args += ["--rehearse", "--count", str(FIXTURE_LOAD["count"]), "--qps", str(FIXTURE_LOAD["qps"])]
        status = "failed"
        verdict = None
        try:
            with (self.root / (key + ".log")).open("x") as log:
                self.process = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "inference_optimizer.py",
                    *args,
                    cwd=Path(__file__).resolve().parents[1],
                    env=env,
                    stdout=log,
                    stderr=log,
                )
                code = await self.process.wait()
            if code == 0:
                decision = json.loads((folder / "decision.json").read_text())
                verdict = decision["verdict"]
                status = "complete"
        finally:
            self.process = None
            with self.db.connection() as conn:
                conn.execute(
                    "update trials set status=?,verdict=? where id=?",
                    (status, verdict, key),
                )

    def recover(self):
        with self.db.connection() as conn:
            conn.execute(
                "update trials set status='interrupted' where status='running'"
            )

    async def close(self):
        if self.process and self.process.returncode is None:
            self.process.send_signal(signal.SIGINT)
        if self.task:
            await self.task

    def performance(self, target, key):
        decision_file = self.artifact(target, key, "decision.json")
        decision = json.loads(decision_file.read_text())
        metrics = ("qa_p95_ttft_ms", "qa_p95_tpot_ms", "qa_p95_e2e_ms",
                   "completed_output_tokens_per_s", "qa_quality", "errors", "qa_count")
        repeats = []
        for number, result in enumerate(decision["repetitions"], 1):
            pair = {}
            for side in ("baseline", "candidate"):
                source = decision_file.parent / f"repeat-{number:02d}" / side / "summary.json"
                summary = json.loads(source.read_text()) if source.is_file() else {}
                pair[side] = {k: summary.get(k) for k in metrics}
            repeats.append({**pair, "paired": result.get("paired_questions"),
                            "regressions": len(result["regressions"]) if "regressions" in result else None,
                            "failed_cases": [r["case_id"] for r in result.get("regressions", [])],
                            "reasons": result.get("reasons", []), "before": result.get("before"),
                            "after": result.get("after")})
        return {"metric": decision["metric"], "verdict": decision["verdict"],
                "retest": decision.get("retest"), "controls": decision.get("controls", {}),
                "min_quality": decision.get("min_quality"), "repetitions": repeats}

    def request_review(self, target, key, number):
        decision = self.artifact(target, key, "decision.json")
        results = json.loads(decision.read_text())["repetitions"]
        if not 1 <= number <= len(results):
            raise KeyError(number)
        cases = Path(__file__).resolve().parents[1] / "samples/benchmark/cases"
        evidence = review(decision.parent / f"repeat-{number:02d}", results[number - 1], cases)
        profile = recipe_for("prefix-cache")["profiles"][0]
        return {**evidence, "prefix_model": config_for(profile)["model"]}

    def regression(self, target, key, repeat, index):
        decision_file = self.artifact(target, key, "decision.json")
        repetitions = json.loads(decision_file.read_text())["repetitions"]
        if not 1 <= repeat <= len(repetitions):
            raise KeyError("측정 회차를 찾을 수 없습니다.")
        drops = repetitions[repeat - 1].get("regressions", [])
        if not 0 <= index < len(drops):
            raise KeyError("회귀 문항을 찾을 수 없습니다.")
        drop = drops[index]
        evidence = {"case_id": drop["case_id"], "position": drop["position"]}
        for arm, trace_key in (("baseline", "before_trace"), ("candidate", "after_trace")):
            folder = decision_file.parent / f"repeat-{repeat:02d}" / arm
            trace_id = drop[trace_key]
            requests = folder / "requests.jsonl"
            request = None
            if requests.is_file():
                with requests.open() as lines:
                    for line in lines:
                        row = json.loads(line)
                        if (row["trace_id"] == trace_id and row["case_id"] == drop["case_id"]
                                and row.get("schedule_index") == drop["position"]):
                            request = row
                            break
            spans = []
            traces = folder / "traces.jsonl"
            if request and traces.is_file():
                with traces.open() as lines:
                    spans = [span for line in lines if (span := json.loads(line))["traceId"] == trace_id]
            evidence[arm] = {"trace_id": trace_id, "request": request, "spans": spans}
        return evidence

    def artifact(self, target, key, name):
        choices = {
            "decision.json",
            "decision.md",
            "autobuild.json",
            "status.json",
            "runner.log",
        }
        if name not in choices or not any(r["id"] == key for r in self.rows(target)):
            raise KeyError(key)
        path = (
            self.root / (key + ".log")
            if name == "runner.log"
            else self.root / key / name
        )
        if not path.is_file():
            raise KeyError(name)
        return path
