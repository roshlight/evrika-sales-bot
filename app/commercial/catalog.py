"""Fail-closed runtime access to the diagnostic commercial catalog.

Observations are never offers. This module intentionally has no network or
mutation behavior; updates are an explicit, reviewed operator action.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
from typing import Any

DEFAULT_CATALOG = Path(__file__).resolve().parents[2] / "knowledge" / "commercial" / "catalog.json"
COLLECTIONS = ("offers", "promotions", "payment_plans", "matcapital_policies")


class CatalogError(ValueError):
    """Catalog missing, malformed, or unsafe for runtime use."""


def validate_catalog(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise CatalogError("catalog root must be an object")
    if data.get("schema_version") != "1.0":
        raise CatalogError("unsupported commercial catalog schema_version")
    if not isinstance(data.get("runtime_configuration"), dict):
        raise CatalogError("runtime_configuration is required")
    if not isinstance(data.get("offers"), list) or not isinstance(data.get("observations"), list):
        raise CatalogError("offers and observations must be arrays")
    for collection in COLLECTIONS:
        if not isinstance(data.get(collection), list):
            raise CatalogError(f"{collection} must be an array")
    if len(data["observations"]) < 1:
        raise CatalogError("expected at least one diagnostic observation")
    ids: set[str] = set()
    for item in data["observations"]:
        if not isinstance(item, dict) or item.get("status") != "observation_only" or item.get("quote_eligible") is not False:
            raise CatalogError("observations must remain non-quotable diagnostic records")
    required_validity_keys = (
        "effective_at", "expires_at", "verified_at", "revalidate_after",
        "source_timezone", "source_validity_text",
    )
    required_source_keys = ("source_id", "url", "locator", "captured_at", "content_hash")
    required_verification_keys = ("status", "method", "verified_by", "conditions_confirmed", "open_questions")
    for collection in COLLECTIONS:
        for row in data[collection]:
            if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"]:
                raise CatalogError(f"invalid record in {collection}")
            if row["id"] in ids:
                raise CatalogError("duplicate commercial record id")
            ids.add(row["id"])
            val = row.get("validity")
            if not isinstance(val, dict) or any(k not in val for k in required_validity_keys):
                raise CatalogError(f"record {row['id']} in {collection} is missing required validity keys")
            src = row.get("source")
            if not isinstance(src, dict) or any(k not in src for k in required_source_keys):
                raise CatalogError(f"record {row['id']} in {collection} is missing required source keys")
            ver = row.get("verification")
            if not isinstance(ver, dict) or any(k not in ver for k in required_verification_keys):
                raise CatalogError(f"record {row['id']} in {collection} is missing required verification keys")
    if isinstance(data.get("public_prices"), list):
        for row in data["public_prices"]:
            if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"]:
                raise CatalogError("invalid record in public_prices")
            if row["id"] in ids:
                raise CatalogError("duplicate commercial record id in public_prices")
            ids.add(row["id"])
            val = row.get("validity")
            if not isinstance(val, dict) or any(k not in val for k in required_validity_keys):
                raise CatalogError(f"record {row['id']} in public_prices is missing required validity keys")
            src = row.get("source")
            if not isinstance(src, dict) or any(k not in src for k in required_source_keys):
                raise CatalogError(f"record {row['id']} in public_prices is missing required source keys")
            ver = row.get("verification")
            if not isinstance(ver, dict) or any(k not in ver for k in required_verification_keys):
                raise CatalogError(f"record {row['id']} in public_prices is missing required verification keys")
    # Structural schema validation when the optional standard validator exists.
    try:
        from jsonschema import Draft202012Validator, FormatChecker
    except ImportError:
        pass
    else:
        try:
            Draft202012Validator.check_schema(data.get("record_schema", {}))
            errors = list(Draft202012Validator(data["record_schema"], format_checker=FormatChecker()).iter_errors(data))
        except Exception as exc:
            raise CatalogError(f"catalog schema cannot be checked: {exc}") from exc
        if errors:
            first = errors[0]
            raise CatalogError(f"schema violation at {list(first.absolute_path)}: {first.message}")
    return data


def load_catalog(path: str | Path = DEFAULT_CATALOG, *, allow_synthetic_fixture: bool = True) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogError(f"cannot read commercial catalog: {exc}") from exc
    if not allow_synthetic_fixture and (
        "SYNTHETIC_TEST_FIXTURE" in str(data.get("purpose", ""))
        or "SYNTHETIC_APPROVED_FIXTURE" in (data.get("runtime_configuration", {}).get("approved_price_source_ids") or [])
    ):
        raise CatalogError("synthetic test fixture catalog cannot be loaded in production runtime")
    return validate_catalog(data)


def _time(value: str | datetime) -> datetime:
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    return value.astimezone(timezone.utc)


def _current(row: dict[str, Any], now: datetime, max_age_hours: float) -> bool:
    validity = row.get("validity") or {}
    verified = validity.get("verified_at")
    revalidate = validity.get("revalidate_after")
    try:
        checked = _time(verified) if verified else None
        expiry = _time(validity["expires_at"]) if validity.get("expires_at") else None
        refresh = _time(revalidate) if revalidate else None
        effective = _time(validity["effective_at"]) if validity.get("effective_at") else None
    except (AttributeError, TypeError, ValueError, KeyError):
        return False
    return bool(checked and checked <= now and now - checked <= timedelta(hours=max_age_hours)
                and (effective is None or effective <= now)
                and refresh and now <= refresh and (expiry is None or now < expiry))


def applicable(row: dict[str, Any], request: dict[str, Any]) -> bool:
    """Exact matching of known requested scope; unknown requested scope is not inferred."""
    scope = row.get("scope") or {}
    keys = ("market", "currency", "grade", "academic_year", "tariff", "contract_type")
    for key in keys:
        wanted = request.get(key)
        actual = scope.get(key)
        if wanted is not None and (actual is None or actual != wanted):
            return False
    if scope.get("duration", {}).get("confirmed") is not True:
        return False
    gia = scope.get("GIA") or {}
    grade = scope.get("grade")
    gia_ok = (gia.get("confirmed") is True
              or (isinstance(grade, int) and grade < 9 and gia.get("status") == "not_applicable"))
    if scope.get("attestation") == "unknown" or not gia_ok:
        return False
    if scope.get("services", {}).get("complete") is not True:
        return False
    if row.get("eligibility", {}).get("confirmed") is not True:
        return False
    return True


def select_offers(catalog: dict[str, Any], request: dict[str, Any], *, now: str | datetime,
                  max_age_hours: float | None = None, limit: int = 2) -> list[dict[str, Any]]:
    """Return only explicitly approved, fresh offers; output is a minimized projection."""
    validate_catalog(catalog)
    cfg = catalog["runtime_configuration"]
    age = max_age_hours if max_age_hours is not None else cfg.get("freshness_max_age_hours")
    if cfg.get("price_publication_enabled") is not True or not isinstance(age, (int, float)) or age <= 0:
        return []
    if limit < 1:
        return []
    current = _time(now)
    approved_sources = set(cfg.get("approved_price_source_ids", []))
    result = []
    for row in catalog["offers"]:
        if (row.get("status") != "active" or row.get("quote_eligible") is not True
                or row.get("source", {}).get("source_id") not in approved_sources
                or row.get("verification", {}).get("status") != "verified"
                or row.get("verification", {}).get("conditions_confirmed") is not True
                or row.get("verification", {}).get("open_questions")
                or not _current(row, current, float(age)) or not applicable(row, request)):
            continue
        price = row.get("price", {})
        scope = row["scope"]
        if not isinstance(price.get("amount"), (int, float)) or scope.get("currency") is None:
            continue
        projected = {
            "id": row["id"],
            "name": scope["tariff"],
            "market": scope["market"],
            "currency": scope["currency"],
            "grade": scope["grade"],
            "academic_year": scope["academic_year"],
            "confidence_level": "verified_offer",
            "price": deepcopy(price),
            "duration": deepcopy(scope.get("duration")),
            "attestation": scope.get("attestation"),
            "GIA": deepcopy(scope.get("GIA")),
            "services": deepcopy(scope.get("services", {}).get("included", [])),
            "conditions": deepcopy(row.get("eligibility", {}).get("conditions", [])),
            "condition_key": (row.get("eligibility") or {}).get("conditions_key"),
            "conflict": deepcopy(row.get("conflict")),
            "source_url": row["source"].get("url"),
            "verified_at": row["validity"]["verified_at"],
        }
        result.append(projected)
    return result[:limit]


def select_public_prices(catalog: dict[str, Any], request: dict[str, Any], *, now: str | datetime,
                         max_age_hours: float | None = None, limit: int = 12) -> list[dict[str, Any]]:
    """Return cross-verified publicly displayed prices with required conditions.

    This is the intermediate confidence level ('verified_public_price'): it does
    not claim a final binding contract offer, requires fresh verification from
    approved public sources, and preserves mandatory caveats (e.g. Moscow
    registration for 'Заочный').
    """
    validate_catalog(catalog)
    cfg = catalog["runtime_configuration"]
    age = max_age_hours if max_age_hours is not None else cfg.get("freshness_max_age_hours")
    enabled = (
        cfg.get("public_price_publication_enabled") is True
        or cfg.get("price_publication_enabled") is True
    )
    if not enabled or not isinstance(age, (int, float)) or age <= 0 or limit < 1:
        return []
    current = _time(now)
    approved_sources = set(
        cfg.get("approved_public_price_source_ids")
        or cfg.get("approved_price_source_ids")
        or []
    )
    result: list[dict[str, Any]] = []
    for row in catalog.get("public_prices", []):
        if (row.get("status") != "active" or row.get("quote_eligible") is not True
                or row.get("source", {}).get("source_id") not in approved_sources
                or row.get("verification", {}).get("status") != "verified"
                or row.get("verification", {}).get("conditions_confirmed") is not True
                or row.get("verification", {}).get("open_questions")
                or not _current(row, current, float(age))):
            continue
        scope = row.get("scope") or row
        market = row.get("market") or scope.get("market")
        currency = row.get("currency") or scope.get("currency")
        grade = row.get("grade") if row.get("grade") is not None else scope.get("grade")
        year = row.get("academic_year") or scope.get("academic_year")
        name = row.get("name") or scope.get("tariff")
        if request.get("market") is not None and market != request.get("market"):
            continue
        if request.get("currency") is not None and currency != request.get("currency"):
            continue
        if request.get("grade") is not None and grade != request.get("grade"):
            continue
        if request.get("academic_year") is not None and year != request.get("academic_year"):
            continue
        if request.get("tariff") is not None and name != request.get("tariff"):
            continue
        price = row.get("price") or {}
        if not isinstance(price.get("amount"), (int, float)) or not currency:
            continue
        conds = row.get("conditions")
        if conds is None:
            conds = (row.get("eligibility") or {}).get("conditions") or []
        cond_key = row.get("condition_key") or (row.get("eligibility") or {}).get("conditions_key")
        result.append({
            "id": row["id"],
            "name": name,
            "market": market,
            "currency": currency,
            "grade": grade,
            "academic_year": year,
            "confidence_level": row.get("confidence_level") or "verified_public_price",
            "price": deepcopy(price),
            "duration": deepcopy(row.get("duration") or scope.get("duration")),
            "conditions": deepcopy(conds),
            "condition_key": cond_key,
            "source_url": row["source"].get("url"),
            "verified_at": row["validity"]["verified_at"],
        })
    return result[:limit]


def lookup_commercial_context(catalog: dict[str, Any], request: dict[str, Any], *,
                              now: str | datetime, max_age_hours: float | None = None,
                              limit: int = 12) -> dict[str, Any]:
    """Return applicable offers, verified public prices, promotions, payment plans and matcapital terms."""
    offers = select_offers(catalog, request, now=now, max_age_hours=max_age_hours, limit=limit)
    public_prices = select_public_prices(catalog, request, now=now, max_age_hours=max_age_hours, limit=limit)
    offer_ids = {o["id"] for o in offers} | {p["id"] for p in public_prices}
    current = _time(now)
    cfg = catalog.get("runtime_configuration", {})
    age = max_age_hours if max_age_hours is not None else cfg.get("freshness_max_age_hours")
    pub_enabled = cfg.get("price_publication_enabled") is True and isinstance(age, (int, float)) and age > 0
    approved_sources = set(cfg.get("approved_price_source_ids", []))
    wanted_market = request.get("market")

    active_promotions: list[dict[str, Any]] = []
    expired_promotions: list[dict[str, Any]] = []
    for promo in catalog.get("promotions", []):
        exp_raw = (promo.get("validity") or {}).get("expires_at")
        is_expired = False
        if exp_raw:
            try:
                is_expired = _time(exp_raw) <= current
            except (TypeError, ValueError):
                pass
        if is_expired or promo.get("status") == "expired":
                expired_promotions.append({
                    "id": promo.get("id"),
                    "name": promo.get("name"),
                    "promocode": promo.get("promocode"),
                    "expires_at": exp_raw,
                    "status": "expired",
                })
                continue
        if (pub_enabled and promo.get("status") == "active" and promo.get("quote_eligible") is True
                and promo.get("source", {}).get("source_id") in approved_sources
                and promo.get("verification", {}).get("status") == "verified"
                and _current(promo, current, float(age))):
            elig_ids = set(promo.get("eligible_offer_ids") or [])
            if not offer_ids or not elig_ids or (offer_ids & elig_ids):
                active_promotions.append({
                    "id": promo["id"],
                    "name": promo["name"],
                    "benefit": deepcopy(promo.get("benefit")),
                    "promocode": promo.get("promocode"),
                    "eligible_offer_ids": list(elig_ids),
                    "conditions": deepcopy(promo.get("eligibility", {}).get("conditions", [])),
                    "end_condition": promo.get("end_condition"),
                })

    active_payment_plans: list[dict[str, Any]] = []
    for pp in catalog.get("payment_plans", []):
        if wanted_market and pp.get("market") and pp.get("market") != wanted_market:
            continue
        if (pub_enabled and pp.get("status") == "active" and pp.get("quote_eligible") is True
                and pp.get("source", {}).get("source_id") in approved_sources
                and pp.get("verification", {}).get("status") == "verified"
                and _current(pp, current, float(age))):
            active_payment_plans.append({
                "id": pp["id"],
                "market": pp.get("market"),
                "currency": pp.get("currency"),
                "provider_name": pp.get("provider_name"),
                "advertised_rate_percent": pp.get("advertised_rate_percent"),
                "number_of_payments": pp.get("number_of_payments"),
                "term": pp.get("term"),
                "schedule": deepcopy(pp.get("schedule", [])),
                "total_payable": pp.get("total_payable"),
            })

    active_matcapital: list[dict[str, Any]] = []
    for mc in catalog.get("matcapital_policies", []):
        if (pub_enabled and mc.get("status") == "active" and mc.get("quote_eligible") is True
                and mc.get("source", {}).get("source_id") in approved_sources
                and mc.get("verification", {}).get("status") == "verified"
                and _current(mc, current, float(age))):
            active_matcapital.append({
                "id": mc["id"],
                "capital_type": mc.get("capital_type"),
                "education_provider": mc.get("education_provider"),
                "contract_url": mc.get("contract_url"),
                "eligible_service_description": mc.get("eligible_service_description"),
                "full_payment_allowed": mc.get("full_payment_allowed"),
                "partial_payment_allowed": mc.get("partial_payment_allowed"),
            })

    seen_exp_codes = {str(p.get("promocode") or "").upper() for p in expired_promotions if p.get("promocode")}
    for ev in catalog.get("public_terms_evidence", []):
        if not isinstance(ev, dict) or ev.get("record_type") != "promotion" or ev.get("temporal_status") != "expired":
            continue
        codes = ev.get("promocodes_observed") or []
        raw_src = ev.get("structured_source") or {}
        code = codes[0] if codes else None
        if code and code.upper() in seen_exp_codes:
            continue
        if code:
            seen_exp_codes.add(code.upper())
        expired_promotions.append({
            "id": f"EXP_{raw_src.get('_id') or (code or 'PROMO')}",
            "name": raw_src.get("heading") or (ev.get("quote") or "")[:120],
            "promocode": code,
            "expires_at": ev.get("expires_at_observed"),
            "status": "expired",
        })

    statements = [
        {"statement_id": s.get("statement_id"), "topic": s.get("topic"), "market": s.get("market"),
         "statement": s.get("statement"), "qualification": s.get("qualification")}
        for s in catalog.get("public_statements", [])
        if not wanted_market or not s.get("market") or s.get("market") == wanted_market
    ]
    return {
        "offers": offers,
        "public_prices": public_prices,
        "promotions": active_promotions,
        "expired_promotions": expired_promotions,
        "payment_plans": active_payment_plans,
        "matcapital_policies": active_matcapital,
        "public_statements": statements,
    }


_MONEY = re.compile(
    # Currency-adjacent amounts: "$500", "1100 USD", "50 000 ₽", "1100 руб."
    r"(?<![\w-])(?:(?P<cur1>[$€£])\s?(?P<num1>\d{1,3}(?:[\s\u00a0,]\d{3})*(?:[.,]\d+)?|\d+(?:[.,]\d+)?)|(?P<num2>\d{1,3}(?:[\s\u00a0]\d{3})+(?:[.,]\d+)?|\d{1,3}(?:,\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)\s?(?P<cur2>RUB|USD|EUR|руб(?:лей|ля|ль|лями|лях|\.)?|₽))(?![\w-])",
    re.I,
)
_NON_ANNUAL_PERIOD_HINT = re.compile(
    r"в\s+месяц|за\s+1?\s*месяц|ежемесячн|помесячн|/\s*мес\b|в\s+мес\b|per\s+month"
    r"|за\s+недел\w*|в\s+недел\w*|еженедельн|/\s*нед\b|per\s+week"
    r"|за\s+день|в\s+день|за\s+сутк\w*|/\s*день\b|per\s+day"
    r"|за\s+четверт\w*|за\s+семестр\w*|за\s+триместр\w*|за\s+полугоди\w*",
    re.I,
)
_SCALED_MONEY = re.compile(
    r"(?<![\w-])(?P<num>\d+(?:[.,]\d+)?)\s*(?P<scale>тыс(?:яч\w*|\.)?|млн|миллион\w*)"
    r"(?:\s*(?P<cur>руб(?:лей|ля|ль|лями|лях|\.)?|RUB|₽|доллар\w*|USD|\$|евро|EUR|€|GBP|£))?(?![\w-])",
    re.I,
)
_BARE_PRICE_NUMBER = re.compile(
    r"(?:(?:цена|стоимост\w*|тариф\w*|базов\w*|классн\w*|персональн\w*|заочн\w*|стоит|составля\w*|обойд\w*)"
    r"[^.!?\n\d]{0,35}?)"
    r"(?<![\w/-])(?P<num>\d{1,3}(?:[\s\u00a0]\d{3})+|\d{4,6})(?![\w/-])"
    r"(?!\s*(?:[-\u2013/]\s*\d{2,4}|\s*год|\s*учебн))",
    re.I,
)
_TARIFF_NAMES = ("базов", "классн", "персональн", "заочн")

_RU_GRADE_WORDS: dict[str, int] = {
    "перв": 1, "втор": 2, "трет": 3, "четверт": 4, "четвёрт": 4,
    "пят": 5, "шест": 6, "седьм": 7, "восьм": 8, "девят": 9,
    "десят": 10, "одиннадцат": 11,
}
_CLAUSE_GRADE_RE = re.compile(
    r"(?:(?<!\d)(?P<gnum>[1-9]|1[01])\s*(?:-?\w+\s*)?класс\w*)"
    r"|(?:(?P<gword>перв|втор|трет|четв[её]рт|пят|шест|седьм|восьм|девят|десят|одиннадцат)\w*\s+класс\w*)",
    re.I,
)
_CLAUSE_YEAR_RE = re.compile(r"\b(20\d{2})\s*[/\-]\s*(\d{2}|20\d{2})\b")

_RU_NUMBER_WORDS: dict[str, int] = {
    "один": 1, "одна": 1, "одну": 1, "одной": 1,
    "два": 2, "две": 2, "двух": 2,
    "три": 3, "трех": 3, "трёх": 3,
    "четыре": 4, "четырех": 4, "четырёх": 4,
    "пять": 5, "пяти": 5,
    "шесть": 6, "шести": 6,
    "семь": 7, "семи": 7,
    "восемь": 8, "восьми": 8,
    "девять": 9, "девяти": 9,
    "десять": 10, "десяти": 10,
    "одиннадцать": 11, "одиннадцати": 11,
    "двенадцать": 12, "двенадцати": 12,
    "тринадцать": 13, "тринадцати": 13,
    "четырнадцать": 14, "четырнадцати": 14,
    "пятнадцать": 15, "пятнадцати": 15,
    "шестнадцать": 16, "шестнадцати": 16,
    "семнадцать": 17, "семнадцати": 17,
    "восемнадцать": 18, "восемнадцати": 18,
    "девятнадцать": 19, "девятнадцати": 19,
    "двадцать": 20, "двадцати": 20,
    "тридцать": 30, "тридцати": 30,
    "сорок": 40, "сорока": 40,
    "пятьдесят": 50, "пятидесяти": 50,
    "шестьдесят": 60, "шестидесяти": 60,
    "семьдесят": 70, "семидесяти": 70,
    "восемьдесят": 80, "восьмидесяти": 80,
    "девяносто": 90, "девяноста": 90,
    "сто": 100, "ста": 100,
    "двести": 200, "двухсот": 200,
    "триста": 300, "трехсот": 300, "трёхсот": 300,
    "четыреста": 400, "четырехсот": 400, "четырёхсот": 400,
    "пятьсот": 500, "пятисот": 500,
    "шестьсот": 600, "шестисот": 600,
    "семьсот": 700, "семисот": 700,
    "восемьсот": 800, "восьмисот": 800,
    "девятьсот": 900, "девятисот": 900,
}
_WORD_NUM_TOKEN = "|".join(sorted(_RU_NUMBER_WORDS, key=len, reverse=True))
_WORD_MONEY = re.compile(
    rf"(?<![\w-])(?P<words>(?:(?:{_WORD_NUM_TOKEN})(?:\s+с\s+половиной)?\s+)+)"
    r"(?:(?P<scale>(?:тысяч\w*|тыс\.?|миллион\w*|млн\.?))(?:\s+(?P<cur1>руб(?:лей|ля|ль|лями|лях|\.)?|RUB|₽|доллар\w*|USD|\$|евро|EUR|€))?"
    r"|(?P<cur2>руб(?:лей|ля|ль|лями|лях|\.)?|RUB|₽|доллар\w*|USD|\$|евро|EUR|€))(?![\w-])",
    re.I,
)
_DISCOUNT_PERCENT_RE = re.compile(
    r"(?:(?:скидк\w*|акци\w*|кешбэк\w*|кэшбэк\w*|промокод\w*|выгод\w*)[^.!?\n]{0,40}?(?P<p1>\d+(?:[.,]\d+)?)\s*(?:%|процент\w*))"
    r"|(?:(?P<p2>\d+(?:[.,]\d+)?)\s*(?:%|процент\w*)[^.!?\n]{0,30}?(?:скидк\w*|акци\w*|кешбэк\w*|кэшбэк\w*))",
    re.I,
)
_WORD_DISCOUNT_PERCENT_RE = re.compile(
    rf"(?:(?:скидк\w*|акци\w*|кешбэк\w*|кэшбэк\w*|промокод\w*|выгод\w*)[^.!?\n]{{0,35}}?(?P<w1>(?:(?:{_WORD_NUM_TOKEN})\s+)+)процент\w*)"
    rf"|(?:(?P<w2>(?:(?:{_WORD_NUM_TOKEN})\s+)+)процент\w*[^.!?\n]{{0,25}}?(?:скидк\w*|акци\w*|кешбэк\w*|кэшбэк\w*))",
    re.I,
)
_TAX_DEDUCTION_CONTEXT = re.compile(r"вычет\w*|ндфл|фнс|налог\w*", re.I)
# Customer's own budget/expectation words: restating a client-stated budget is
# not a claim about the school's price and must not fail validation.
_CUSTOMER_BUDGET_CONTEXT = re.compile(
    r"\b(?:ваш\w*\s+бюджет\w*|бюджет\w*|(?:мы|вы)\s+рассчитывал\w*|ваш\w*\s+ориентир\w*)\b",
    re.I,
)
_INSTALLMENT_CLAIM_RE = re.compile(
    r"(?:рассроч\w*[^.!?\n]{0,45}?(?:0\s*%|ноль\s+процент\w*|без\s+переплат\w*|беспроцентн\w*|без\s+процент\w*|(?:на\s+)?\d+\s*(?:месяц\w*|мес\.?|платеж\w*|част\w*)))"
    r"|(?:(?:0\s*%|без\s+переплат\w*|беспроцентн\w*|без\s+процент\w*)[^.!?\n]{0,35}?рассроч\w*)"
    r"|(?:оплат\w*\s+(?:частями|в\s+рассрочку)[^.!?\n]{0,35}?(?:без\s+переплат\w*|0\s*%|беспроцентн\w*|на\s+\d+\s*(?:месяц\w*|мес\.?|част\w*)))",
    re.I,
)
_KNOWN_EXPIRED_PROMO_RE = re.compile(r"\b(?:WHITEFRIDAY|WHITE[\s_-]?FRIDAY|BIGSALE|BIG[\s_-]?SALE|BLACKFRIDAY)\b", re.I)
_PROMO_NEGATION_RE = re.compile(
    r"не\s+действ\w*|закончил\w*|завершил\w*|ист[её]к\w*|неактуальн\w*|уже\s+прошл\w*|больше\s+нет|не\s+применя\w*",
    re.I,
)


def _parse_word_number_tokens(raw_words: str) -> float:
    words = (raw_words or "").casefold().split()
    total = 0.0
    half = False
    i = 0
    while i < len(words):
        w = words[i]
        if w == "с" and i + 1 < len(words) and words[i + 1].startswith("половин"):
            half = True
            i += 2
            continue
        if w in _RU_NUMBER_WORDS:
            total += _RU_NUMBER_WORDS[w]
        i += 1
    if total > 0 and half:
        total += 0.5
    return total


def _parse_word_money(match) -> tuple[int | None, str | None]:
    total = _parse_word_number_tokens(match.group("words") or "")
    if total <= 0:
        return None, None
    scale_raw = (match.group("scale") or "").strip().casefold()
    if scale_raw.startswith(("млн", "миллион")):
        total *= 1_000_000
    elif scale_raw.startswith("тыс"):
        total *= 1_000
    cur = (match.group("cur1") or match.group("cur2") or "").strip()
    cur_l = cur.casefold()
    if not cur:
        currency = None
    elif cur == "₽" or cur.upper() == "RUB" or cur_l.startswith("руб"):
        currency = "RUB"
    elif cur == "$" or cur.upper() == "USD" or cur_l.startswith("доллар"):
        currency = "USD"
    elif cur == "€" or cur.upper() == "EUR" or cur_l.startswith("евро"):
        currency = "EUR"
    else:
        currency = None
    return int(round(total)), currency


def _claim_currency(match) -> str | None:
    cur = (match.group("cur1") or match.group("cur2") or "").strip()
    if not cur:
        return None
    if cur == "$":
        return "USD"
    if cur == "€":
        return "EUR"
    if cur == "£":
        return "GBP"
    if cur == "₽" or cur.upper() == "RUB" or cur.lower().startswith("руб"):
        return "RUB"
    if cur.upper() == "USD":
        return "USD"
    if cur.upper() == "EUR":
        return "EUR"
    return None


def _claim_amount(match) -> int | None:
    num = match.group("num1") or match.group("num2")
    if not num:
        return None
    plain = re.sub(r"[\u00a0 ]", "", num.strip("., "))
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", plain):  # 1,100 grouping
        digits = plain.replace(",", "")
    elif re.fullmatch(r"\d+[.,]\d+", plain):  # decimal remainder
        digits = plain.split(",")[0].split(".")[0]
    else:
        digits = re.sub(r"[^\d]", "", plain)
    return int(digits) if digits else None


def _clause_segment(text: str, start: int, end: int) -> str:
    left = max(text.rfind(".", 0, start), text.rfind("!", 0, start), text.rfind("?", 0, start),
               text.rfind("\n", 0, start), text.rfind(";", 0, start), text.rfind(",", 0, start))
    right_candidates = [pos for pos in (text.find(".", end), text.find("!", end), text.find("?", end),
                                        text.find("\n", end), text.find(";", end), text.find(",", end)) if pos != -1]
    right = min(right_candidates) if right_candidates else len(text)
    return text[max(0, left):right].casefold()


def _sentence_segment(text: str, start: int, end: int) -> str:
    left = max(text.rfind(".", 0, start), text.rfind("!", 0, start), text.rfind("?", 0, start),
               text.rfind("\n", 0, start), text.rfind(";", 0, start))
    right_candidates = [pos for pos in (text.find(".", end), text.find("!", end), text.find("?", end),
                                        text.find("\n", end), text.find(";", end)) if pos != -1]
    right = min(right_candidates) if right_candidates else len(text)
    return text[max(0, left):right].casefold()


def _clause_tariffs(text: str, start: int, end: int) -> set[str]:
    """Find tariff stems mentioned in the same clause/segment as the money claim.

    Note: an em-dash '—' connects a tariff name to its price ('Базовый — 50 000 ₽')
    and must NOT split the clause.
    """
    segment = _clause_segment(text, start, end)
    return {stem for stem in _TARIFF_NAMES if stem in segment}


def _extract_grades(segment: str) -> set[int]:
    grades: set[int] = set()
    for m in _CLAUSE_GRADE_RE.finditer(segment):
        if m.group("gnum"):
            grades.add(int(m.group("gnum")))
        elif m.group("gword"):
            stem = m.group("gword").casefold()
            for prefix, gval in _RU_GRADE_WORDS.items():
                if stem.startswith(prefix):
                    grades.add(gval)
                    break
    return grades


def _extract_years(segment: str) -> set[str]:
    years: set[str] = set()
    for m in _CLAUSE_YEAR_RE.finditer(segment):
        y1, y2 = m.group(1), m.group(2)
        if len(y2) == 2:
            y2 = y1[:2] + y2
        years.add(f"{y1}/{y2}")
    return years


def _extract_markets(segment: str) -> set[str]:
    markets: set[str] = set()
    if re.search(r"\b(?:росси\w*|рф|москв\w*)\b", segment, re.I):
        markets.add("RU")
    if re.search(r"\b(?:за\s+рубеж\w*|за\s+границ\w*|международн\w*|герман\w*|турци\w*|оаэ|дуба\w*|казахстан\w*|грузи\w*|армени\w*|серби\w*|кипр\w*|испани\w*)\b", segment, re.I):
        markets.add("INTL")
    return markets


def validate_structured_claims(claims: list[dict[str, Any]], selected: list[dict[str, Any]],
                               *, promotions: list[dict[str, Any]] = (),
                               payment_plans: list[dict[str, Any]] = ()) -> bool:
    """Deterministically verify structured commercial_claims from submit_turn."""
    if not claims:
        return True
    offers_by_id = {item["id"]: item for item in (selected or []) if isinstance(item, dict) and item.get("id")}
    promos_by_id = {p["id"]: p for p in (promotions or []) if isinstance(p, dict) and p.get("id")}
    plans_by_id = {pp["id"]: pp for pp in (payment_plans or []) if isinstance(pp, dict) and pp.get("id")}
    for c in claims:
        if not isinstance(c, dict):
            return False
        oid = c.get("offer_id")
        if oid:
            offer = offers_by_id.get(oid)
            if offer is None:
                return False
            scope = offer.get("scope") or {}
            price = offer.get("price") or {}
            offer_amount = price.get("amount")
            if isinstance(offer_amount, bool) or not isinstance(offer_amount, (int, float)):
                return False
            if c.get("amount") is not None and int(round(float(c["amount"]))) != int(round(float(offer_amount))):
                return False
            offer_cur = price.get("currency") or offer.get("currency") or scope.get("currency")
            if c.get("currency") and offer_cur and c["currency"] != offer_cur:
                return False
            offer_grade = offer.get("grade") if offer.get("grade") is not None else scope.get("grade")
            if c.get("grade") is not None and offer_grade is not None and int(c["grade"]) != int(offer_grade):
                return False
            offer_market = offer.get("market") or scope.get("market")
            if c.get("market") and offer_market and str(c["market"]).upper() != str(offer_market).upper():
                return False
            offer_year = offer.get("academic_year") or scope.get("academic_year")
            if c.get("academic_year") and offer_year and str(c["academic_year"]).replace("-", "/") != str(offer_year).replace("-", "/"):
                return False
            if c.get("period"):
                p_claim = str(c["period"]).casefold()
                if _NON_ANNUAL_PERIOD_HINT.search(p_claim):
                    return False
                offer_unit = str(price.get("unit_label") or "год").casefold()
                if "месяц" in p_claim and "месяц" not in offer_unit:
                    return False
            if c.get("tariff"):
                c_name = str(c["tariff"]).casefold()
                o_name = str(offer.get("name") or scope.get("tariff") or "").casefold()
                t_claim = {s for s in _TARIFF_NAMES if s in c_name}
                t_offer = {s for s in _TARIFF_NAMES if s in o_name}
                if t_claim and t_offer and not (t_claim & t_offer):
                    return False
                if ("весь год" in c_name or "по август" in c_name) != ("весь год" in o_name or "по август" in o_name):
                    if "весь год" in c_name or "по август" in c_name or "весь год" in o_name or "по август" in o_name:
                        return False
                if ("с гиа" in c_name or "без гиа" in c_name) and ("с гиа" in o_name or "без гиа" in o_name):
                    if ("с гиа" in c_name) != ("с гиа" in o_name):
                        return False
        elif c.get("amount") is not None:
            # An amount claim without a matching selected offer_id is rejected
            return False
        pid = c.get("promotion_id")
        if pid and pid not in promos_by_id:
            return False
        ppid = c.get("payment_plan_id")
        if ppid and ppid not in plans_by_id:
            return False
    return True


def validate_claims(text: str, selected: list[dict[str, Any]], *,
                    structured_claims: list[dict[str, Any]] | None = None,
                    promotions: list[dict[str, Any]] = (),
                    expired_promotions: list[dict[str, Any]] = (),
                    payment_plans: list[dict[str, Any]] = (),
                    customer_text: str = "") -> bool:
    """Check monetary, discount-percent, promocode, installment, grade/year and period claims."""
    if structured_claims is not None and not validate_structured_claims(
            structured_claims, selected, promotions=promotions, payment_plans=payment_plans):
        return False
    text = text or ""

    # 0. Check expired promocodes (WHITEFRIDAY, BIGSALE, or any passed expired_promotions)
    active_codes = {str(p.get("promocode") or "").upper() for p in (promotions or []) if p.get("promocode")}
    expired_codes = {str(p.get("promocode") or "").upper() for p in (expired_promotions or []) if p.get("promocode")}
    for m in _KNOWN_EXPIRED_PROMO_RE.finditer(text):
        code_norm = re.sub(r"[\s_-]+", "", m.group(0)).upper()
        if code_norm not in active_codes:
            sent = _sentence_segment(text, m.start(), m.end())
            if not _PROMO_NEGATION_RE.search(sent):
                return False
    for code in expired_codes:
        if code and code not in active_codes:
            for m in re.finditer(rf"\b{re.escape(code)}\b", text, re.I):
                sent = _sentence_segment(text, m.start(), m.end())
                if not _PROMO_NEGATION_RE.search(sent):
                    return False

    # 1. Check discount percentage claims (numeric 'Скидка 40%', 'скидка 20 процентов' and word 'скидка двадцать процентов')
    all_promos = list(promotions or []) + [
        item for item in (selected or [])
        if isinstance(item, dict) and (item.get("record_type") == "promotion" or "benefit" in item)
    ]
    for dm in _DISCOUNT_PERCENT_RE.finditer(text):
        window = text[max(0, dm.start() - 35):min(len(text), dm.end() + 35)]
        if _TAX_DEDUCTION_CONTEXT.search(window):
            continue
        raw_p = (dm.group("p1") or dm.group("p2") or "").replace(",", ".")
        try:
            pct = float(raw_p)
        except ValueError:
            return False
        if not any(
            (p.get("benefit") or {}).get("kind") == "percent"
            and isinstance((p.get("benefit") or {}).get("value"), (int, float))
            and float(p["benefit"]["value"]) == pct
            for p in all_promos
        ):
            return False

    for wdm in _WORD_DISCOUNT_PERCENT_RE.finditer(text):
        window = text[max(0, wdm.start() - 35):min(len(text), wdm.end() + 35)]
        if _TAX_DEDUCTION_CONTEXT.search(window):
            continue
        raw_w = wdm.group("w1") or wdm.group("w2") or ""
        pct = _parse_word_number_tokens(raw_w)
        if pct <= 0:
            continue
        if not any(
            (p.get("benefit") or {}).get("kind") == "percent"
            and isinstance((p.get("benefit") or {}).get("value"), (int, float))
            and float(p["benefit"]["value"]) == pct
            for p in all_promos
        ):
            return False

    # 2. Check installment / 'Рассрочка 0%' / zero-overpayment / fixed-term installment claims
    all_plans = list(payment_plans or []) + [
        item for item in (selected or [])
        if isinstance(item, dict) and (item.get("record_type") == "payment_plan" or item.get("allow_installment_0pct") is True)
    ]
    if _INSTALLMENT_CLAIM_RE.search(text):
        if not any(
            pp.get("allow_installment_0pct") is True
            or pp.get("advertised_rate_percent") == 0
            for pp in all_plans
        ):
            return False

    # 3. Collect numeric, scaled ('50 тыс. руб.' / '50 тысяч'), word ('пятьдесят тысяч рублей' / 'пятьдесят тысяч'), and bare price-context numbers
    money_claims = [(m, _claim_amount(m), _claim_currency(m)) for m in _MONEY.finditer(text)]
    covered = {m.span() for m, _, _ in money_claims}
    for match in _SCALED_MONEY.finditer(text):
        if any(not (match.end() <= a or match.start() >= b) for a, b in covered):
            continue
        try:
            base = float(match.group("num").replace(",", "."))
        except ValueError:
            continue
        scale = 1_000_000 if match.group("scale").lower().startswith(("млн", "миллион")) else 1_000
        cur = (match.group("cur") or "").strip()
        cur_l = cur.casefold()
        currency = (None if not cur
                    else "RUB" if cur == "₽" or cur.upper() == "RUB" or cur_l.startswith("руб")
                    else "USD" if cur == "$" or cur.upper() == "USD" or cur_l.startswith("доллар")
                    else "EUR" if cur == "€" or cur.upper() == "EUR" or cur_l.startswith("евро")
                    else "GBP" if cur == "£" or cur.upper() == "GBP" else None)
        money_claims.append((match, round(base * scale), currency))
        covered.add(match.span())
    for match in _WORD_MONEY.finditer(text):
        if any(not (match.end() <= a or match.start() >= b) for a, b in covered):
            continue
        amt, cur = _parse_word_money(match)
        if amt is not None:
            money_claims.append((match, amt, cur))
            covered.add(match.span())
    for match in _BARE_PRICE_NUMBER.finditer(text):
        num_span = match.span("num")
        if any(not (num_span[1] <= a or num_span[0] >= b) for a, b in covered):
            continue
        digits = re.sub(r"[^\d]", "", match.group("num") or "")
        if not digits:
            continue
        amt = int(digits)
        if 1990 <= amt <= 2035:
            continue
        money_claims.append((match, amt, None))
        covered.add(num_span)

    budget_amounts = set()
    for source in re.split(r'[.!?;\n]', customer_text):
        if not _CUSTOMER_BUDGET_CONTEXT.search(source):
            continue
        for m in re.finditer(r'(?<!\d)(?:(\d+)\s*тысяч\w*|тысяч\w*\s+(?:на\s+)?(\d+))\b', source, re.I):
            budget_amounts.add(int(m[1] or m[2]) * 1000)
        budget_amounts.update(_claim_amount(m) for m in _MONEY.finditer(source))
    for match, amount, currency in money_claims:
        if amount is None:
            continue
        sentence = _sentence_segment(text, match.start(), match.end())
        if (amount in budget_amounts and currency in (None, 'RUB')
                and _CUSTOMER_BUDGET_CONTEXT.search(sentence)
                and not re.search(r'цен[ауы]|стоимост|стоит|обойд|скидк|тариф|оплат|составит', sentence, re.I)
                and len(list(_MONEY.finditer(sentence))) + len(list(_SCALED_MONEY.finditer(sentence))) <= 1):
            continue
        if _NON_ANNUAL_PERIOD_HINT.search(text[max(0, match.start() - 25):match.end() + 25]):
            return False
        clause_tariffs = _clause_tariffs(text, match.start(), match.end())
        clause_seg = _clause_segment(text, match.start(), match.end())
        sent_seg = _sentence_segment(text, match.start(), match.end())
        clause_grades = _extract_grades(clause_seg) or _extract_grades(sent_seg)
        clause_years = _extract_years(clause_seg) or _extract_years(sent_seg)
        clause_markets = _extract_markets(clause_seg) or _extract_markets(sent_seg)
        ok = False
        for item in selected:
            scope = item.get("scope") or {}
            price = item.get("price", {})
            offer_amount = price.get("amount")
            if isinstance(offer_amount, bool) or not isinstance(offer_amount, (int, float)):
                continue
            if int(round(offer_amount)) != amount:
                continue
            offer_currency = price.get("currency") or item.get("currency") or scope.get("currency")
            if currency is not None and currency != offer_currency:
                continue
            item_name = str(item.get("name") or scope.get("tariff") or "").casefold()
            item_stems = {stem for stem in _TARIFF_NAMES if stem in item_name}
            if clause_tariffs and item_stems and not (clause_tariffs & item_stems):
                continue
            item_grade = item.get("grade") if item.get("grade") is not None else scope.get("grade")
            item_grades = set(item.get("grades") or ([int(item_grade)] if item_grade is not None else []))
            if clause_grades and item_grades and not (clause_grades & item_grades):
                continue
            item_year = item.get("academic_year") or scope.get("academic_year")
            if clause_years and item_year and str(item_year).replace("-", "/") not in clause_years:
                continue
            item_market = item.get("market") or scope.get("market")
            if clause_markets and item_market and str(item_market).upper() not in clause_markets:
                continue
            # Mandatory condition check: 'Заочный' requires mentioning Moscow registration
            cond_key = str(item.get("condition_key") or (item.get("eligibility") or {}).get("conditions_key") or "")
            if ("zaochn" in item_name or "заочн" in item_name or "moscow" in cond_key):
                if not re.search(r"моск\w*|регистрац\w*", text, re.I):
                    continue
            ok = True
            break
        if not ok:
            return False
    return True
