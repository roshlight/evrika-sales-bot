"""Transactional experiment assignment and event storage."""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import random
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from experiments.stats import compare, summarize

_EVENTS = {"response", "handoff", "lead", "conversion"}
_TRANSITIONS = {
    "draft": {"running"},
    "running": {"paused", "completed"},
    "paused": {"running", "completed"},
    "completed": set(),
}


class NotFound(LookupError):
    pass


class Conflict(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class ExperimentStore:
    def __init__(self, path: str | Path, secret: str):
        if not secret:
            raise ValueError("A nonempty experiment secret is required")
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._secret = secret.encode()
        with self._connection() as db:
            db.executescript(
                """
                PRAGMA journal_mode = WAL;
                CREATE TABLE IF NOT EXISTS experiments (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    hypothesis TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('draft','running','paused','completed')),
                    variants TEXT NOT NULL,
                    metrics TEXT NOT NULL,
                    primary_metric TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    started_at TEXT
                );
                CREATE UNIQUE INDEX IF NOT EXISTS only_one_running_experiment
                ON experiments(status) WHERE status = 'running';
                CREATE TABLE IF NOT EXISTS assignments (
                    experiment_id TEXT NOT NULL REFERENCES experiments(id),
                    subject_key TEXT NOT NULL,
                    data TEXT NOT NULL CHECK (data IN ('live','demo')),
                    variant_id TEXT NOT NULL CHECK (variant_id IN ('a','b')),
                    assigned_at TEXT NOT NULL,
                    PRIMARY KEY (experiment_id, subject_key, data)
                );
                CREATE TABLE IF NOT EXISTS events (
                    experiment_id TEXT NOT NULL,
                    subject_key TEXT NOT NULL,
                    data TEXT NOT NULL,
                    event TEXT NOT NULL CHECK (event IN ('response','handoff','lead','conversion')),
                    event_key TEXT NOT NULL,
                    value REAL,
                    recorded_at TEXT NOT NULL,
                    PRIMARY KEY (experiment_id, subject_key, data, event, event_key),
                    FOREIGN KEY (experiment_id, subject_key, data)
                    REFERENCES assignments(experiment_id, subject_key, data)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS first_response_only
                ON events (experiment_id, subject_key, data) WHERE event = 'response';
                """
            )

    @contextmanager
    def _connection(self):
        with closing(sqlite3.connect(self.path, isolation_level=None, timeout=5)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            yield db

    @contextmanager
    def _transaction(self, *, write: bool = False):
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            with db:
                yield db

    def _hash(self, namespace: str, value: str) -> str:
        return hmac.new(self._secret, f"{namespace}\0{value}".encode(), hashlib.sha256).hexdigest()

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict:
        experiment = dict(row)
        experiment["variants"] = json.loads(row["variants"])
        experiment["metrics"] = json.loads(row["metrics"])
        return experiment

    def _get(self, db: sqlite3.Connection, experiment_id: str) -> dict:
        row = db.execute("SELECT * FROM experiments WHERE id = ?", (experiment_id,)).fetchone()
        if row is None:
            raise NotFound("Эксперимент не найден")
        return self._decode(row)

    @staticmethod
    def _settings(settings: dict) -> tuple:
        return (
            settings["name"], settings["hypothesis"], json.dumps(settings["variants"]),
            json.dumps(settings["metrics"]), settings["primary_metric"],
        )

    def create(self, settings: dict) -> dict:
        experiment_id = uuid4().hex
        with self._transaction(write=True) as db:
            db.execute(
                """
                INSERT INTO experiments
                    (id, name, hypothesis, variants, metrics, primary_metric, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'draft', ?)
                """,
                (experiment_id, *self._settings(settings), _now()),
            )
            return self._get(db, experiment_id)

    def list(self) -> list[dict]:
        with self._connection() as db:
            return [
                self._decode(row)
                for row in db.execute("SELECT * FROM experiments ORDER BY created_at DESC, rowid DESC")
            ]

    def get(self, experiment_id: str) -> dict:
        with self._connection() as db:
            return self._get(db, experiment_id)

    def update(self, experiment_id: str, settings: dict) -> dict:
        with self._transaction(write=True) as db:
            if self._get(db, experiment_id)["status"] != "draft":
                raise Conflict("Условия можно изменить только в черновике")
            db.execute(
                """
                UPDATE experiments SET name=?, hypothesis=?, variants=?, metrics=?, primary_metric=?
                WHERE id=?
                """,
                (*self._settings(settings), experiment_id),
            )
            db.execute("DELETE FROM events WHERE experiment_id=? AND data='demo'", (experiment_id,))
            db.execute("DELETE FROM assignments WHERE experiment_id=? AND data='demo'", (experiment_id,))
            return self._get(db, experiment_id)

    def set_status(self, experiment_id: str, status: str) -> dict:
        with self._transaction(write=True) as db:
            experiment = self._get(db, experiment_id)
            current = experiment["status"]
            if current == status:
                return experiment
            if status not in _TRANSITIONS[current]:
                raise Conflict("Переход между этими статусами невозможен")
            if status == "running":
                active = db.execute("SELECT id FROM experiments WHERE status='running'").fetchone()
                if active is not None:
                    raise Conflict("Приостановите текущий эксперимент перед запуском другого")
            started_at = experiment["started_at"] or (_now() if status == "running" else None)
            db.execute(
                "UPDATE experiments SET status=?, started_at=? WHERE id=?",
                (status, started_at, experiment_id),
            )
            return self._get(db, experiment_id)

    def _variant(self, experiment: dict, subject_key: str) -> dict:
        by_id = {variant["id"]: variant for variant in experiment["variants"]}
        digest = self._hash("bucket", f"{experiment['id']}:{subject_key}")
        return by_id["a"] if int(digest[:16], 16) % 100 < by_id["a"]["weight"] else by_id["b"]

    @staticmethod
    def _assignment(experiment: dict, subject_key: str, variant: dict) -> dict:
        return {
            "experiment_id": experiment["id"],
            "subject_key": subject_key,
            "variant_id": variant["id"],
            "mode": variant["mode"],
            "delay_seconds": variant["delay_seconds"],
        }

    def assign(self, subject: str) -> dict | None:
        if not subject:
            raise ValueError("A subject is required")
        subject_key = self._hash("subject", subject)
        with self._transaction(write=True) as db:
            row = db.execute("SELECT * FROM experiments WHERE status='running'").fetchone()
            if row is None:
                return None
            experiment = self._decode(row)
            existing = db.execute(
                "SELECT variant_id FROM assignments WHERE experiment_id=? AND subject_key=? AND data='live'",
                (experiment["id"], subject_key),
            ).fetchone()
            if existing is not None:
                variant = next(v for v in experiment["variants"] if v["id"] == existing["variant_id"])
            else:
                variant = self._variant(experiment, subject_key)
                db.execute(
                    "INSERT INTO assignments VALUES (?, ?, 'live', ?, ?)",
                    (experiment["id"], subject_key, variant["id"], _now()),
                )
            return self._assignment(experiment, subject_key, variant)

    def _insert_event(
        self, db: sqlite3.Connection, experiment_id: str, subject_key: str,
        data: str, event: str, key: str, value: float | None,
    ) -> bool:
        digest = self._hash("event", key)
        result = db.execute(
            "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
            (experiment_id, subject_key, data, event, digest, value, _now()),
        )
        return result.rowcount == 1

    def record(
        self, assignment: dict, event: str, *, key: str, value: float | None = None,
    ) -> bool:
        if event not in _EVENTS or not key:
            raise ValueError("A supported event and a nonempty idempotency key are required")
        if event == "response":
            if value is None or value < 0 or not math.isfinite(value):
                raise ValueError("Response duration must be finite and nonnegative")
        elif value is not None:
            raise ValueError("Only response events carry a numeric value")
        experiment_id, subject_key = assignment["experiment_id"], assignment["subject_key"]
        with self._transaction(write=True) as db:
            existing = db.execute(
                "SELECT variant_id FROM assignments WHERE experiment_id=? AND subject_key=? AND data='live'",
                (experiment_id, subject_key),
            ).fetchone()
            if existing is None or existing["variant_id"] != assignment["variant_id"]:
                return False
            return self._insert_event(db, experiment_id, subject_key, "live", event, key, value)

    def record_for_subject(self, experiment_id: str, subject: str, event: str, *, key: str) -> bool:
        # Operator actions record confirmed outcomes for an existing participant.
        if event not in {"lead", "conversion"} or not subject or not key:
            raise ValueError("A participant, outcome, and nonempty idempotency key are required")
        subject_key = self._hash("subject", subject)
        with self._transaction(write=True) as db:
            self._get(db, experiment_id)
            known = db.execute(
                "SELECT 1 FROM assignments WHERE experiment_id=? AND subject_key=? AND data='live'",
                (experiment_id, subject_key),
            ).fetchone()
            if known is None:
                raise NotFound("Участник не найден в эксперименте")
            return self._insert_event(db, experiment_id, subject_key, "live", event, key, None)

    def simulate(self, experiment_id: str, count: int) -> int:
        rng = random.Random()
        with self._transaction(write=True) as db:
            experiment = self._get(db, experiment_id)
            for _ in range(count):
                subject_key = self._hash("demo", uuid4().hex)
                variant = self._variant(experiment, subject_key)
                db.execute(
                    "INSERT INTO assignments VALUES (?, ?, 'demo', ?, ?)",
                    (experiment_id, subject_key, variant["id"], _now()),
                )
                human = variant["mode"] == "human"
                if rng.random() < (0.77 if human else 0.91):
                    latency = rng.expovariate(1 / (240 if human else 6))
                    self._insert_event(
                        db, experiment_id, subject_key, "demo", "response", "demo",
                        round(variant["delay_seconds"] + latency, 2),
                    )
                for event, chance in (("handoff", 0.42 if human else 0.24), ("lead", 0.32), ("conversion", 0.09)):
                    if rng.random() < chance:
                        self._insert_event(db, experiment_id, subject_key, "demo", event, "demo", None)
        return count

    def results(self, experiment_id: str, data: str = "live") -> dict:
        params = (experiment_id, data)
        with self._transaction() as db:
            experiment = self._get(db, experiment_id)
            participants = dict(db.execute(
                "SELECT variant_id, COUNT(*) FROM assignments WHERE experiment_id=? AND data=? GROUP BY variant_id",
                params,
            ))
            events = list(db.execute(
                """
                SELECT a.variant_id, e.event, COUNT(DISTINCT e.subject_key) AS n
                FROM events e JOIN assignments a USING(experiment_id, subject_key, data)
                WHERE e.experiment_id=? AND e.data=? GROUP BY a.variant_id, e.event
                """,
                params,
            ))
            responses = list(db.execute(
                """
                SELECT a.variant_id, e.value
                FROM events e JOIN assignments a USING(experiment_id, subject_key, data)
                WHERE e.experiment_id=? AND e.data=? AND e.event='response'
                """,
                params,
            ))

        variants = []
        for variant in sorted(experiment["variants"], key=lambda item: item["id"]):
            variant_id = variant["id"]
            total = participants.get(variant_id, 0)
            counts = {event["event"]: event["n"] for event in events if event["variant_id"] == variant_id}
            times = [value for arm, value in responses if arm == variant_id]
            variants.append({
                "id": variant_id,
                "participants": total,
                "metrics": {metric: summarize(metric, total, counts, times) for metric in experiment["metrics"]},
            })
        a, b = variants
        return {
            "experiment": experiment,
            "variants": variants,
            "data": data,
            "comparison": {
                metric: compare(metric, a["metrics"][metric], b["metrics"][metric])
                for metric in experiment["metrics"]
            },
        }
