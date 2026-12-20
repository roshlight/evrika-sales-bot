"""Read-only dashboard over the live EdPalm SQLite database.

The dashboard never writes to the production store: it opens the same WAL
SQLite file in read-only mode and serves aggregated metrics. Listening is
loopback-only by default; access from outside is via an SSH tunnel plus a
bearer token.
"""
from __future__ import annotations

import hmac
import json
import logging
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
log = logging.getLogger('edpalm.dashboard')

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / 'data' / 'edpalm.sqlite3'
DASHBOARD_PAGE = Path(__file__).resolve().parent / 'dashboard.html'


def _read_only_connect(path: Path) -> sqlite3.Connection:
    """Open the production database in read-only WAL mode.

    WAL allows concurrent reads while the bot keeps writing; nothing here
    ever issues a write, so the running transport is never blocked.
    """
    if not Path(path).exists():
        raise FileNotFoundError(f'database not found: {path}')
    uri = path.resolve().as_uri() + '?mode=ro'
    conn = sqlite3.connect(uri, uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA query_only=ON')
    return conn


def fetch_all(sql: str, args: tuple = ()) -> list[dict]:
    conn = _read_only_connect(DB_PATH)
    try:
        return [dict(r) for r in conn.execute(sql, args)]
    finally:
        conn.close()


def fetch_one(sql: str, args: tuple = ()):
    rows = fetch_all(sql, args)
    return rows[0] if rows else None


def _percentile(sorted_values: list[float], fraction: float) -> float | None:
    if not sorted_values:
        return None
    index = min(len(sorted_values) - 1, max(0, round(fraction * (len(sorted_values) - 1))))
    return sorted_values[index]


def _median(values: list[float]) -> float | None:
    return _percentile(sorted(values), 0.5)


def _p90(values: list[float]) -> float | None:
    return _percentile(sorted(values), 0.9)


def _iso_at_midnight_utc(days_ago: int) -> str:
    day = datetime.now(timezone.utc) - timedelta(days=days_ago)
    return day.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()


def _parse_ts(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None
