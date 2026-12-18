"""Persist treatment and timing alongside the existing Telegram work queue."""
from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from evrika.store import Store

if TYPE_CHECKING:
    from experiments.store import ExperimentStore

LOG = logging.getLogger("evrika")
_TURN_FLAG = "experiment_turn"


@dataclass(frozen=True)
class ExperimentTurn:
    first_message_id: int
    received_at: float
    assignment: dict | None
    notification_attempted: bool = False

    @property
    def mode(self) -> str:
        return self.assignment["mode"] if self.assignment else ""

    def save(self, store: Store) -> None:
        store.set_flag(_TURN_FLAG, json.dumps(asdict(self)))

    @staticmethod
    def clear(store: Store) -> None:
        store.set_flag(_TURN_FLAG, "")

    @classmethod
    def load(cls, store: Store) -> ExperimentTurn | None:
        raw = store.get_flag(_TURN_FLAG)
        if not raw:
            return None
        turn = cls(**json.loads(raw))
        origin = store.pending_origin()
        return turn if origin and turn.first_message_id == origin[0] else None

    async def hold(self, wake: asyncio.Event) -> bool:
        delay = self.assignment["delay_seconds"] if self.assignment else 0
        remaining = self.received_at + delay - time.time()
        if remaining <= 0:
            return True
        try:
            await asyncio.wait_for(wake.wait(), timeout=remaining)
        except asyncio.TimeoutError:
            return True
        return False

    def record(self, experiments: ExperimentStore | None, event: str) -> None:
        if experiments is None or self.assignment is None:
            return
        value = max(0.0, time.time() - self.received_at) if event == "response" else None
        try:
            experiments.record(
                self.assignment, event, key=f"{event}:{self.first_message_id}", value=value
            )
        except Exception as exc:
            LOG.error("Failed to record experiment %s: %s", event, type(exc).__name__)


def resolve_turn(
    experiments: ExperimentStore, store: Store, user_id: int,
    observed: tuple[int, float] | None = None,
) -> ExperimentTurn | None:
    if current := ExperimentTurn.load(store):
        return current
    origin = store.pending_origin()
    if origin is None:
        return None
    first_id, created_at = origin
    if observed and first_id == observed[0]:
        received_at = observed[1]
    else:
        received_at = datetime.fromisoformat(created_at).replace(tzinfo=timezone.utc).timestamp()
    turn = ExperimentTurn(first_id, received_at, experiments.assign(f"telegram:{user_id}"))
    turn.save(store)
    store.set_flag("experiment_last_mode", turn.mode)
    return turn
