"""Metrics computed from the live EdPalm store (read-only queries only)."""
from __future__ import annotations

from datetime import datetime, timezone

from dashboard.app import _iso_at_midnight_utc, _median, _p90, fetch_all, fetch_one


def funnel(days: int) -> dict:
    since = _iso_at_midnight_utc(days)
    chats = fetch_one("SELECT COUNT(DISTINCT chat_id) c FROM conversation_turns WHERE created_at >= ?", (since,))['c']
    dialogs = fetch_one("SELECT COUNT(*) c FROM conversation_turns WHERE role='user' AND created_at >= ?", (since,))['c']
    recommendations = fetch_one(
        "SELECT COUNT(*) c FROM chat_state WHERE recommendation_json IS NOT NULL AND recommendation_json NOT IN ('{}','')",
    )['c']
    handoffs = fetch_one("SELECT COUNT(*) c FROM handoffs WHERE created_at >= ?", (since,))['c']
    notified = fetch_one(
        "SELECT COUNT(*) c FROM handoffs WHERE created_at >= ? AND card_status IN ('notified','saved_fallback')",
        (since,),
    )['c']
    return {
        'chats_with_dialog': chats,
        'customer_messages': dialogs,
        'chats_with_recommendation': recommendations,
        'handoffs_requested': handoffs,
        'handoffs_delivered': notified,
    }


def response_speed(days: int) -> dict:
    """Time from the customer's incoming message to the next bot reply.

    incoming_messages.created_at is the real customer send time. For each
    incoming message we take the earliest assistant turn in the same chat
    that happened after it; deltas over 900s are excluded because they
    measure human idle gaps and handoff pauses, not bot latency.
    """
    since = _iso_at_midnight_utc(days)
    incoming = fetch_all(
        "SELECT chat_id, created_at FROM incoming_messages WHERE created_at >= ? ORDER BY chat_id, message_id",
        (since,),
    )
    replies = fetch_all(
        "SELECT chat_id, created_at FROM conversation_turns WHERE role='assistant' ORDER BY chat_id, id"
    )
    replies_by_chat: dict[int, list] = {}
    for row in replies:
        parsed = _parse(row['created_at'])
        if parsed is not None:
            replies_by_chat.setdefault(row['chat_id'], []).append(parsed)

    deltas = []
    for row in incoming:
        sent = _parse(row['created_at'])
        if sent is None:
            continue
        chat_replies = replies_by_chat.get(row['chat_id'])
        if not chat_replies:
            continue
        # First reply strictly after this customer message (chat replies are sorted).
        for reply_at in chat_replies:
            if reply_at > sent:
                delta = (reply_at - sent).total_seconds()
                if 0 < delta <= 900:
                    deltas.append(delta)
                break  # a later reply belongs to a later message
    answered = len(deltas)
    under_60 = sum(1 for d in deltas if d <= 60)
    under_300 = sum(1 for d in deltas if d <= 300)
    return {
        'replies_measured': answered,
        'median_seconds': _median(deltas),
        'p90_seconds': _p90(deltas),
        'share_within_60s': round(under_60 / answered, 3) if answered else None,
        'share_within_300s': round(under_300 / answered, 3) if answered else None,
        'note': 'Pairs each incoming message with the first later bot reply; '
                'gaps over 900s are excluded (human idle time, not bot latency).',
    }


def _parse(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None


def health() -> dict:
    paused = fetch_one("SELECT COUNT(*) c FROM chat_state WHERE bot_paused=1")['c']
    total_chats = fetch_one("SELECT COUNT(*) c FROM chat_state")['c']
    buffered = fetch_one(
        "SELECT COUNT(*) c FROM incoming_messages WHERE status='buffered' "
        "AND NOT EXISTS (SELECT 1 FROM conversation_turns t WHERE t.chat_id=incoming_messages.chat_id "
        "AND t.role='assistant' AND t.created_at > incoming_messages.created_at)",
    )['c']
    stages = {r['stage'] or 'unknown': r['c'] for r in fetch_all(
        "SELECT stage, COUNT(*) c FROM chat_state GROUP BY stage")}
    return {
        'total_chats': total_chats,
        'paused_chats': paused,
        'unanswered_buffered': buffered,
        'stages': stages,
    }


def objections(days: int) -> list[dict]:
    since = _iso_at_midnight_utc(days)
    rows = fetch_all("SELECT objections_json FROM chat_state WHERE objections_json IS NOT NULL AND objections_json != '[]'")
    counts: dict[str, int] = {}
    for row in rows:
        import json
        try:
            items = json.loads(row['objections_json'])
        except (ValueError, TypeError):
            continue
        for item in items:
            text = str(item.get('text') or '').strip()
            if len(text) < 8:
                continue
            # Group by first 60 chars to merge paraphrases coarsely.
            key = text[:60]
            counts[key] = counts.get(key, 0) + 1
    top = sorted(counts.items(), key=lambda kv: -kv[1])[:12]
    return [{'text': text, 'count': count} for text, count in top]


def tariffs() -> list[dict]:
    rows = fetch_all(
        "SELECT child_recommendations_json FROM chat_state "
        "WHERE child_recommendations_json IS NOT NULL AND child_recommendations_json NOT IN ('{}','')"
    )
    import json
    counts: dict[str, int] = {}
    for row in rows:
        try:
            data = json.loads(row['child_recommendations_json'])
        except (ValueError, TypeError):
            continue
        for item in data.values():
            name = str(item.get('primary_tariff') or '').strip()
            if name:
                counts[name] = counts.get(name, 0) + 1
    return sorted(
        [{'tariff': name, 'count': count} for name, count in counts.items()],
        key=lambda item: -item['count'],
    )


def recent_handoffs(days: int) -> list[dict]:
    since = _iso_at_midnight_utc(days)
    return fetch_all(
        "SELECT chat_id, reason, status, card_status, file_status, trigger, created_at "
        "FROM handoffs WHERE created_at >= ? ORDER BY id DESC LIMIT 20",
        (since,),
    )


def daily_activity(days: int) -> list[dict]:
    since = _iso_at_midnight_utc(days)
    rows = fetch_all(
        "SELECT substr(created_at, 1, 10) day, role, COUNT(*) c FROM conversation_turns "
        "WHERE created_at >= ? GROUP BY day, role ORDER BY day",
        (since,),
    )
    by_day: dict[str, dict] = {}
    for row in rows:
        entry = by_day.setdefault(row['day'], {'date': row['day'], 'user': 0, 'assistant': 0})
        if row['role'] in ('user', 'assistant'):
            entry[row['role']] = row['c']
    return sorted(by_day.values(), key=lambda item: item['date'])
