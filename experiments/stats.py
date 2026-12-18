"""Descriptive metrics and independent-proportion comparisons."""

from __future__ import annotations

from math import ceil, sqrt
from statistics import NormalDist, fmean, median

METRICS = {
    "reply_rate": {
        "label": "Получили ответ", "kind": "rate",
        "description": "Доля участников, которым доставлен первый ответ.",
    },
    "reply_within_1m": {
        "label": "Ответ за 1 минуту", "kind": "rate",
        "description": "Доля всех участников группы, получивших первый ответ за 60 секунд или быстрее.",
    },
    "reply_within_5m": {
        "label": "Ответ за 5 минут", "kind": "rate",
        "description": "Доля всех участников группы, получивших первый ответ за 5 минут или быстрее.",
    },
    "handoff_rate": {
        "label": "Переданы продавцу", "kind": "rate",
        "description": "Доля участников с подтверждённой передачей продавцу.",
    },
    "lead_rate": {
        "label": "Квалифицированные лиды", "kind": "rate",
        "description": "Доля участников, отмеченных как HOT или WARM или квалифицированных продавцом.",
    },
    "conversion_rate": {
        "label": "Конверсия в продажу", "kind": "rate",
        "description": "Доля участников с подтверждённой продажей.",
    },
    "mean_response_seconds": {
        "label": "Среднее время ответа", "kind": "seconds",
        "description": "Среднее время до первого ответа среди получивших ответ.",
    },
    "p50_response_seconds": {
        "label": "Медиана времени ответа", "kind": "seconds",
        "description": "Медиана времени до первого ответа среди получивших ответ.",
    },
    "p90_response_seconds": {
        "label": "Время ответа P90", "kind": "seconds",
        "description": "Время, за которое ответили 90% участников из числа получивших ответ.",
    },
}


def _p90(times: list[float]) -> float:
    ordered = sorted(times)
    return ordered[ceil(len(ordered) * 0.9) - 1]


_RATE_EVENTS = {
    "reply_rate": "response",
    "handoff_rate": "handoff",
    "lead_rate": "lead",
    "conversion_rate": "conversion",
}
_RESPONSE_LIMITS = {"reply_within_1m": 60, "reply_within_5m": 300}
_RATE_METRICS = _RATE_EVENTS.keys() | _RESPONSE_LIMITS.keys()
_TIME_SUMMARIES = {
    "mean_response_seconds": fmean, "p50_response_seconds": median, "p90_response_seconds": _p90,
}
_NORMAL = NormalDist()
_Z_95 = _NORMAL.inv_cdf(0.975)


def summarize(metric: str, participants: int, counts: dict[str, int], times: list[float]) -> dict:
    if metric in _RATE_METRICS:
        if metric in _RESPONSE_LIMITS:
            numerator = sum(time <= _RESPONSE_LIMITS[metric] for time in times)
        else:
            numerator = counts.get(_RATE_EVENTS[metric], 0)
        return {
            "value": numerator / participants if participants else None,
            "numerator": numerator,
            "denominator": participants,
        }
    return {
        "value": _TIME_SUMMARIES[metric](times) if times else None,
        "numerator": None,
        "denominator": len(times),
    }


def _wilson(count: int, total: int) -> tuple[float, float]:
    rate = count / total
    scale = 1 + _Z_95**2 / total
    center = (rate + _Z_95**2 / (2 * total)) / scale
    half_width = _Z_95 * sqrt(rate * (1 - rate) / total + _Z_95**2 / (4 * total**2)) / scale
    return max(0.0, center - half_width), min(1.0, center + half_width)


def compare(metric: str, a: dict, b: dict) -> dict:
    """Report B minus A. Time estimates describe responders only."""
    is_rate = metric in _RATE_METRICS
    result = {
        "delta": None,
        "p_value": None,
        "confidence_low": None,
        "confidence_high": None,
        "method": "newcombe_95" if is_rate else "responded_only",
    }
    first, second = a["value"], b["value"]
    if first is None or second is None:
        return result
    difference = second - first
    result["delta"] = difference
    if not is_rate:
        return result

    n_a, n_b = a["denominator"], b["denominator"]
    count_a, count_b = a["numerator"], b["numerator"]
    low_a, high_a = _wilson(count_a, n_a)
    low_b, high_b = _wilson(count_b, n_b)
    result["confidence_low"] = max(-1.0, difference - sqrt((second - low_b)**2 + (high_a - first)**2))
    result["confidence_high"] = min(1.0, difference + sqrt((high_b - second)**2 + (first - low_a)**2))

    pooled = (count_a + count_b) / (n_a + n_b)
    if min(n_a * pooled, n_b * pooled, n_a * (1 - pooled), n_b * (1 - pooled)) >= 5:
        standard_error = sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
        result["p_value"] = 2 * _NORMAL.cdf(-abs(difference / standard_error))
    return result
