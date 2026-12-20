# -*- coding: utf-8 -*-
r"""Local export of a specific customer's conversation history and state (TZ §10).

For authorized operator use only. Exports a single chat's history, active
children/needs, recommendations, objections, and handoff records into a local
UTF-8 Markdown file under data/exports/ (ignored by Git).

Usage:
  .\.venv\Scripts\python.exe -X utf8 scripts/export_chat_history.py --chat-id 123456789
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.storage.sqlite_store import SQLiteStore  # noqa: E402
from app.agent.handoff_privacy import redact_sensitive_text  # noqa: E402


def redact_sensitive(text: str) -> str:
    return redact_sensitive_text(text)


def export_chat_markdown(store: SQLiteStore, chat_id: int) -> str:
    ctx = store.context(chat_id)
    turns = store.full_history(chat_id)
    buffered = store.buffered(chat_id)
    handoffs = store.rows("SELECT * FROM handoffs WHERE chat_id=? ORDER BY id", (chat_id,))
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    lines = [
        f"# Экспорт обращения EdPalm — чат {chat_id}",
        "",
        f"- **Дата формирования:** {stamp}",
        f"- **Контакт:** `tg://user?id={chat_id}` (`https://t.me/user?id={chat_id}`)",
        f"- **Стадия:** `{ctx.get('stage') or 'не указана'}` · **Тип обращения:** `{ctx.get('request_kind') or 'не указан'}`",
        f"- **Готовность к покупке:** `{ctx.get('readiness') or 'не указана'}` · **Температура:** `{ctx.get('lead_temperature') or 'не указана'}` · **Срочность:** `{ctx.get('lead_urgency') or 'не указана'}`",
        f"- **Страна/рынок:** `{ctx.get('country') or 'не указана'}` · **Учебный год:** `{ctx.get('academic_year') or 'не указан'}` · **Срок начала:** `{ctx.get('decision_deadline_raw') or 'не указан'}`",
        "",
        "## Дети и персональные рекомендации",
        "",
    ]
    children = ctx.get("children") or []
    if children:
        for c in children:
            lines.append(
                f"- **{c.get('label')}** (ID `{c.get('id')}`): текущий класс `{c.get('current_grade')}`, целевой класс `{c.get('target_grade')}`, "
                f"потребность: {c.get('need') or 'не указана'}, тариф: **{c.get('primary_tariff') or 'не выбран'}**"
                + (f" (альтернатива: {c.get('alternative_tariff')})" if c.get("alternative_tariff") else "")
                + (f" — {c.get('recommendation_reason')}" if c.get("recommendation_reason") else "")
            )
    else:
        lines.append("- Сведения о детях пока не зафиксированы.")

    lines.extend(["", "## Открытые возражения и нерешённые вопросы", ""])
    for obj in ctx.get("objections") or []:
        child_prefix = f"[{obj.get('child_label')}] " if obj.get("child_label") else ""
        lines.append(f"- Возражение `{obj.get('id', '—')}` ({obj.get('status')}): {child_prefix}{redact_sensitive(obj.get('text', ''))}")
    for q in ctx.get("open_questions") or []:
        lines.append(f"- Нерешённый вопрос: {redact_sensitive(str(q))}")

    if handoffs:
        lines.extend(["", "## Заявки на передачу менеджеру", ""])
        for h in handoffs:
            lines.append(
                f"- Заявка `{h.get('handoff_key', '')[:12]}` ({h.get('created_at')}): статус=`{h.get('status')}`, "
                f"карточка=`{h.get('card_status')}`, файл=`{h.get('file_status')}`, причина: {redact_sensitive(h.get('reason', ''))}"
            )

    lines.extend(["", "## Полная история переписки", ""])
    for t in turns:
        role = "Клиент" if t.get("role") == "user" else "Консультант EdPalm"
        ts = (t.get("created_at") or "")[:19].replace("T", " ")
        lines.append(f"### {role} ({ts})")
        lines.append(redact_sensitive(t.get("content") or ""))
        lines.append("")

    if buffered:
        lines.append("### Необработанные сообщения в буфере")
        for m in buffered:
            lines.append(f"- [{m.get('created_at')}] msg_id={m.get('message_id')}: {redact_sensitive(m.get('raw_text') or '')}")
        lines.append("")

    # Also cover customer-provided state fields in the header/recommendations.
    return redact_sensitive_text("\n".join(lines).strip()) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chat-id", type=int, required=True, help="Telegram chat_id to export")
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "edpalm.sqlite3")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    store = SQLiteStore(str(args.db))
    try:
        md = export_chat_markdown(store, args.chat_id)
    finally:
        store.close()
    out = args.output or (ROOT / "data" / "exports" / f"chat_{args.chat_id}.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    print(str(out))


if __name__ == "__main__":
    main()
