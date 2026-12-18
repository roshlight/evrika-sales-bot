"""Regression tests for the imported consultation and delivery behavior."""
from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from botocore.exceptions import ClientError

from evrika.reference import find_reference_notes
from evrika.settings import Settings
from evrika.store import Store
from evrika.telegram_app import _message_text, serve


CUSTOMER_ID = 101
MANAGER_ID = 202


class Event:
    is_private = True
    sender_id = CUSTOMER_ID

    def __init__(self, number, text):
        self.id = number
        self.raw_text = text

    async def get_sender(self):
        return SimpleNamespace(bot=False, username="test_customer")


class Telegram:
    def __init__(self, scenario, *, fail_manager=False):
        self.scenario = scenario
        self.fail_manager = fail_manager
        self.sent = []
        self.manager_attempts = 0
        self.customer_replied = asyncio.Event()

    async def start(self):
        pass

    async def get_me(self):
        return SimpleNamespace(id=1)

    def on(self, _event):
        def register(handler):
            self.incoming = handler
            return handler
        return register

    @asynccontextmanager
    async def action(self, *_args):
        yield

    async def send_message(self, chat_id, text, **_kwargs):
        if chat_id == MANAGER_ID:
            self.manager_attempts += 1
            if self.fail_manager:
                raise OSError("network failure")
        self.sent.append((chat_id, text))
        if chat_id == CUSTOMER_ID:
            self.customer_replied.set()

    async def run_until_disconnected(self):
        await asyncio.wait_for(self.scenario(self), timeout=3)

    async def disconnect(self):
        pass


def reply(text, *, handoff=False):
    return json.dumps({
        "messages": [text],
        "crm_state": {"handoff_to_manager": handoff, "client_data": {"name": "<Test>"}},
    })


class ReferenceTests(unittest.TestCase):
    def test_selects_notes_for_the_actual_question(self):
        results = find_reference_notes("Как устроены живые уроки?")
        self.assertIn("PR003", [row["id"] for row in results])
        self.assertEqual(find_reference_notes("Привет!"), [])

    def test_attachment_keeps_the_caption(self):
        photo = SimpleNamespace(raw_text="Вопрос об уроке", media=True, photo=True)
        self.assertEqual(_message_text(photo), "[Клиент отправил: фото]\nВопрос об уроке")
        link = SimpleNamespace(raw_text="Ссылка", media=True, web_preview=True)
        self.assertEqual(_message_text(link), "Ссылка")


class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.chat_file = self.root / f"chat_{CUSTOMER_ID}.sqlite3"
        self.config = replace(
            Settings.from_env(telegram_required=False),
            target_usernames=(), target_user_ids=(CUSTOMER_ID,),
            allow_all_private_chats=False, admin_chat_id=MANAGER_ID, debounce_seconds=0.01,
            typing_min_seconds=0, typing_max_seconds=0,
        )

    async def run_bot(self, telegram, generate):
        with (
            patch("telethon.TelegramClient", return_value=telegram),
            patch("evrika.telegram_app.Bedrock"),
            patch("evrika.telegram_app.DATA", self.root),
            patch("evrika.telegram_app.BITRIX_OUTBOX", self.root / "leads.jsonl"),
            patch("evrika.telegram_app.Engine.make_reply", new=generate),
            patch("evrika.telegram_app.typing_seconds", return_value=0),
            patch("evrika.telegram_app.pre_message_pause", return_value=0),
        ):
            await serve(self.config)

    async def test_stale_generation_cannot_send_a_handoff(self):
        first_started = asyncio.Event()
        second_received = asyncio.Event()

        async def generate(engine):
            messages = [row[2] for row in engine.store.recent_messages(10)]
            if len(messages) == 1:
                first_started.set()
                await second_received.wait()
                return reply("Передала ваш вопрос менеджеру.", handoff=True)
            self.assertEqual(messages, ["Первый вопрос", "Уточнение"])
            return reply("Ответ на оба сообщения")

        async def scenario(telegram):
            await telegram.incoming(Event(1, "Первый вопрос"))
            await first_started.wait()
            await telegram.incoming(Event(2, "Уточнение"))
            second_received.set()
            await telegram.customer_replied.wait()

        telegram = Telegram(scenario)
        await self.run_bot(telegram, generate)
        self.assertEqual(telegram.sent, [(CUSTOMER_ID, "Ответ на оба сообщения")])

    async def test_restart_recovers_pending_input_and_ignores_duplicates(self):
        store = Store(self.chat_file)
        store.add_user(1, "Сохранённый вопрос", pending=True)
        store.close()

        async def generate(engine):
            self.assertEqual(engine.store.recent_messages(10)[0][2], "Сохранённый вопрос")
            return reply("Ответ после перезапуска")

        async def scenario(telegram):
            await telegram.incoming(Event(1, "Сохранённый вопрос"))
            await telegram.customer_replied.wait()

        telegram = Telegram(scenario)
        await self.run_bot(telegram, generate)
        self.assertEqual(telegram.sent, [(CUSTOMER_ID, "Ответ после перезапуска")])
        store = Store(self.chat_file)
        self.addCleanup(store.close)
        self.assertIsNone(store.latest_pending())

    async def test_transient_bedrock_error_gets_one_retry_for_the_same_input(self):
        requests = []

        async def generate(engine):
            requests.append(engine.store.recent_messages(10))
            if len(requests) == 1:
                raise ClientError({"ResponseMetadata": {"HTTPStatusCode": 503}}, "Converse")
            return reply("Ответ после повторной попытки")

        async def scenario(telegram):
            await telegram.incoming(Event(1, "Вопрос"))
            await telegram.customer_replied.wait()

        telegram = Telegram(scenario)
        await self.run_bot(telegram, generate)
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0], requests[1])
        self.assertEqual(telegram.sent, [(CUSTOMER_ID, "Ответ после повторной попытки")])

    async def test_handoff_confirmation_and_pause_require_delivery(self):
        async def generate(_engine):
            return reply("Передала ваш вопрос менеджеру.", handoff=True)

        async def scenario(telegram):
            await telegram.incoming(Event(1, "Да, передайте мой вопрос менеджеру"))
            await telegram.customer_replied.wait()

        telegram = Telegram(scenario)
        await self.run_bot(telegram, generate)
        self.assertEqual([chat_id for chat_id, _ in telegram.sent], [MANAGER_ID, CUSTOMER_ID])
        self.assertIn("&lt;Test&gt;", telegram.sent[0][1])
        self.assertEqual(telegram.sent[1][1], "Я передала ваш вопрос менеджеру EdPalm.")
        store = Store(self.chat_file)
        self.addCleanup(store.close)
        self.assertTrue(store.was_handoff_sent(CUSTOMER_ID))
        self.assertEqual(store.get_flag("paused"), "1")

    async def test_uncertain_handoff_does_not_confirm_or_repeat(self):
        async def generate(_engine):
            return reply("Передала ваш вопрос менеджеру.", handoff=True)

        async def scenario(telegram):
            await telegram.incoming(Event(1, "Подключите менеджера"))
            await telegram.customer_replied.wait()
            telegram.customer_replied.clear()
            await telegram.incoming(Event(2, "Да, согласен"))
            await telegram.customer_replied.wait()

        telegram = Telegram(scenario, fail_manager=True)
        await self.run_bot(telegram, generate)
        self.assertEqual(telegram.manager_attempts, 1)
        self.assertEqual(len(telegram.sent), 2)
        self.assertTrue(all("Передала" not in text for _, text in telegram.sent))
        self.assertEqual(len((self.root / "leads.jsonl").read_text().splitlines()), 1)
        store = Store(self.chat_file)
        self.addCleanup(store.close)
        self.assertFalse(store.was_handoff_sent(CUSTOMER_ID))
        self.assertNotEqual(store.get_flag("paused"), "1")
        self.assertEqual(store.get_flag("manager_delivery_pending"), "1")
