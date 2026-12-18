"""Multi-recipient Telegram user-account client with per-chat memory, CRM leads and follow-up."""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import deque
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from html import escape
from pathlib import Path

from applications.store import ApplicationStore
from evrika.bedrock import Bedrock, is_transient_error
from evrika.experiment_routing import ExperimentTurn, resolve_turn
from evrika.humanizer import (
    parse_response, pre_message_pause, sanitize_unconfirmed_handoff_reply, typing_seconds,
)
from evrika.memory import MEMORY_SYSTEM, build_summary_request, choose_summary_plan, parse_memory_answer
from evrika.prompts import build_prompt, load_persona, load_knowledge_base, to_bedrock_messages
from evrika.reference import find_reference_notes
from evrika.settings import Settings
from evrika.store import Store

LOG = logging.getLogger("evrika")
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

BITRIX_OUTBOX = DATA / "bitrix24_leads_outbox.jsonl"


# ── CRM helpers ───────────────────────────────────────────────

def _build_admin_card(user_id: int, crm_state: dict, username: str | None = None) -> str:
    """Format a rich text card for the admin chat (HTML)."""
    cd = {key: escape(str(value)) for key, value in crm_state["client_data"].items() if value is not None}
    sd = {key: escape(str(value)) for key, value in crm_state["sales_data"].items() if value is not None}
    lines = [
        f"🔔 <b>Новая заявка от клиента</b>",
        f"",
        f"<b>Telegram ID:</b> {user_id}",
    ]
    if username:
        lines.append(f"<b>Username:</b> @{escape(username)}")
    lines.append(f"<b>Категория лида:</b> {escape(crm_state.get('lead_category') or '—')}")
    lines.append(f"<b>Этап воронки:</b> {escape(crm_state.get('funnel_stage') or '—')}")
    lines.append(f"<b>SLA:</b> {escape(crm_state.get('sla_target') or '—')}")
    lines.append(f"<b>Причина передачи:</b> {escape(crm_state.get('handoff_trigger_reason') or '—')}")
    lines.append("")
    lines.append("📋 <b>Контакт:</b>")
    lines.append(f"  Имя: {cd.get('name') or '—'}")
    lines.append(f"  Телефон: {cd.get('phone') or '—'}")
    lines.append(f"  Email: {cd.get('email') or '—'}")
    lines.append(f"  Удобное время: {cd.get('preferred_contact_time') or '—'}")
    lines.append(f"  Существующий клиент: {cd.get('is_existing_client') or '—'}")
    lines.append("")
    lines.append("🎓 <b>Квалификация:</b>")
    lines.append(f"  Класс: {cd.get('grade') or '—'}")
    lines.append(f"  Детей: {cd.get('children_count') or '—'}")
    lines.append(f"  Локация / Москва: {cd.get('location_and_moscow_registration') or '—'}")
    lines.append(f"  Цель / боль: {cd.get('goal_and_pain') or '—'}")
    lines.append(f"  Срочность: {cd.get('urgency') or '—'}")
    lines.append("")
    lines.append("💼 <b>Продажа:</b>")
    lines.append(f"  Рекомендованный тариф: {sd.get('recommended_product_title') or '—'}")
    lines.append(f"  URL тарифа: {sd.get('recommended_product_url') or '—'}")
    lines.append(f"  Альтернатива: {sd.get('alternative_product_title') or '—'}")
    lines.append(f"  Возражения: {sd.get('objections_raised') or '—'}")
    lines.append(f"  Причина отказа: {sd.get('refusal_reason_code') or '—'}")
    lines.append(f"  CTA: {sd.get('next_step_cta') or '—'}")
    lines.append("")
    summary = sd.get('dialog_summary_for_manager') or '—'
    lines.append(f"📝 <b>Резюме диалога:</b>\n{summary}")
    return "\n".join(lines)


def _build_bitrix_payload(user_id: int, crm_state: dict, username: str | None = None,
                          extra_note: str | None = None) -> dict:
    cd = crm_state.get("client_data") or {}
    sd = crm_state.get("sales_data") or {}
    payload = {
        "source": "telegram_ai_bot",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "telegram_user_id": user_id,
        "telegram_username": username,
        "lead_category": crm_state.get("lead_category"),
        "funnel_stage": crm_state.get("funnel_stage"),
        "sla_target": crm_state.get("sla_target"),
        "handoff_trigger_reason": crm_state.get("handoff_trigger_reason"),
        "client_data": cd,
        "sales_data": sd,
    }
    if extra_note:
        payload["extra_note"] = extra_note
    return payload


def _append_bitrix_outbox(payload: dict) -> None:
    """Append a JSON-lines record for Bitrix24 crm.lead.add integration."""
    BITRIX_OUTBOX.parent.mkdir(parents=True, exist_ok=True)
    with open(BITRIX_OUTBOX, "a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")


# ── Engine ────────────────────────────────────────────────────

class Engine:
    def __init__(self, config: Settings, store: Store, model: Bedrock, budget_store: Store | None = None):
        self.config = config
        self.store = store
        self.budget_store = budget_store if budget_store is not None else store
        self.model = model
        self.persona_file = ROOT / "persona.json"
        self.kb_file = ROOT / "knowledge_base.json"

    async def ask(self, system: str, messages: list[dict], kind: str, max_tokens: int, temperature: float) -> str | None:
        req_id = self.budget_store.begin_request(kind, self.config.max_calls_hour, self.config.max_calls_total)
        if req_id is None:
            LOG.warning("LLM request budget reached (%s)", kind)
            return None
        try:
            reply, usage = await asyncio.to_thread(
                self.model.generate, system, messages, max_tokens, temperature
            )
            self.budget_store.complete_request(req_id, usage)
            return reply
        except Exception:
            self.budget_store.complete_request(req_id, status="error")
            raise

    async def make_reply(self) -> str | None:
        persona = load_persona(self.persona_file)
        knowledge_base = load_knowledge_base(self.kb_file)
        memory, _ = self.store.load_memory()
        turns = self.store.recent_messages(self.config.recent_context)
        messages = to_bedrock_messages([(role, text) for _, role, text in turns])
        if not messages:
            return None
        question = messages[-1]["content"][0]["text"] if messages[-1]["role"] == "user" else ""
        system = build_prompt(persona, knowledge_base, memory, reference_notes=find_reference_notes(question))
        return await self.ask(system, messages, "reply", self.config.max_output_tokens, 0.82)

    async def update_memory_if_needed(self, epoch: str) -> bool:
        plan = choose_summary_plan(
            self.store, self.config.recent_context, self.config.summary_trigger
        )
        if plan is None:
            return False
        prompt = build_summary_request(plan)
        answer = await self.ask(
            MEMORY_SYSTEM,
            [{"role": "user", "content": [{"text": prompt}]}],
            "summary", 650, 0.0,
        )
        if answer is None or epoch != self.store.get_flag("memory_epoch", "0"):
            return False
        compact = parse_memory_answer(answer)
        self.store.save_memory(compact, plan.next_checkpoint)
        return True


# ── Chat context ──────────────────────────────────────────────

@dataclass
class ChatContext:
    """Every peer has independent conversation, summary and opt-out state."""
    store: Store
    engine: Engine
    user_id: int
    username: str | None = None
    wake: asyncio.Event = field(default_factory=asyncio.Event)
    revision: int = 0
    worker_task: asyncio.Task | None = None
    followup_task: asyncio.Task | None = None
    sending_automatically: int = 0
    automated_message_ids: deque[int] = field(default_factory=lambda: deque(maxlen=32))


def chat_database_file(user_id: int) -> Path:
    if not isinstance(user_id, int) or user_id <= 0:
        raise ValueError('Expected positive Telegram user ID')
    return DATA / f'chat_{user_id}.sqlite3'


_MEDIA_LABELS = {
    "voice": "голосовое сообщение",
    "video_note": "видеосообщение",
    "photo": "фото",
    "sticker": "стикер",
    "gif": "GIF",
    "video": "видео",
    "document": "документ",
}


def _message_text(event) -> str:
    if getattr(event, "action", None) is not None:
        return ""
    caption = (event.raw_text or "").strip()
    if not getattr(event, "media", None) or getattr(event, "web_preview", None):
        return caption
    label = next((label for kind, label in _MEDIA_LABELS.items() if getattr(event, kind, None)),
                 "вложение")
    return f"[Клиент отправил: {label}]\n{caption}".strip()


# ── Main serve loop ───────────────────────────────────────────

async def serve(config: Settings) -> None:
    from telethon import TelegramClient, errors, events

    db_path = ROOT / config.experiments_db_path
    if config.experiments_db_path == 'data/experiments.sqlite3':
        db_path = DATA / 'experiments.sqlite3'
    experiments = None
    if config.experiments_enabled:
        from experiments.store import ExperimentStore

        experiments = ExperimentStore(db_path, config.experiments_secret)
    applications = None

    DATA.mkdir(parents=True, exist_ok=True)
    usage_store = Store(DATA / 'usage.sqlite3')
    model = Bedrock(config.aws_region, config.model_id)
    telegram = TelegramClient(str(DATA / 'roberta_user'), config.api_id, config.api_hash)
    chats: dict[int, ChatContext] = {}

    def open_application(user_id: int, source: str) -> str | None:
        nonlocal applications
        try:
            if applications is None:
                applications = ApplicationStore(db_path)
            return applications.ensure_open(user_id, source=source)["number"]
        except Exception as exc:
            LOG.error("Failed to register application: %s", type(exc).__name__)
            return None

    async def send_customer(chat: ChatContext, text: str, **kwargs) -> None:
        chat.sending_automatically += 1
        try:
            written = await telegram.send_message(chat.user_id, text, **kwargs)
            message_id = getattr(written, "id", None)
            if isinstance(message_id, int):
                chat.automated_message_ids.append(message_id)
        finally:
            chat.sending_automatically -= 1

    # ── Handoff / CRM notification ────────────────────────────

    async def process_crm_state(crm_state: dict | None, chat: ChatContext) -> tuple[bool, str | None]:
        if crm_state is None:
            return False, None
        store, user_id = chat.store, chat.user_id
        for key in ("lead_category", "funnel_stage", "sla_target", "handoff_trigger_reason"):
            if not isinstance(crm_state.get(key), str):
                crm_state[key] = None
        for key in ("client_data", "sales_data"):
            if not isinstance(crm_state.get(key), dict):
                crm_state[key] = {}
        # Read the previous state before overwriting it, to detect new contacts.
        lead_row = store.get_lead(user_id)
        store.upsert_lead(user_id, crm_state)

        if crm_state.get("handoff_to_manager") is not True:
            return False, None

        already_sent = store.was_handoff_sent(user_id)
        # Re-send if new phone/email appeared
        old_crm = json.loads(lead_row["crm_json"]) if lead_row else {}
        old_cd = old_crm.get("client_data") or {}
        new_cd = crm_state.get("client_data") or {}
        contact_updated = (
            (new_cd.get("phone") and new_cd.get("phone") != old_cd.get("phone")) or
            (new_cd.get("email") and new_cd.get("email") != old_cd.get("email"))
        )

        if already_sent and not contact_updated:
            return False, None

        application_number = open_application(user_id, "consultation")
        if contact_updated or store.get_flag("handoff_outbox_saved") != "1":
            payload = _build_bitrix_payload(user_id, crm_state, username=chat.username)
            try:
                _append_bitrix_outbox(payload)
                store.set_flag("handoff_outbox_saved", "1")
            except OSError as exc:
                LOG.error("Failed to write Bitrix outbox: %s", type(exc).__name__)

        if not config.admin_chat_id or store.get_flag("manager_delivery_pending") == "1":
            return False, application_number

        card = _build_admin_card(user_id, crm_state, username=chat.username)
        if application_number:
            card = f"<b>Заявка {escape(application_number)}</b>\n\n{card}"
        store.set_flag("manager_delivery_pending", "1")
        try:
            await telegram.send_message(config.admin_chat_id, card, parse_mode='html')
        except errors.RPCError as exc:
            if exc.code in {400, 403, 420}:
                store.set_flag("manager_delivery_pending", "0")
            LOG.error("Failed to send handoff card to admin: %s", type(exc).__name__)
            return False, application_number
        except Exception as exc:
            LOG.error("Unconfirmed delivery of handoff card: %s", type(exc).__name__)
            return False, application_number

        store.mark_handoff_sent(user_id)
        store.set_flag("manager_delivery_pending", "0")
        return True, application_number

    # ── Follow-up for silent clients ──────────────────────────

    async def followup_watcher(user_id: int, chat: ChatContext) -> None:
        """If client is in a commercial stage, not handed off, and silent for N seconds,
        send one gentle follow-up and push to Bitrix outbox."""
        store = chat.store
        timeout = config.followup_timeout_seconds
        while True:
            await asyncio.sleep(30)  # check every 30 seconds
            try:
                if store.get_flag('paused', '0') == '1':
                    continue
                if experiments is not None and store.get_flag("experiment_last_mode") == "human":
                    continue
                if store.was_followup_sent(user_id) or store.latest_pending() is not None:
                    continue
                if store.was_handoff_sent(user_id):
                    continue
                lead = store.get_lead(user_id)
                if lead is None:
                    continue
                stage = lead.get("funnel_stage") or ""
                commercial_stages = {"qualification", "need_identification", "recommendation",
                                     "presentation", "objection_handling", "closing"}
                if stage not in commercial_stages:
                    continue
                last_user_ts = store.last_user_message_time()
                last_asst_ts = store.last_assistant_message_time()
                if not last_user_ts or not last_asst_ts:
                    continue
                # Bot must have replied after the user (waiting for user response)
                if last_asst_ts <= last_user_ts:
                    continue
                # Parse timestamps (SQLite CURRENT_TIMESTAMP = UTC)
                try:
                    last_user_dt = datetime.fromisoformat(last_user_ts.replace(' ', 'T')).replace(tzinfo=timezone.utc)
                except Exception:
                    continue
                now_utc = datetime.now(timezone.utc)
                elapsed = (now_utc - last_user_dt).total_seconds()
                if elapsed < timeout:
                    continue

                # Send follow-up
                followup_text = (
                    "Я на связи 😊 Если остались вопросы об обучении или гостевом доступе, "
                    "напишите, и я помогу разобраться."
                )
                try:
                    await send_customer(chat, followup_text, parse_mode='html')
                    store.add_assistant(followup_text)
                    store.mark_followup_sent(user_id)
                    LOG.info("Follow-up sent to silent user %s after %.0f sec", user_id, elapsed)
                except Exception as exc:
                    LOG.warning("Failed to send follow-up to %s: %s", user_id, exc)
                    continue

                # Push to Bitrix outbox
                crm_json_str = lead.get("crm_json") or "{}"
                crm_state = json.loads(crm_json_str)
                payload = _build_bitrix_payload(
                    user_id, crm_state, username=chat.username,
                    extra_note=f"Follow-up / Не отвечает {int(elapsed // 60)} мин"
                )
                try:
                    _append_bitrix_outbox(payload)
                except Exception:
                    pass

                # Also notify admin
                if config.admin_chat_id:
                    try:
                        note = (
                            f"⏰ <b>Follow-up:</b> клиент {user_id}"
                            + (f" (@{chat.username})" if chat.username else "")
                            + f" не отвечает {int(elapsed // 60)} мин на этапе «{stage}».\n"
                            f"Бот отправил напоминание. Рекомендуется связаться."
                        )
                        await telegram.send_message(config.admin_chat_id, note, parse_mode='html')
                    except Exception:
                        pass

            except asyncio.CancelledError:
                return
            except Exception as exc:
                LOG.warning("Follow-up watcher error for %s: %s", user_id, type(exc).__name__)

    # ── Per-chat worker ───────────────────────────────────────

    async def notify_seller(chat: ChatContext, turn: ExperimentTurn) -> None:
        if turn.notification_attempted:
            return
        application_number = open_application(chat.user_id, "sales_experiment")
        if not config.admin_chat_id:
            LOG.error("Human experiment arm requires ADMIN_CHAT_ID; request remains pending")
            return
        customer = f"@{escape(chat.username)}" if chat.username else f"Telegram ID {chat.user_id}"
        note = (
            f'Новый запрос для продавца. <a href="tg://user?id={chat.user_id}">{customer}</a>.\n'
            "Откройте диалог клиента и ответьте с Telegram-аккаунта, на котором работает Эврика."
        )
        if application_number:
            note = f"<b>Заявка {escape(application_number)}</b>\n\n{note}"
        # A lost Telegram acknowledgement does not justify a duplicate alert.
        replace(turn, notification_attempted=True).save(chat.store)
        try:
            await telegram.send_message(config.admin_chat_id, note, parse_mode='html')
        except errors.RPCError as exc:
            current = ExperimentTurn.load(chat.store)
            if exc.code in {400, 403, 420} and current and current.first_message_id == turn.first_message_id:
                turn.save(chat.store)
            LOG.error("Failed to notify experiment seller: %s", type(exc).__name__)
            return
        except Exception as exc:
            LOG.error("Unconfirmed delivery to experiment seller: %s", type(exc).__name__)
            return
        turn.record(experiments, "handoff")

    async def chat_worker(chat: ChatContext) -> None:
        store, engine, user_id = chat.store, chat.engine, chat.user_id
        loop = asyncio.get_running_loop()
        while True:
            await chat.wake.wait()
            deadline = loop.time() + max(10.0, config.debounce_seconds)
            while True:
                chat.wake.clear()
                remaining = min(config.debounce_seconds, deadline - loop.time())
                if remaining <= 0:
                    break
                try:
                    await asyncio.wait_for(chat.wake.wait(), timeout=remaining)
                except asyncio.TimeoutError:
                    break

            pending = store.latest_pending()
            if pending is None or store.get_flag('paused', '0') == '1':
                continue
            epoch = store.get_flag('memory_epoch', '0')
            revision = chat.revision

            def is_current() -> bool:
                return (
                    chat.revision == revision
                    and store.get_flag('memory_epoch', '0') == epoch
                    and store.get_flag('paused', '0') != '1'
                )

            try:
                turn = resolve_turn(experiments, store, user_id) if experiments is not None else None
                if turn and (not await turn.hold(chat.wake) or not is_current()):
                    continue
                if turn and turn.mode == "human":
                    await notify_seller(chat, turn)
                    continue

                started = loop.time()
                try:
                    response = await engine.make_reply()
                except Exception as exc:
                    if not is_transient_error(exc):
                        raise
                    if not is_current():
                        continue
                    try:
                        await asyncio.wait_for(chat.wake.wait(), timeout=2.0)
                    except asyncio.TimeoutError:
                        if not is_current():
                            continue
                        response = await engine.make_reply()
                    else:
                        continue
                elapsed = loop.time() - started
                if not is_current():
                    continue
                if response is None:
                    LOG.warning('Reply deferred for chat %s', user_id)
                    continue

                bubbles, crm_state = parse_response(response, config.max_reply_bubbles)
                if turn and crm_state and crm_state.get("lead_category") in ("HOT", "WARM"):
                    turn.record(experiments, "lead")
                handed_off, application_number = await process_crm_state(crm_state, chat)
                if handed_off:
                    if turn:
                        turn.record(experiments, "handoff")
                    if store.get_flag('memory_epoch', '0') == epoch:
                        store.consume_pending(pending)
                        store.set_flag('paused', '1')
                        confirmation = 'Я передала ваш вопрос менеджеру EdPalm.'
                        if application_number and config.application_status_bot_username:
                            confirmation += (
                                f"\nЗаявка {application_number}. Проверить статус можно в боте командой /status.\n"
                                f"https://t.me/{config.application_status_bot_username}"
                            )
                        await send_customer(chat, confirmation, parse_mode=None, link_preview=False)
                        if turn:
                            turn.record(experiments, "response")
                        store.add_assistant(confirmation)
                    continue
                if not is_current():
                    continue

                sent = 0
                for index, bubble in enumerate(bubbles):
                    bubble = sanitize_unconfirmed_handoff_reply(bubble)
                    if elapsed < 5:
                        await asyncio.sleep(pre_message_pause(index))
                        if not is_current():
                            break
                        async with telegram.action(user_id, 'typing'):
                            await asyncio.sleep(typing_seconds(
                                bubble,
                                chars_per_second=config.typing_chars_per_second,
                                min_seconds=config.typing_min_seconds,
                                max_seconds=config.typing_max_seconds,
                            ))
                    if not is_current():
                        break
                    if not sent:
                        # Keep pending work through generation. Once delivery is attempted,
                        # a lost Telegram acknowledgement must not cause a duplicate.
                        store.consume_pending(pending)
                    await send_customer(chat, bubble, parse_mode='html')
                    if not sent and turn:
                        turn.record(experiments, "response")
                    store.add_assistant(bubble)
                    sent += 1
                if sent and is_current():
                    try:
                        await engine.update_memory_if_needed(epoch)
                    except Exception as exc:
                        LOG.warning('Memory compaction skipped for %s: %s', user_id, type(exc).__name__)
            except Exception as exc:
                LOG.error('Processing error in chat %s: %s', user_id, type(exc).__name__)

    # ── Telegram event loop ───────────────────────────────────

    def open_chat(user_id: int, store: Store, username: str | None = None) -> ChatContext:
        chat = ChatContext(store, Engine(config, store, model, budget_store=usage_store), user_id, username)
        chats[user_id] = chat
        chat.worker_task = asyncio.create_task(chat_worker(chat))
        chat.followup_task = asyncio.create_task(followup_watcher(user_id, chat))
        return chat

    try:
        await telegram.start()
        me = await telegram.get_me()
        my_id = int(me.id) if me is not None else 0
        allowed_ids = set(config.target_user_ids)
        for username in config.target_usernames:
            entity = await telegram.get_entity('@' + username)
            if not hasattr(entity, 'id'):
                raise ValueError(f'Username @{username} did not resolve to a Telegram user')
            allowed_ids.add(int(entity.id))
        if my_id in allowed_ids:
            raise ValueError('Target list must not include the bot account itself')
        if config.allow_all_private_chats:
            LOG.warning('ALLOW_ALL_PRIVATE_CHATS=true: anyone DMing this account gets an AI response')
        else:
            LOG.info('Private-chat allowlist: %s', ', '.join(map(str, sorted(allowed_ids))))
        LOG.info('EdPalm AI consultant Эврика is online. Waiting for incoming messages.')

        def chat_is_allowed(user_id: int) -> bool:
            return (
                user_id not in {my_id, config.admin_chat_id}
                and (config.allow_all_private_chats or user_id in allowed_ids)
            )

        for path in DATA.glob('chat_*.sqlite3'):
            raw_id = path.stem.removeprefix('chat_')
            if not raw_id.isdecimal() or not chat_is_allowed(int(raw_id)):
                continue
            store = Store(path)
            if store.latest_pending() is None:
                store.close()
                continue
            chat = open_chat(int(raw_id), store)
            chat.wake.set()

        @telegram.on(events.NewMessage(incoming=True))
        async def on_incoming(event) -> None:
            if not event.is_private or event.sender_id is None:
                return
            user_id = int(event.sender_id)
            if not chat_is_allowed(user_id):
                return
            sender = await event.get_sender()
            if sender is not None and getattr(sender, 'bot', False):
                return
            txt = _message_text(event)
            if not txt:
                return

            chat = chats.get(user_id)
            if chat is None:
                uname = getattr(sender, 'username', None) if sender else None
                chat = open_chat(user_id, Store(chat_database_file(user_id)), uname)
            else:
                # Update username if it changed
                uname = getattr(sender, 'username', None) if sender else None
                if uname:
                    chat.username = uname

            store = chat.store
            cmd = txt.lower().split(maxsplit=1)[0]
            if cmd in ('/stop', '/pause'):
                chat.revision += 1
                store.set_flag('paused', '1')
                turn = ExperimentTurn.load(store) if experiments is not None else None
                if turn and turn.mode == "human" and (pending := store.latest_pending()) is not None:
                    store.consume_pending(pending)
                    ExperimentTurn.clear(store)
                chat.wake.set()
                await send_customer(
                    chat, 'Хорошо, я на паузе. Напишите /start, когда будете готовы продолжить 🙂',
                    parse_mode='html',
                )
                return
            if cmd in ('/forget', '/reset'):
                chat.revision += 1
                store.clear_chat()
                ExperimentTurn.clear(store)
                chat.wake.set()
                await send_customer(chat, 'Память нашего диалога очищена. Начнём сначала!', parse_mode='html')
                return
            if cmd == '/start':
                store.set_flag('paused', '0')
                if experiments is None:
                    await send_customer(
                        chat, 'Здравствуйте! Я <b>Эврика</b> — консультант онлайн-школы EdPalm. '
                        'Помогу подобрать программу обучения для вашего ребёнка с 1 по 11 класс. '
                        'Расскажите, что вас интересует?', parse_mode='html',
                    )
                elif not (turn := ExperimentTurn.load(store)) or turn.mode != "human":
                    await send_customer(chat, 'Здравствуйте! Напишите ваш вопрос об обучении в EdPalm.')
                if store.latest_pending() is not None:
                    chat.wake.set()
                return
            if store.get_flag('paused', '0') == '1':
                return

            observed = time.time()
            if not store.add_user(event.id, txt, pending=True):
                return
            if experiments is not None:
                try:
                    resolve_turn(experiments, store, user_id, (event.id, observed))
                except Exception as exc:
                    LOG.error("Experiment assignment deferred: %s", type(exc).__name__)
            store.set_flag(f"followup_sent_{user_id}", "0")
            chat.revision += 1
            chat.wake.set()

        if experiments is not None:
            @telegram.on(events.NewMessage(outgoing=True))
            async def on_seller_reply(event) -> None:
                if not event.is_private or not (chat := chats.get(event.chat_id)):
                    return
                if chat.sending_automatically or event.id in chat.automated_message_ids:
                    return
                store = chat.store
                if store.get_flag('paused', '0') == '1':
                    return
                turn = ExperimentTurn.load(store)
                if not turn or turn.mode != "human" or event.id <= turn.first_message_id:
                    return
                if not (body := _message_text(event)) or (pending := store.latest_pending()) is None:
                    return
                store.add_assistant(body)
                store.consume_pending(pending)
                chat.revision += 1
                chat.wake.set()
                turn.record(experiments, "response")

        await telegram.run_until_disconnected()
    finally:
        for chat in chats.values():
            if chat.worker_task is not None:
                chat.worker_task.cancel()
            if chat.followup_task is not None:
                chat.followup_task.cancel()
        for chat in chats.values():
            for task in (chat.worker_task, chat.followup_task):
                if task is not None:
                    try:
                        await task
                    except asyncio.CancelledError:
                        pass
            chat.store.close()
        usage_store.close()
        await telegram.disconnect()
