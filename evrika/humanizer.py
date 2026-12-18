"""Turn a single Bedrock reply into Telegram-style message bubbles + extract CRM state.

The model returns JSON with both "messages" (text bubbles) and "crm_state" (analytics).
This module is pure and safe to exercise without Telegram or AWS.
"""
from __future__ import annotations

import json
import random
import re
from typing import Any


FALLBACK_MESSAGE = 'Одну секунду, я уточню информацию и вернусь к вам!'


def _extract_json(raw: str) -> Any:
    raw = raw.strip()
    if raw.startswith('```'):
        lines = raw.splitlines()
        if len(lines) >= 3 and lines[-1].strip() == '```':
            raw = '\n'.join(lines[1:-1]).strip()
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        pass
    # Model sometimes adds text around the object: take the outermost {...}.
    start, end = raw.find('{'), raw.rfind('}')
    if 0 <= start < end:
        try:
            return json.loads(raw[start:end + 1])
        except (ValueError, TypeError):
            return None
    return None


def _looks_like_json(raw: str) -> bool:
    text = raw.strip().lstrip('`').strip()
    return text.startswith('{') or '"messages"' in raw or '"crm_state"' in raw


def parse_response(raw: str, max_bubbles: int = 3) -> tuple[list[str], dict | None]:
    """Parse full model response into (bubbles, crm_state).

    Returns (list_of_message_strings, crm_state_dict_or_None).
    Falls back gracefully on malformed JSON.
    """
    if not isinstance(raw, str) or not raw.strip():
        return [], None

    max_bubbles = max(1, min(4, max_bubbles))
    payload = _extract_json(raw)
    crm_state: dict | None = None

    if isinstance(payload, dict):
        crm_state = payload.get('crm_state')
        if not isinstance(crm_state, dict):
            crm_state = None

        if isinstance(payload.get('messages'), list):
            values = [x.strip()[:4000] for x in payload['messages']
                      if isinstance(x, str) and x.strip()]
        elif isinstance(payload.get('message'), str):
            values = [payload['message'].strip()[:4000]]
        else:
            values = [raw.strip()[:4000]]
    elif isinstance(payload, list):
        values = [x.strip()[:4000] for x in payload if isinstance(x, str) and x.strip()]
    elif _looks_like_json(raw):
        # Broken or truncated JSON must never reach the client as raw text.
        values = [FALLBACK_MESSAGE]
    else:
        values = [raw.strip()[:4000]]

    if not values:
        return [], crm_state

    if len(values) > max_bubbles:
        values = values[:max_bubbles - 1] + ['\n'.join(values[max_bubbles - 1:])[:4000]]

    return values, crm_state


def parse_bubbles(raw: str, max_bubbles: int = 3) -> list[str]:
    """Backward-compatible: return only message bubbles."""
    bubbles, _ = parse_response(raw, max_bubbles)
    return bubbles


def typing_seconds(
    text: str, chars_per_second: float = 14.0,
    min_seconds: float = 1.2, max_seconds: float = 7.0,
) -> float:
    """Jittered delay proportional to text length, hard-limited for sanity."""
    chars_per_second = max(1.0, chars_per_second)
    min_seconds = max(0.1, min_seconds)
    max_seconds = max(min_seconds, max_seconds)
    calculated = len(text) / chars_per_second * random.uniform(0.80, 1.25)
    return max(min_seconds, min(max_seconds, calculated + random.uniform(0.25, 0.85)))


def pre_message_pause(index: int) -> float:
    """Short thinking pause or an even shorter gap between message bubbles."""
    return random.uniform(0.5, 1.6) if index == 0 else random.uniform(0.4, 1.4)


_PERSON = r'(?:менеджер|специалист|консультант|сотрудник)\w*'
_CLAIM = re.compile(
    rf'\b(?:подключаю|подключил\w*|передаю|передал\w*|уведомил\w*|отправил\w*|связал\w*)\b[^.!?\n]*{_PERSON}'
    rf'|\b{_PERSON}\b[^.!?\n]*(?:подключ[её]н\w*|уведомл[её]н\w*|скоро\s+напишет|ответит\s+вам)'
    rf'|\b(?:запрос|вопрос|заявка)\b[^.!?\n]*(?:передан\w*|отправлен\w*)[^.!?\n]*{_PERSON}'
    r'|\b(?:поговорите|обсудите)\s+с\s+ним\s+здесь'
    r'|\bон\s+ответит\s+вам\s+в\s+этом\s+чате', re.I,
)
_FUTURE = re.compile(rf'\b(?:подключу|передам|уведомлю|отправлю)\b[^.!?\n]*{_PERSON}', re.I)
_OFFER = re.compile(r'\b(?:могу|можем|хотите|если|при\s+согласии)\b', re.I)
_FALLBACK = 'Продолжу помогать здесь; если нужно подключить менеджера, подтвердите, пожалуйста.'


def sanitize_unconfirmed_handoff_reply(text: str) -> str:
    """Discard affirmative transfer claims while keeping the original text intact.

    When nothing matches, the input is returned byte-for-byte (no resplitting,
    no re-joining, no whitespace loss). When a claim is found, only the
    matching sentence spans are removed; all original spacing, paragraphs and
    double newlines outside those spans stay untouched.
    """
    if not text:
        return text
    pending = _CLAIM.finditer(text)
    matches = []
    for m in pending:
        # A refusal such as "не передала" is not a successful transfer claim.
        if re.search(r'\bне\s+$', text[max(0, m.start() - 12):m.start()], re.I):
            continue
        matches.append(m)
    for m in _FUTURE.finditer(text):
        if _OFFER.search(text[max(0, m.start() - 40):m.start() + 120]):
            continue
        # Only future claims without a conditional offer are removed.
        matches.append(m)
    if not matches:
        return text
    # Expand each match to the full sentence span without touching other text.
    spans = []
    for m in matches:
        start = m.start()
        end = m.end()
        # Grow to sentence boundaries but never across a paragraph break.
        while start > 0 and text[start - 1] not in '.!?\n':
            start -= 1
        while end < len(text) and text[end] not in '.!?\n':
            end += 1
        # Include the trailing terminator if present.
        if end < len(text) and text[end] in '.!?':
            end += 1
        spans.append((max(0, start), min(len(text), end)))
    spans.sort()
    merged = []
    for s, e in spans:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    # Build result by removing merged spans.
    pieces = []
    prev = 0
    for s, e in merged:
        pieces.append(text[prev:s])
        prev = e
    pieces.append(text[prev:])
    result = ''.join(pieces).strip()
    return result or _FALLBACK
