"""Telegram treatments and live metrics with a fake transport and real SQLite."""
from __future__ import annotations

import asyncio
import json
import sqlite3
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import test_bot_delivery as fixtures
from applications.store import ApplicationStore
from evrika.settings import Settings
from evrika.store import Store
from evrika.telegram_app import serve
from experiments.store import ExperimentStore


class Telegram(fixtures.Telegram):
    def __init__(self, scenario):
        super().__init__(scenario)
        self.manager_notified = asyncio.Event()

    def on(self, event_type):
        def register(handler):
            if event_type.outgoing:
                self.outgoing = handler
            else:
                self.incoming = handler
            return handler
        return register

    async def send_message(self, chat_id, text, **kwargs):
        await super().send_message(chat_id, text, **kwargs)
        if chat_id == fixtures.MANAGER_ID:
            self.manager_notified.set()

    async def manual_reply(self, message_id: int) -> None:
        await self.outgoing(SimpleNamespace(
            id=message_id, chat_id=fixtures.CUSTOMER_ID, is_private=True, raw_text="Ответ продавца",
        ))


class ExperimentDeliveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.path = self.root / "experiments.sqlite3"
        self.config = replace(
            Settings.from_env(telegram_required=False),
            target_usernames=(), target_user_ids=(fixtures.CUSTOMER_ID,),
            allow_all_private_chats=False, admin_chat_id=fixtures.MANAGER_ID,
            debounce_seconds=0.01, experiments_enabled=True,
            experiments_db_path=str(self.path), experiments_secret="local-test-secret",
        )
        self.analytics = ExperimentStore(self.path, self.config.experiments_secret)

    def start_experiment(self, mode, delay=0):
        experiment = self.analytics.create({
            "name": "Проверка канала продаж",
            "hypothesis": "",
            "variants": [
                {"id": arm, "name": arm.upper(), "weight": 50, "mode": mode, "delay_seconds": delay}
                for arm in ("a", "b")
            ],
            "metrics": ["reply_rate", "handoff_rate", "lead_rate", "mean_response_seconds"],
            "primary_metric": "reply_rate",
        })
        self.analytics.set_status(experiment["id"], "running")
        return experiment["id"]

    async def run_bot(self, telegram, generate, config=None):
        with (
            patch("telethon.TelegramClient", return_value=telegram),
            patch("evrika.telegram_app.Bedrock"),
            patch("evrika.telegram_app.DATA", self.root),
            patch("evrika.telegram_app.BITRIX_OUTBOX", self.root / "leads.jsonl"),
            patch("evrika.telegram_app.Engine.make_reply", new=generate),
            patch("evrika.telegram_app.typing_seconds", return_value=0),
            patch("evrika.telegram_app.pre_message_pause", return_value=0),
        ):
            await serve(config or self.config)

    def metrics(self, experiment_id):
        variants = self.analytics.results(experiment_id)["variants"]
        self.assertEqual(sum(variant["participants"] for variant in variants), 1)
        return next(variant["metrics"] for variant in variants if variant["participants"])

    async def test_human_treatment_counts_notified_manager_and_first_manual_reply_separately(self):
        experiment_id = self.start_experiment("human")

        async def generate(_engine):
            self.fail("A human assignment must never invoke the AI")

        async def scenario(telegram):
            await telegram.incoming(fixtures.Event(11, "Приватный вопрос"))
            await telegram.manager_notified.wait()
            self.assertEqual(self.metrics(experiment_id)["reply_rate"]["value"], 0)
            self.assertEqual(self.metrics(experiment_id)["handoff_rate"]["value"], 1)
            await telegram.incoming(fixtures.Event(11, "Приватный вопрос"))
            await telegram.incoming(fixtures.Event(12, "Уточнение"))
            await asyncio.sleep(0.03)
            await telegram.manual_reply(9)
            self.assertEqual(self.metrics(experiment_id)["reply_rate"]["value"], 0)
            await telegram.manual_reply(13)
            await telegram.manual_reply(14)

        telegram = Telegram(scenario)
        await self.run_bot(telegram, generate)
        self.assertEqual([chat_id for chat_id, _ in telegram.sent], [fixtures.MANAGER_ID])
        self.assertNotIn("Приватный вопрос", telegram.sent[0][1])
        applications = ApplicationStore(self.path)
        ticket = applications.for_customer(fixtures.CUSTOMER_ID)[0]
        self.assertIn(ticket["number"], telegram.sent[0][1])
        self.assertEqual(applications.get(ticket["number"])["source"], "sales_experiment")
        self.assertEqual(self.metrics(experiment_id)["reply_rate"]["value"], 1)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM events WHERE event='response'").fetchone()[0], 1)
            self.assertNotIn("Приватный вопрос", "\n".join(db.iterdump()))
            self.assertNotIn("telegram:101", "\n".join(db.iterdump()))

    async def test_ai_hold_uses_original_request_and_measures_after_delivery(self):
        experiment_id = self.start_experiment("ai", delay=1)
        calls = []

        async def generate(engine):
            calls.append([row[2] for row in engine.store.recent_messages(10)])
            return json.dumps({"messages": ["Ответ ИИ"], "crm_state": {"lead_category": "WARM"}})

        async def scenario(telegram):
            started = time.monotonic()
            await telegram.incoming(fixtures.Event(31, "Первое сообщение"))
            await asyncio.sleep(0.08)
            self.assertEqual(calls, [])
            await telegram.incoming(fixtures.Event(32, "Уточнение"))
            await telegram.customer_replied.wait()
            self.assertGreaterEqual(time.monotonic() - started, 0.99)

        telegram = Telegram(scenario)
        await self.run_bot(telegram, generate)
        self.assertEqual(calls, [["Первое сообщение", "Уточнение"]])
        metrics = self.metrics(experiment_id)
        self.assertEqual(metrics["reply_rate"]["value"], 1)
        self.assertEqual(metrics["lead_rate"]["value"], 1)
        self.assertGreaterEqual(metrics["mean_response_seconds"]["value"], 0.99)

    async def test_human_request_is_recovered_after_restart_without_fallback(self):
        experiment_id = self.start_experiment("human")

        async def generate(_engine):
            self.fail("Missing manager configuration must not trigger the AI")

        async def no_manager(telegram):
            await telegram.incoming(fixtures.Event(21, "Запрос"))
            await asyncio.sleep(0.03)

        first = Telegram(no_manager)
        await self.run_bot(first, generate, replace(self.config, admin_chat_id=0))
        self.assertEqual(first.sent, [])
        chat_path = self.root / f"chat_{fixtures.CUSTOMER_ID}.sqlite3"
        store = Store(chat_path)
        try:
            self.assertIsNotNone(store.latest_pending())
        finally:
            store.close()
        self.analytics.set_status(experiment_id, "paused")

        async def recovered(telegram):
            await telegram.manager_notified.wait()
            await telegram.manual_reply(22)

        second = Telegram(recovered)
        await self.run_bot(second, generate)
        self.assertEqual([chat_id for chat_id, _ in second.sent], [fixtures.MANAGER_ID])
        self.assertEqual(self.metrics(experiment_id)["reply_rate"]["value"], 1)
