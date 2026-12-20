"""Parse public HTML and JSON-encoded Next Flight data without executing JavaScript.

Everything returned here is evidence for review, never a payable offer. Flight
references, absent years and dollar currency symbols are deliberately not inferred.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import hashlib
import json
import re

from scripts.import_school_catalog import DOMParser, parse_cards


def walk_json(value, path="$"):
    yield path, value
    if isinstance(value, dict):
        for key, child in value.items():
            yield from walk_json(child, f"{path}[{json.dumps(key, ensure_ascii=False)}]")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk_json(child, f"{path}[{index}]")


def flight_records(html: str) -> list[tuple[str, object]]:
    """Decode only push([1, JSON-string]) chunks and JSON Flight rows.

    Chunks can split a row in the middle of a string. Joining them first is
    essential; eval, JS execution and regex extraction of object bodies are unsafe.
    """
    chunks = []
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\bself\.__next_f\.push\(\s*", html):
        try:
            chunk, _ = decoder.raw_decode(html, match.end())
        except ValueError:
            continue
        if (isinstance(chunk, list) and len(chunk) == 2 and chunk[0] == 1
                and isinstance(chunk[1], str)):
            chunks.append(chunk[1])
    payload = "".join(chunks)
    rows = []
    for match in re.finditer(r"(?:^|\n)([0-9a-f]+):(?=[\[{])", payload):
        try:
            value, _ = decoder.raw_decode(payload, match.end())
        except ValueError:
            continue
        rows.append((f"next_f:{match[1]}", value))
    return rows


def source_ref(source: dict, locator: str) -> dict:
    return {key: source[key] for key in ("source_id", "url", "captured_at", "content_hash")} | {"locator": locator}


def parse_pay_catalog(text: str, source: dict) -> list[dict]:
    """Read explicit yearPrices only; never fall back to priceRub/config.js."""
    data = json.loads(text)
    if data.get("success") is not True or data.get("currency") != "RUB" or not isinstance(data.get("tariffs"), list):
        raise ValueError("payment catalog is not a successful RUB tariff response")
    result = []
    for index, tariff in enumerate(data["tariffs"]):
        grade = tariff.get("gradeNum")
        if (type(grade) is not int or not 1 <= grade <= 11
                or tariff.get("currency") != "RUB" or not isinstance(tariff.get("name"), str)
                or not isinstance(tariff.get("yearPrices"), dict)):
            continue
        for year, amount in tariff["yearPrices"].items():
            if not re.fullmatch(r"\d{4}/\d{4}", year) or not _number(amount):
                continue
            result.append({"market": "RU", "currency": "RUB", "grade": grade,
                           "name": tariff["name"], "academic_year": year, "amount": amount,
                           "status": "observation_only", "quote_eligible": False,
                           "source": source_ref(source, f'$.tariffs[{index}].yearPrices["{year}"]'),
                           "verification_gaps": ["cross_source_match", "contract_scope"],
                           "evidence": {"tariff_id": tariff.get("id"), "giaVariant": tariff.get("giaVariant")}})
    return result


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def parse_ru_cards(html: str, source: dict) -> list[dict]:
    result, seen = [], set()
    for row_id, row in flight_records(html):
        for path, obj in walk_json(row):
            if not (isinstance(obj, dict) and isinstance(obj.get("byClass"), dict)
                    and isinstance(obj.get("title"), str) and isinstance(obj.get("key"), str)):
                continue
            if obj.get("enabled") is not True:
                continue
            values = [(int(g), amount, "byClass", obj["title"], obj.get("tagline"))
                      for g, amount in obj["byClass"].items()
                      if str(g).isdigit() and 1 <= int(g) <= 11 and _number(amount)]
            grades = obj.get("grades")
            if isinstance(grades, list):
                for grade in grades:
                    if not isinstance(grade, int) or isinstance(grade, bool) or not 1 <= grade <= 11:
                        continue
                    if _number(obj.get("flatPrice")):
                        values.append((grade, obj["flatPrice"], "flatPrice", obj["title"], obj.get("tagline")))
                    # The site explicitly supplies the GIA variant and its price;
                    # this does not prove the contractual scope of GIA services.
                    if grade in (9, 11) and _number(obj.get("giaPrice")) and isinstance(obj.get("giaTitle"), str):
                        values.append((grade, obj["giaPrice"], "giaPrice", obj["giaTitle"], obj.get("giaTagline")))
            for grade, amount, field, title, tagline in values:
                identity = (obj["key"], grade, field, amount, title, tagline)
                if identity in seen:
                    continue
                seen.add(identity)
                result.append({"market": "RU", "grade": grade, "tariff_key": obj["key"],
                               "name": title, "amount": amount, "currency": "RUB",
                               "currency_basis": "Russian storefront; contract currency requires review",
                               "price_field": field, "qualifier": None,
                               "academic_year": None, "description": tagline,
                               "status": "observation_only", "quote_eligible": False,
                               "evidence": {"raw_tariff": deepcopy(obj)},
                               "source": source_ref(source, f"{row_id}:{path}.{field}"),
                               "verification_gaps": ["selected_academic_year", "price_qualifier_and_period",
                                   "confirmed_duration", "complete_services", "GIA_scope", "contract_and_provider",
                                   "price_kind_and_eligibility", "validity_and_revalidation"]})
    return result


TERM_PATTERNS = {
    "promotion": re.compile(r"скидк|промокод|discount|promo(?:code)?|акци[яию]", re.I),
    "payment_plan": re.compile(r"рассроч|плат[её]ж|оплат.{0,15}част|installment|no.overpayment|переплат", re.I),
    "matcapital": re.compile(r"материнск.{0,15}капитал|маткапитал", re.I),
}


def _term(kind: str, quote: str, source: dict, locator: str, raw: dict | None = None) -> dict:
    raw = raw or {}
    percents = re.findall(r"(?:до\s*)?\d+(?:[.,]\d+)?\s*%", quote)
    codes = re.findall(r"промокод\w*\s+[«\"']?([A-Z][A-Z0-9_-]{2,40})", quote)
    starts, ends = raw.get("startsAt"), raw.get("endsAt")
    temporal = "unknown"
    if ends:
        try:
            temporal = "expired" if datetime.fromisoformat(ends.replace("Z", "+00:00")) <= datetime.fromisoformat(source["captured_at"].replace("Z", "+00:00")) else "unverified_window"
        except (ValueError, TypeError):
            pass
    return {"record_type": kind, "status": "observation_only", "quote_eligible": False,
            "quote": quote, "advertised_percent_texts": percents, "promocodes_observed": codes,
            "starts_at_observed": starts, "expires_at_observed": ends, "temporal_status": temporal,
            "eligible_offer_ids": [], "eligibility_confirmed": False,
            "provider_name": None, "schedule": [], "total_payable": None,
            "stacking_confirmed": False, "source": source_ref(source, locator),
            "structured_source": raw,
            "verification_gaps": ["eligible_offer_and_academic_year", "eligibility_and_country",
                                   "source_approval", "validity_and_revalidation"] +
                (["discount_stacking_and_benefit"] if kind == "promotion" else
                 ["provider_and_agreement", "initial_payment_and_full_schedule", "total_and_mandatory_costs"])}


def parse_terms(html: str, source: dict) -> list[dict]:
    """Capture compact DOM quotes and CMS promotion objects, with explicit gaps."""
    result, seen = [], set()
    parser = DOMParser()
    parser.feed(html)
    for index, node in enumerate(parser.root.walk()):
        if node.tag not in ("p", "li", "h2", "h3", "h4", "div", "span"):
            continue
        text = node.text()
        if not 8 <= len(text) <= 1400:
            continue
        for kind, pattern in TERM_PATTERNS.items():
            if not pattern.search(text):
                continue
            # Keep the smallest meaningful block, not all its enclosing copies.
            if any(pattern.search(child.text()) and len(child.text()) >= 8
                   for child in node.children if hasattr(child, "tag")):
                continue
            key = (kind, text)
            if key not in seen:
                seen.add(key)
                locator = "#" + node.attrs["id"] if node.attrs.get("id") else f"dom:{node.tag}[{index}]"
                result.append(_term(kind, text, source, locator))
    for row_id, row in flight_records(html):
        for path, obj in walk_json(row):
            if not (isinstance(obj, dict) and isinstance(obj.get("heading"), str)
                    and any(k in obj for k in ("startsAt", "endsAt", "placement"))):
                continue
            quote = " ".join(str(obj[k]) for k in ("heading", "body", "leadAccent", "leadText", "sideText") if obj.get(k))
            key = ("promotion", json.dumps(obj, ensure_ascii=False, sort_keys=True))
            if key not in seen:
                seen.add(key)
                result.append(_term("promotion", quote, source, f"{row_id}:{path}", deepcopy(obj)))
    return result


def intl_cards(html: str, source: dict) -> list[dict]:
    return [{**card, "market": "INTL", "currency": None, "currency_symbol": "$",
             "academic_year": None, "status": "observation_only", "quote_eligible": False,
             "source": source_ref(source, "#" + card["evidence"]["card_id"]),
             "verification_gaps": ["currency_iso", "selected_academic_year", "confirmed_duration",
                 "complete_services", "GIA_scope", "contract_and_provider", "price_kind_and_eligibility",
                 "validity_and_revalidation"]} for card in parse_cards(html)]


def as_observation(card: dict, template: dict) -> dict:
    """Use the existing diagnostic schema; leave every unsupported scope unknown."""
    source = card["source"]
    token = json.dumps([source["source_id"], source["locator"], card["grade"], card["name"],
                        card["amount"], card.get("access_until_month")], ensure_ascii=False)
    scope = deepcopy(template["scope"])
    scope.update(market=card["market"], currency=card["currency"], grade=card["grade"],
                 academic_year=card.get("academic_year"), tariff=card["name"], attestation="unknown",
                 contract_type=None, provider_name=None, provider_identifier=None)
    scope["duration"] = {key: (False if key == "confirmed" else None) for key in scope["duration"]}
    scope["GIA"] = {key: (False if key == "confirmed" else None) for key in scope["GIA"]}
    scope["services"] = {"included": card.get("services", []), "excluded": [], "complete": False}
    return {"observation_id": "PUBLIC-" + hashlib.sha256(token.encode()).hexdigest()[:20],
            "source_id": source["source_id"], "checked_at": source["captured_at"][:10],
            "amount_displayed": card["amount"], "scope": scope, "source": source,
            "status": "observation_only", "quote_eligible": False,
            "price_qualifier": card.get("qualifier"), "verification_gaps": card["verification_gaps"],
            "parsed_card": card}
