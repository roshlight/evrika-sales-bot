"""Private application lookup through the official Telegram Bot API."""
from __future__ import annotations

import json
import logging
import os
import re
import time
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv

from applications.store import ApplicationStore
from evrika.settings import parse_status_bot_username

ROOT = Path(__file__).resolve().parents[1]
LOG = logging.getLogger("evrika.status_bot")
STATUS_LABELS = {
    "new": "Получена",
    "in_progress": "В работе",
    "waiting_customer": "Ждём вашего ответа",
    "resolved": "Решена",
    "closed": "Закрыта",
}
_COMMAND = re.compile(r"/(?:start|status)(?:@([A-Za-z0-9_]+))?", re.IGNORECASE | re.ASCII)


class TelegramError(Exception):
    """Sanitized Bot API error without credentials or Telegram payloads."""

    def __init__(self, method: str, code: int | None = None, retry_after: int = 0):
        super().__init__(f"{method} failed" + (f" ({code})" if code else ""))
        self.retry_after = retry_after


class TelegramApi:
    def __init__(self, token: str):
        if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
            raise ValueError("Set a valid APPLICATION_STATUS_BOT_TOKEN")
        self._base = f"https://api.telegram.org/bot{token}/"

    def call(self, method: str, payload: dict | None = None):
        request = Request(
            self._base + method, method="POST",
            data=json.dumps(payload or {}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=40) as response:
                body = json.load(response)
        except HTTPError as exc:
            retry_after = 0
            with exc:
                if exc.code == 429:
                    try:
                        envelope = json.load(exc)
                        wait = envelope["parameters"]["retry_after"]
                        if type(wait) is int:
                            retry_after = max(0, wait)
                    except (KeyError, TypeError, ValueError, OSError):
                        pass
            raise TelegramError(method, exc.code, retry_after) from None
        except (HTTPException, URLError, OSError, ValueError):
            raise TelegramError(method) from None

        if not isinstance(body, dict) or body.get("ok") is not True or "result" not in body:
            raise TelegramError(method)
        return body["result"]


def verified_customer(update: dict, username: str) -> int | None:
    message = update.get("message")
    if not isinstance(message, dict):
        return None
    chat, sender = message.get("chat"), message.get("from")
    if not isinstance(chat, dict) or not isinstance(sender, dict):
        return None
    customer_id = sender.get("id")
    if chat.get("type") != "private" or sender.get("is_bot") is not False:
        return None
    if type(customer_id) is not int or customer_id <= 0 or type(chat.get("id")) is not int or chat["id"] != customer_id:
        return None
    if any(field in message for field in (
        "sender_chat", "forward_origin", "forward_from", "forward_from_chat", "forward_sender_name",
        "is_automatic_forward", "via_bot",
    )):
        return None
    text = message.get("text")
    match = _COMMAND.fullmatch(text.strip()) if isinstance(text, str) else None
    if match is None or (match[1] and match[1].casefold() != username.casefold()):
        return None
    return customer_id


def status_text(rows: list[dict]) -> str:
    if not rows:
        return "У вас пока нет заявок Evrika. Когда появится заявка, её статус будет доступен здесь по команде /status."
    lines = ["Ваши заявки Evrika"]
    for row in rows[:5]:
        label = STATUS_LABELS.get(row["status"], "Статус уточняется")
        lines.append(f'{row["number"]} · {label}')
        if note := row.get("customer_message"):
            encoded = note.encode("utf-16-le")
            lines.append(note if len(encoded) <= 1300 else encoded[:1300].decode("utf-16-le", errors="ignore") + "…")
    lines.append("Для обновления отправьте /status.")
    return "\n\n".join(lines)


def handle_update(api: TelegramApi, store: ApplicationStore, update: dict, username: str) -> bool:
    customer_id = verified_customer(update, username)
    if customer_id is None:
        return True
    try:
        text = status_text(store.for_customer(customer_id))
    except Exception as exc:
        LOG.warning("Application lookup failed (%s)", type(exc).__name__)
        text = "Сейчас статусы заявок недоступны. Попробуйте отправить /status позже."
        loaded = False
    else:
        loaded = True
    api.call("sendMessage", {
        "chat_id": customer_id, "text": text,
        "link_preview_options": {"is_disabled": True},
    })
    return loaded


def heartbeat(store: ApplicationStore, state: str) -> None:
    try:
        store.set_telegram_health(state)
    except Exception as exc:
        LOG.warning("Status bot heartbeat failed (%s)", type(exc).__name__)


def poll(api: TelegramApi, store: ApplicationStore, *, expected_username: str = "") -> None:
    username = None
    offset = 0
    backoff = 2
    while True:
        try:
            if username is None:
                bot = api.call("getMe")
                if (
                    not isinstance(bot, dict) or bot.get("is_bot") is not True
                    or not isinstance(bot.get("username"), str) or not bot["username"]
                ):
                    raise TelegramError("getMe")
                username = bot["username"]
                if expected_username and username.casefold() != expected_username.casefold():
                    heartbeat(store, "error")
                    raise ValueError("APPLICATION_STATUS_BOT_USERNAME does not match the Telegram token")
            updates = api.call("getUpdates", {"offset": offset, "timeout": 25, "allowed_updates": ["message"]})
            if not isinstance(updates, list):
                raise TelegramError("getUpdates")
        except TelegramError as exc:
            heartbeat(store, "error")
            LOG.warning("Telegram status channel unavailable: %s", exc)
            time.sleep(max(backoff, exc.retry_after))
            backoff = min(backoff * 2, 30)
            continue

        backoff = 2
        healthy = True
        for update in updates:
            if not isinstance(update, dict) or type(update.get("update_id")) is not int:
                continue
            if update["update_id"] < offset:
                continue
            offset = update["update_id"] + 1
            try:
                if not handle_update(api, store, update, username):
                    healthy = False
            except TelegramError as exc:
                healthy = False
                LOG.warning("Telegram status reply failed: %s", exc)
                if exc.retry_after:
                    time.sleep(exc.retry_after)
        heartbeat(store, "online" if healthy else "error")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    load_dotenv(ROOT / ".env")
    token = os.getenv("APPLICATION_STATUS_BOT_TOKEN", "").strip()
    path = ROOT / (os.getenv("EXPERIMENTS_DB_PATH", "").strip() or "data/experiments.sqlite3")
    try:
        username = parse_status_bot_username(os.getenv("APPLICATION_STATUS_BOT_USERNAME", ""))
        api = TelegramApi(token)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    try:
        store = ApplicationStore(path)
    except Exception:
        raise SystemExit("Unable to open the application database") from None
    try:
        poll(api, store, expected_username=username)
    except KeyboardInterrupt:
        return
    except ValueError as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
