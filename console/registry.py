"""Persistent inventory, bounded telemetry and model-level gateway policy."""

import json
import os
from pathlib import Path
import sqlite3
from time import time
from uuid import uuid4
from contextlib import contextmanager


class Registry:
    def __init__(self, directory=None):
        root = Path(directory or os.getenv("INFERENCE_OPTIMIZER_DATA", "runs/console"))
        root.mkdir(parents=True, exist_ok=True)
        legacy = root / "pit.db"
        self.path = legacy if legacy.exists() else root / "optimizer.db"
        with self.connection() as db:
            db.executescript("""
            pragma journal_mode=WAL;
            create table if not exists targets (id text primary key, config text not null);
            create table if not exists samples (id integer primary key, target text not null references targets on delete cascade, data text not null);
            create index if not exists sample_target on samples(target,id desc);
            create table if not exists policies (target text references targets on delete cascade, model text, cap integer, primary key(target,model));
            create table if not exists traffic (target text references targets on delete cascade, model text, requests integer, errors integer, tokens integer, last_ms real, primary key(target,model));
            create table if not exists gateway_samples (
                id integer primary key, target text not null references targets on delete cascade,
                model text not null, at real not null, ms real not null, failed integer not null);
            create index if not exists gateway_samples_target on gateway_samples(target,id desc);
            create table if not exists planned (
                target text references targets on delete cascade, recipe text not null,
                created real not null, primary key(target, recipe));
            create table if not exists plan_history (
                id integer primary key, target text references targets on delete cascade,
                recipe text not null, at real not null);
            create index if not exists plan_history_target on plan_history(target, id desc);
            create table if not exists operator_notes (
                id integer primary key, target text references targets on delete cascade,
                at real not null, body text not null);
            create index if not exists notes_target on operator_notes(target, id desc);
            create table if not exists changes (id integer primary key, target text references targets on delete cascade, model text, at real, cap integer);
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=8)
        db.execute("pragma foreign_keys=on")
        try:
            with db:
                yield db
        finally:
            db.close()

    def register(self, config, key=None):
        key = key or uuid4().hex[:16]
        with self.connection() as db:
            db.execute(
                "insert or ignore into targets values (?,?)", (key, json.dumps(config))
            )
        return key

    def targets(self):
        with self.connection() as db:
            return [
                dict(json.loads(c), id=k)
                for k, c in db.execute("select id,config from targets order by rowid")
            ]

    def inventory(self):
        with self.connection() as db:
            rows = db.execute("""select t.id,t.config,(select data from samples where target=t.id
                order by id desc limit 1) from targets t order by t.rowid""")
            return [
                dict(
                    target=dict(json.loads(config), id=key),
                    latest=json.loads(data) if data else {},
                )
                for key, config, data in rows
            ]

    def current(self, key):
        with self.connection() as db:
            row = db.execute(
                "select data from samples where target=? order by id desc limit 1",
                (key,),
            ).fetchone()
            policies = dict(
                db.execute("select model,cap from policies where target=?", (key,))
            )
        return dict(
            target=self.target(key),
            latest=json.loads(row[0]) if row else {},
            policies=policies,
        )

    def target(self, key):
        with self.connection() as db:
            row = db.execute("select config from targets where id=?", (key,)).fetchone()
        if not row:
            raise KeyError("등록 대상을 찾을 수 없습니다.")
        return dict(json.loads(row[0]), id=key)

    def remove(self, key):
        with self.connection() as db:
            db.execute("delete from targets where id=?", (key,))

    def record(self, key, sample):
        with self.connection() as db:
            if not db.execute("select 1 from targets where id=?", (key,)).fetchone():
                return
            db.execute(
                "insert into samples(target,data) values (?,?)",
                (key, json.dumps(sample, allow_nan=False)),
            )
            db.execute(
                "delete from samples where target=? and id not in (select id from samples where target=? order by id desc limit 240)",
                (key, key),
            )

    def queue_plan(self, key, recipe):
        self.target(key)
        with self.connection() as db:
            now = time()
            inserted = db.execute("insert into planned values (?,?,?) on conflict(target,recipe) do nothing",
                                  (key, recipe, now))
            if inserted.rowcount:
                db.execute("insert into plan_history(target,recipe,at) values (?,?,?)", (key,recipe,now))

    def note(self, key, text):
        self.target(key)
        body = text.strip()
        if not body:
            raise ValueError("메모 내용을 입력하세요.")
        with self.connection() as db:
            db.execute("insert into operator_notes(target,at,body) values (?,?,?)", (key,time(),body))

    def workspace(self, key):
        with self.connection() as db:
            planned = [dict(recipe=r, created=t) for r,t in db.execute(
                "select recipe,created from planned where target=? order by created desc", (key,))]
            plan_history = [dict(recipe=r, at=t) for r,t in db.execute(
                "select recipe,at from plan_history where target=? order by id desc limit 100", (key,))]
            notes = [dict(at=t, body=b) for t,b in db.execute(
                "select at,body from operator_notes where target=? order by id desc limit 100", (key,))]
            requests = [dict(zip(("id","model","at","ms","failed"), r)) for r in db.execute(
                "select id,model,at,ms,failed from gateway_samples where target=? order by ms desc,id desc limit 5",
                (key,))]
        return {"planned": planned, "plan_history": plan_history, "notes": notes, "slow_gateway": requests}

    def detail(self, key):
        target = self.target(key)
        with self.connection() as db:
            snapshots = [
                json.loads(row[0])
                for row in db.execute(
                    "select data from samples where target=? order by id desc limit 240",
                    (key,),
                )
            ]
            policies = dict(
                db.execute("select model,cap from policies where target=?", (key,))
            )
            traffic = [
                dict(zip(("model", "requests", "errors", "tokens", "last_ms"), r))
                for r in db.execute(
                    "select model,requests,errors,tokens,last_ms from traffic where target=?",
                    (key,),
                )
            ]
            changes = [
                dict(zip(("model", "at", "cap"), r))
                for r in db.execute(
                    "select model,at,cap from changes where target=? order by id desc limit 20",
                    (key,),
                )
            ]
        latest = snapshots[0] if snapshots else {}
        return dict(
            target=target,
            latest=latest,
            history=[
                {
                    k: s.get(k)
                    for k in ("at", "latency", "waiting", "kv", "gpu_util", "status")
                }
                for s in reversed(snapshots)
            ],
            policies=policies,
            traffic=traffic,
            changes=changes,

        )

    def policy(self, key, model, cap):
        with self.connection() as db:
            if cap is None:
                db.execute(
                    "delete from policies where target=? and model=?", (key, model)
                )
            else:
                db.execute(
                    "insert or replace into policies values (?,?,?)", (key, model, cap)
                )
            db.execute(
                "insert into changes(target,model,at,cap) values (?,?,?,?)",
                (key, model, time(), cap),
            )

    def usage(self, key, model, failed, tokens, ms):
        with self.connection() as db:
            db.execute(
                """insert into traffic values (?,?,1,?,?,?) on conflict(target,model) do update set
                requests=requests+1,errors=errors+excluded.errors,tokens=tokens+excluded.tokens,last_ms=excluded.last_ms""",
                (key, model, int(failed), tokens, ms),
            )
            db.execute("insert into gateway_samples(target,model,at,ms,failed) values(?,?,?,?,?)",
                       (key, model, time(), ms, int(failed)))
            db.execute("""delete from gateway_samples where target=? and id <= (
                select id from gateway_samples where target=? order by id desc limit 1 offset 100)""",
                       (key, key))
