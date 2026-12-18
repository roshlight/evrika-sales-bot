"""Owner bootstrap and revocable, individually issued panel credentials."""

import hashlib
import hmac
import os
import secrets
import sqlite3
import stat
import tempfile
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4

from experiments.store import NotFound

PanelRole = Literal["admin", "operator", "developer", "viewer"]

_CREATE_ACCESS = """
CREATE TABLE panel_access (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'operator', 'developer', 'viewer')),
    token_digest TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    revoked_at TEXT
)
"""


def owner_token_path(database: Path) -> Path:
    return database.with_name(f"{database.stem}-admin.token")


def _read_owner_token(path: Path) -> str:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, encoding="utf-8") as file:
        if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
            raise RuntimeError("The owner token path must point to a regular file")
        if hasattr(os, "fchmod"):
            os.fchmod(file.fileno(), 0o600)
        token = file.read().strip()
    if not token:
        raise RuntimeError("The owner token file is empty")
    return token


def _load_owner_token(path: Path) -> str:
    try:
        return _read_owner_token(path)
    except FileNotFoundError:
        pass

    path.parent.mkdir(parents=True, exist_ok=True)
    # Publish only a completely written file. A concurrent worker that wins the
    # link race establishes the credential for all workers sharing this database.
    draft = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", prefix=".experiments-owner-", suffix=".token",
            dir=path.parent, delete=False,
        ) as file:
            draft = Path(file.name)
            file.write(secrets.token_urlsafe(32) + "\n")
            file.flush()
            os.fsync(file.fileno())
        try:
            os.link(draft, path)
        except FileExistsError:
            pass
        return _read_owner_token(path)
    finally:
        if draft is not None:
            draft.unlink(missing_ok=True)


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


@dataclass(frozen=True)
class Identity:
    role: PanelRole
    name: str
    credential_id: str | None = None


class PanelAccess:
    def __init__(self, path: Path, owner_token: str | None = None):
        self.path = path
        self._owner_digest = _digest(owner_token or _load_owner_token(owner_token_path(path)))
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            schema = db.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='panel_access'"
            ).fetchone()
            if schema is None:
                db.execute(_CREATE_ACCESS)
            elif any(role not in schema["sql"] for role in ("'operator'", "'developer'")):
                db.execute("ALTER TABLE panel_access RENAME TO panel_access_legacy")
                db.execute(_CREATE_ACCESS)
                db.execute(
                    """
                    INSERT INTO panel_access (id, name, role, token_digest, created_at, revoked_at)
                    SELECT id, name, role, token_digest, created_at, revoked_at
                    FROM panel_access_legacy ORDER BY rowid
                    """
                )
                db.execute("DROP TABLE panel_access_legacy")

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        return db

    def verify(self, token: str) -> Identity | None:
        digest = _digest(token)
        if hmac.compare_digest(digest, self._owner_digest):
            return Identity(role="admin", name="Владелец")
        with closing(self._connect()) as db:
            record = db.execute(
                "SELECT id, name, role FROM panel_access WHERE token_digest=? AND revoked_at IS NULL",
                (digest,),
            ).fetchone()
        return Identity(role=record["role"], name=record["name"], credential_id=record["id"]) if record else None

    def list(self) -> list[dict]:
        with closing(self._connect()) as db:
            return [dict(row) for row in db.execute(
                "SELECT id, name, role, created_at, revoked_at FROM panel_access ORDER BY created_at DESC, rowid DESC"
            )]

    def issue(self, name: str, role: PanelRole) -> dict:
        token = secrets.token_urlsafe(32)
        record = {"id": uuid4().hex, "name": name, "role": role, "created_at": _timestamp(), "revoked_at": None}
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO panel_access VALUES (?, ?, ?, ?, ?, NULL)",
                (record["id"], name, role, _digest(token), record["created_at"]),
            )
        return {**record, "token": token}

    def revoke(self, credential_id: str) -> dict:
        with closing(self._connect()) as db, db:
            db.execute(
                "UPDATE panel_access SET revoked_at=? WHERE id=? AND revoked_at IS NULL",
                (_timestamp(), credential_id),
            )
            result = db.execute(
                "SELECT id, name, role, created_at, revoked_at FROM panel_access WHERE id=?",
                (credential_id,),
            ).fetchone()
            if result is None:
                raise NotFound("Доступ не найден")
            return dict(result)
