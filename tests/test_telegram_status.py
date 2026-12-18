"""Verify private Telegram lookup and link application records to consultations."""
from __future__ import annotations

import io
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import Mock, patch

import test_bot_delivery as fixtures
from applications.store import ApplicationStore
from evrika.settings import Settings, parse_status_bot_username
from evrika.telegram_app import serve
from evrika.telegram_status_bot import TelegramApi, TelegramError, handle_update, poll, status_text


def update(text: str, *, user: int = 101, chat: int = 101, kind: str = "private", **extras) -> dict:
    return {
        "update_id": 1,
        "message": {
            "chat": {"id": chat, "type": kind},
            "from": {"id": user, "is_bot": False},
            "text": text,
            **extras,
        },
    }


class StatusLookupTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.store = ApplicationStore(Path(scratch.name) / "applications.sqlite3")
        self.api = Mock()

    def test_confirmed_telegram_identity_sees_own_public_fields_only(self):
        own = self.store.ensure_open(101, source="consultation")
        other = self.store.ensure_open(202, source="consultation")
        self.store.update(
            own["number"], status="in_progress", version=own["version"], actor="Operator", actor_id="operator-1",
            customer_message="Уточняем условия обучения", internal_note="Только для команды",
        )
        self.assertTrue(handle_update(self.api, self.store, update("/status@EvrikaStatusBot"), "evrikastatusbot"))
        method, payload = self.api.call.call_args.args
        self.assertEqual(method, "sendMessage")
        self.assertEqual(payload["chat_id"], 101)
        self.assertNotIn("parse_mode", payload)
        self.assertTrue(payload["link_preview_options"]["is_disabled"])
        self.assertIn(own["number"], payload["text"])
        self.assertIn("В работе", payload["text"])
        self.assertIn("Уточняем условия обучения", payload["text"])
        for private in (other["number"], "Только для команды", "Operator", "operator-1"):
            self.assertNotIn(private, payload["text"])

    def test_other_identity_group_forwarded_command_and_reference_are_ignored(self):
        for invalid in (
            update("/status 202"),
            update("/status EV-00002"),
            update("/status@WrongBot"),
            update("/status", user=202),
            update("/status", kind="group"),
            update("/status", forward_origin={"type": "user"}),
            update("/status", sender_chat={"id": 101}),
            update("/status", **{"from": {"id": 101, "is_bot": True}}),
            {"edited_message": update("/status")["message"]},
        ):
            self.assertTrue(handle_update(self.api, self.store, invalid, "EvrikaStatusBot"))
        self.api.call.assert_not_called()

    def test_bot_uses_offset_and_records_poll_health(self):
        self.api.call.side_effect = [
            {"is_bot": True, "username": "EvrikaStatusBot"},
            [update("/start"), update("/start")],
            {"message_id": 10},
            KeyboardInterrupt(),
        ]
        with self.assertRaises(KeyboardInterrupt):
            poll(self.api, self.store, expected_username="evrikastatusbot")
        self.assertEqual(self.api.call.call_args.args[1]["offset"], 2)
        self.assertEqual([call.args[0] for call in self.api.call.call_args_list].count("sendMessage"), 1)
        self.assertEqual(self.store.telegram_health()["state"], "online")

    def test_configured_username_must_match_token(self):
        self.api.call.return_value = {"is_bot": True, "username": "AnotherStatusBot"}
        with self.assertRaises(ValueError):
            poll(self.api, self.store, expected_username="EvrikaStatusBot")
        self.assertEqual(self.store.telegram_health()["state"], "error")
        self.api.call.assert_called_once_with("getMe")

    def test_api_errors_do_not_leak_token_or_response_payload(self):
        secret = "1234:TEST_SECRET"
        api = TelegramApi(secret)
        body = io.BytesIO(b'{"description":"Sensitive response","parameters":{"retry_after":8}}')
        error = HTTPError(f"https://api.telegram.org/bot{secret}/getUpdates", 429, "Sensitive error", {}, body)
        with patch("evrika.telegram_status_bot.urlopen", side_effect=error):
            with self.assertRaises(TelegramError) as found:
                api.call("getUpdates")
        self.assertEqual(found.exception.retry_after, 8)
        self.assertEqual(str(found.exception), "getUpdates failed (429)")

    def test_long_multilingual_comments_fit_telegram_limit(self):
        rows = [
            {"number": f"EV-{index:05}", "status": "new", "customer_message": "🧪" * 1000}
            for index in range(5)
        ]
        self.assertLessEqual(len(status_text(rows).encode("utf-16-le")) // 2, 4096)
        self.assertEqual(parse_status_bot_username(" @EvrikaStatusBot "), "EvrikaStatusBot")
        for invalid in ("https://t.me/OtherBot", "name with spaces", "@"):
            with self.assertRaises(ValueError):
                parse_status_bot_username(invalid)


class ConsultationApplicationTests(unittest.IsolatedAsyncioTestCase):
    async def consult(self, *, manager_id: int = fixtures.MANAGER_ID, queue_failure: bool = False):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name)
        path = root / "applications.sqlite3"
        config = replace(
            Settings.from_env(telegram_required=False),
            target_usernames=(), target_user_ids=(fixtures.CUSTOMER_ID,),
            allow_all_private_chats=False, admin_chat_id=manager_id, debounce_seconds=0.01,
            experiments_enabled=False, experiments_db_path=str(path), application_status_bot_username="EvrikaStatusBot",
        )

        async def generate(_engine):
            return fixtures.reply("Передала ваш вопрос менеджеру.", handoff=True)

        async def scenario(telegram):
            await telegram.incoming(fixtures.Event(11, "Подключите менеджера"))
            await telegram.customer_replied.wait()

        telegram = fixtures.Telegram(scenario)
        with (
            patch("telethon.TelegramClient", return_value=telegram),
            patch("evrika.telegram_app.Bedrock"),
            patch("evrika.telegram_app.DATA", root),
            patch("evrika.telegram_app.BITRIX_OUTBOX", root / "leads.jsonl"),
            patch("evrika.telegram_app.Engine.make_reply", new=generate),
            patch("evrika.telegram_app.typing_seconds", return_value=0),
            patch("evrika.telegram_app.pre_message_pause", return_value=0),
            patch(
                "evrika.telegram_app.ApplicationStore", wraps=ApplicationStore,
                side_effect=OSError("test database unavailable") if queue_failure else None,
            ),
        ):
            await serve(config)
        return telegram.sent, ApplicationStore(path).for_customer(fixtures.CUSTOMER_ID)

    async def test_delivered_handoff_references_application_for_manager_and_customer(self):
        sent, rows = await self.consult()
        self.assertEqual(len(rows), 1)
        number = rows[0]["number"]
        self.assertEqual([chat_id for chat_id, _ in sent], [fixtures.MANAGER_ID, fixtures.CUSTOMER_ID])
        self.assertIn(number, sent[0][1])
        self.assertIn(number, sent[1][1])
        self.assertIn("https://t.me/EvrikaStatusBot", sent[1][1])

    async def test_missing_manager_still_creates_application_without_claiming_delivery(self):
        sent, rows = await self.consult(manager_id=0)
        self.assertEqual(len(rows), 1)
        self.assertEqual(sent[0][0], fixtures.CUSTOMER_ID)
        self.assertNotIn("Передала", sent[0][1])

    async def test_queue_failure_does_not_break_consultation(self):
        sent, rows = await self.consult(queue_failure=True)
        self.assertEqual(rows, [])
        self.assertEqual([chat_id for chat_id, _ in sent], [fixtures.MANAGER_ID, fixtures.CUSTOMER_ID])
        self.assertEqual(sent[-1][1], "Я передала ваш вопрос менеджеру EdPalm.")
