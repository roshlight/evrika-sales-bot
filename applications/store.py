"""Transactional customer applications and public status projection."""

from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal, get_args

ApplicationStatus = Literal["new", "in_progress", "waiting_customer", "resolved", "closed"]
STATUSES = get_args(ApplicationStatus)
_OPEN = ("new", "in_progress", "waiting_customer")
_SOURCES = {"consultation", "sales_experiment"}
_TRANSITIONS = {
    "new": {"in_progress", "waiting_customer", "resolved", "closed"},
    "in_progress": {"waiting_customer", "resolved", "closed"},
    "waiting_customer": {"in_progress", "resolved", "closed"},
    "resolved": {"closed"},
    "closed": set(),
}
_STAFF_FIELDS = "number, status, telegram_user_id, source, customer_message, created_at, updated_at, version"


class ApplicationNotFound(LookupError):
    pass


class ApplicationConflict(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _validate_user_id(user_id: int) -> None:
    if type(user_id) is not int or not 0 < user_id <= 2**63 - 1:
        raise ValueError("A valid Telegram user ID is required")


class ApplicationStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.executescript(
                """
                PRAGMA journal_mode = WAL;
                CREATE TABLE IF NOT EXISTS customer_applications (
                    id INTEGER PRIMARY KEY,
                    number TEXT GENERATED ALWAYS AS (printf('EV-%05d', id)) STORED UNIQUE,
                    telegram_user_id INTEGER NOT NULL CHECK (telegram_user_id > 0),
                    source TEXT NOT NULL CHECK (source IN ('consultation', 'sales_experiment')),
                    status TEXT NOT NULL CHECK (status IN ('new', 'in_progress', 'waiting_customer', 'resolved', 'closed')),
                    customer_message TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1
                );
                CREATE UNIQUE INDEX IF NOT EXISTS one_open_application
                ON customer_applications(telegram_user_id)
                WHERE status IN ('new', 'in_progress', 'waiting_customer');
                CREATE INDEX IF NOT EXISTS applications_by_customer
                ON customer_applications(telegram_user_id, id DESC);
                CREATE TABLE IF NOT EXISTS application_history (
                    id INTEGER PRIMARY KEY,
                    application_id INTEGER NOT NULL REFERENCES customer_applications(id),
                    status TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    customer_message TEXT,
                    internal_note TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS application_history_by_application
                ON application_history(application_id, id DESC);
                CREATE TABLE IF NOT EXISTS customer_telegram_health (
                    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                    state TEXT NOT NULL CHECK (state IN ('online', 'error')),
                    checked_at TEXT NOT NULL
                );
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

    @staticmethod
    def _audit(
        db: sqlite3.Connection, application_id: int, status: str, actor: str, actor_id: str,
        customer_message: str | None, internal_note: str | None, now: str,
    ) -> None:
        db.execute(
            """
            INSERT INTO application_history (
                application_id, status, actor, actor_id, customer_message, internal_note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (application_id, status, actor, actor_id, customer_message, internal_note, now),
        )

    def ensure_open(self, telegram_user_id: int, *, source: str) -> dict:
        """Create a request or find the customer's current nonterminal request."""
        _validate_user_id(telegram_user_id)
        if source not in _SOURCES:
            raise ValueError("Unknown application source")
        with self._transaction(write=True) as db:
            existing = db.execute(
                f"""
                SELECT {_STAFF_FIELDS}
                FROM customer_applications
                WHERE telegram_user_id=? AND status IN (?, ?, ?)
                """,
                (telegram_user_id, *_OPEN),
            ).fetchone()
            if existing is not None:
                return dict(existing)

            now = _now()
            inserted = db.execute(
                """
                INSERT INTO customer_applications (telegram_user_id, source, status, created_at, updated_at)
                VALUES (?, ?, 'new', ?, ?)
                """,
                (telegram_user_id, source, now, now),
            ).lastrowid
            self._audit(db, inserted, "new", "Evrika", "system", None, None, now)
            return dict(db.execute(
                f"SELECT {_STAFF_FIELDS} FROM customer_applications WHERE id=?",
                (inserted,),
            ).fetchone())

    def for_customer(self, telegram_user_id: int) -> list[dict]:
        _validate_user_id(telegram_user_id)
        with self._connection() as db:
            return [dict(row) for row in db.execute(
                """
                SELECT number, status, customer_message, created_at, updated_at FROM customer_applications
                WHERE telegram_user_id=? ORDER BY id DESC LIMIT 5
                """,
                (telegram_user_id,),
            )]

    @staticmethod
    def _counts(db: sqlite3.Connection) -> dict[str, int]:
        counts = dict.fromkeys(STATUSES, 0)
        counts.update(dict(db.execute("SELECT status, COUNT(*) FROM customer_applications GROUP BY status")))
        return counts

    def counts(self) -> dict[str, int]:
        with self._connection() as db:
            return self._counts(db)

    def list(self, *, status: str | None = None, query: str = "") -> dict:
        if status is not None and status not in STATUSES:
            raise ValueError("Unknown application status")
        cleaned = query.strip().upper()
        number_match = cleaned.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions = []
        params = []
        if status:
            conditions.append("status=?")
            params.append(status)
        if cleaned:
            conditions.append("(number LIKE ? ESCAPE '\\' OR CAST(telegram_user_id AS TEXT)=?)")
            params.extend((f"%{number_match}%", cleaned))
        where = "WHERE " + " AND ".join(conditions) if conditions else ""
        with self._transaction() as db:
            items = [dict(row) for row in db.execute(
                f"SELECT {_STAFF_FIELDS} FROM customer_applications {where} ORDER BY updated_at DESC, id DESC",
                params,
            )]
            return {"items": items, "counts": self._counts(db)}

    @staticmethod
    def _find(db: sqlite3.Connection, number: str) -> sqlite3.Row:
        current = db.execute(
            f"SELECT id, {_STAFF_FIELDS} FROM customer_applications WHERE number=?",
            (number.strip().upper(),),
        ).fetchone()
        if current is None:
            raise ApplicationNotFound("Заявка не найдена")
        return current

    @staticmethod
    def _detail(db: sqlite3.Connection, row: sqlite3.Row) -> dict:
        record = dict(row)
        application_id = record.pop("id")
        record["history"] = [dict(entry) for entry in db.execute(
            """
            SELECT status, actor, customer_message, internal_note, created_at
            FROM application_history WHERE application_id=? ORDER BY id DESC
            """,
            (application_id,),
        )]
        return record

    def get(self, number: str) -> dict:
        with self._transaction() as db:
            return self._detail(db, self._find(db, number))

    def update(
        self, number: str, *, status: str, version: int, actor: str, actor_id: str,
        customer_message: str | None = None, internal_note: str | None = None,
    ) -> dict:
        if status not in STATUSES:
            raise ValueError("Unknown application status")
        with self._transaction(write=True) as db:
            current = self._find(db, number)
            if current["version"] != version:
                raise ApplicationConflict("Заявка изменилась. Обновите её перед сохранением")
            if status != current["status"] and status not in _TRANSITIONS[current["status"]]:
                raise ApplicationConflict("Переход между этими статусами невозможен")

            public_changed = customer_message is not None and customer_message != current["customer_message"]
            if status == current["status"] and not public_changed and not internal_note:
                return self._detail(db, current)

            now = _now()
            db.execute(
                """
                UPDATE customer_applications
                SET status=?, customer_message=COALESCE(?, customer_message), updated_at=?, version=version+1
                WHERE id=?
                """,
                (status, customer_message, now, current["id"]),
            )
            self._audit(
                db, current["id"], status, actor, actor_id,
                customer_message if public_changed else None, internal_note or None, now,
            )
            return self._detail(db, self._find(db, number))

    def set_telegram_health(self, state: str) -> None:
        if state not in {"online", "error"}:
            raise ValueError("Unknown Telegram health state")
        with self._connection() as db:
            db.execute(
                """
                INSERT INTO customer_telegram_health VALUES (1, ?, ?)
                ON CONFLICT(singleton) DO UPDATE SET state=excluded.state, checked_at=excluded.checked_at
                """,
                (state, _now()),
            )

    def telegram_health(self) -> dict:
        with self._connection() as db:
            row = db.execute(
                "SELECT state, checked_at FROM customer_telegram_health WHERE singleton=1"
            ).fetchone()
        if row is None:
            return {"state": "unknown", "checked_at": None}
        result = dict(row)
        age = datetime.now(timezone.utc) - datetime.fromisoformat(result["checked_at"])
        if result["state"] == "online" and age > timedelta(seconds=90):
            result["state"] = "stale"
        return result
