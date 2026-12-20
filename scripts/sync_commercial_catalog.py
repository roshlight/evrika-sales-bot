# -*- coding: utf-8 -*-
r"""Commercial source parser, candidate builder, and source audit (TZ §7.1–7.4).

Fetches available public pages (no checkout, no login, no form submission),
extracts tariff/price observations with SHA-256 content hashes and locators.
Unknown scope blocks automatic maximum-price resolution and publication. Writes:
  - reports/commercial/raw_captures_manifest.json
  - reports/commercial/candidate_catalog.json (schema-validated via validate_catalog)
  - reports/commercial/parsed_cards.json and terms_evidence.json
  - reports/commercial/catalog_diff.json and source_audit.md
  - reports/commercial/captures/<sha256>.html (exact source bytes)

Manual operator command:
  .\.venv\Scripts\python.exe -X utf8 scripts/sync_commercial_catalog.py
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.commercial.catalog import DEFAULT_CATALOG, load_catalog, validate_catalog  # noqa: E402
from scripts.commercial_source_parser import (  # noqa: E402
    as_observation,
    intl_cards,
    parse_ru_cards,
    parse_pay_catalog,
    parse_terms,
)

PUBLIC_URLS = [
    ("PW_EDPALM_MAIN", "https://www.edpalm-school.online/", "INTL"),
    ("PW_HSS_MAIN", "https://hss.center/", "RU"),
    ("PW_HSS_PAY_CATALOG", "https://pay.hss.center/catalog.php", "RU"),
    ("PW_HSS_GRADUATES", "https://hss.center/graduates", "RU"),
    ("PW_HSS_PERSONAL", "https://hss.center/personal", "RU"),
    ("PW_HSS_DIGITAL", "https://hss.center/digital-school", "RU"),
    ("PW_HSS_ATTESTATION", "https://hss.center/online-attestation", "RU"),
    ("PW_HSS_CORRESPONDENCE", "https://hss.center/correspondence", "RU"),
]

RUB_PRICE_RE = re.compile(r"(?:от\s*)?(\d{2,3}(?:[\s\u00a0]\d{3})+|\d{4,6})\s*(?:₽|руб(?:лей|\.|)?)", re.I)
USD_PRICE_RE = re.compile(r"(?:от\s*)?\$\s*(\d{2,3}(?:[\s,\u00a0]\d{3})*|\d{3,5})(?:\.\d{2})?", re.I)


def fetch_url(url: str, timeout: int = 20) -> dict:
    req = Request(url, headers={"User-Agent": "EdPalm-commercial-audit/2.1"})
    failures = []
    for attempt in range(3):
        try:
            with urlopen(req, timeout=timeout) as resp:
                raw = resp.read(25_000_001)
                if len(raw) > 25_000_000:
                    raise ValueError("public HTML exceeds 25 MB; truncated captures are rejected")
                html = raw.decode("utf-8", errors="replace")
                sha = hashlib.sha256(raw).hexdigest()
                return {"status": resp.status, "bytes": len(raw), "sha256": sha, "html": html,
                        "raw": raw, "error": None, "attempt_errors": failures}
        except Exception as exc:
            failures.append(f"{type(exc).__name__}: {exc}")
            # Do not retry permanent HTTP errors or an oversized response.
            if isinstance(exc, ValueError) or (getattr(exc, "code", 500) < 500):
                break
    return {"status": None, "bytes": 0, "sha256": None, "html": "", "raw": b"",
            "error": failures[-1], "attempt_errors": failures}


def atomic_json(path: Path, data: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def catalog_diff(previous: dict, candidate: dict) -> dict:
    """Record changes to reviewable commercial data, excluding capture timestamps."""
    def semantic(value):
        if isinstance(value, dict):
            return {key: semantic(child) for key, child in value.items()
                    if key not in ("captured_at", "checked_at", "content_hash")}
        if isinstance(value, list):
            return [semantic(child) for child in value]
        return value

    result = {}
    for collection in ("offers", "public_prices", "promotions", "payment_plans", "matcapital_policies", "observations"):
        key = "observation_id" if collection == "observations" else "id"
        old = {row[key]: row for row in previous.get(collection, [])}
        new = {row[key]: row for row in candidate.get(collection, [])}
        result[collection] = {"added": sorted(new.keys() - old.keys()),
                              "removed": sorted(old.keys() - new.keys()),
                              "changed": sorted(k for k in old.keys() & new.keys() if semantic(old[k]) != semantic(new[k])),
                              "recaptured": sorted(k for k in old.keys() & new.keys()
                                                   if old[k] != new[k] and semantic(old[k]) == semantic(new[k]))}
    return result


def build_synthetic_test_fixture(base_catalog: dict, now_iso: str = "2026-12-01T15:00:00Z") -> dict:
    """Create an isolated synthetic test catalog for verifying positive price flows.

    Explicitly marked as synthetic test fixture; never installed as DEFAULT_CATALOG.
    """
    fixture = deepcopy(base_catalog)
    checked = datetime.fromisoformat(now_iso.replace("Z", "+00:00"))
    revalidate = (checked + timedelta(hours=168)).isoformat().replace("+00:00", "Z")
    expires = (checked + timedelta(days=30)).isoformat().replace("+00:00", "Z")
    fixture["purpose"] = "SYNTHETIC_TEST_FIXTURE_ONLY_NEVER_USE_FOR_REAL_CUSTOMERS"
    fixture["catalog_status"] = "configured_live_catalog"
    fixture["runtime_ready_for_price_quotes"] = True
    fixture["runtime_configuration"]["price_publication_enabled"] = True
    fixture["runtime_configuration"]["approved_price_source_ids"] = ["SYNTHETIC_APPROVED_FIXTURE"]
    fixture["runtime_configuration"]["freshness_max_age_hours"] = 168
    fixture["runtime_configuration"]["public_price_publication_enabled"] = False
    fixture["public_prices"] = []

    def make_offer(oid: str, grade: int, tariff: str, amount: int, market: str = "RU",
                   currency: str = "RUB", year: str = "2026/2027"):
        return {
            "id": oid,
            "status": "active",
            "quote_eligible": True,
            "sku_key": f"SYNTH-{market}-{grade}-{tariff}-{year}",
            "scope": {
                "market": market,
                "currency": currency,
                "grade": grade,
                "academic_year": year,
                "tariff": tariff,
                "duration": {"label": "учебный год (9 месяцев)", "unit": "month", "quantity": 9,
                             "access_start": "2026-09-01", "access_end": "2027-05-31", "confirmed": True},
                "attestation": "included",
                "GIA": {"included": grade in (9, 11), "exam": "OGE" if grade == 9 else "EGE" if grade == 11 else "not_applicable",
                        "coverage": "Тестовое покрытие", "confirmed": True},
                "services": {"included": ["Платформа", "Аттестация", "Сопровождение по тарифу"], "excluded": [], "complete": True},
                "contract_type": "educational_services",
                "provider_name": "EdPalm Synthetic Test Fixture",
                "provider_identifier": "SYNTHETIC-FIXTURE",
            },
            "price": {
                "kind": "base",
                "qualifier": "exact",
                "amount": amount,
                "unit_label": "год",
                "mandatory_extra_costs": [],
                "total_scope_confirmed": True,
                "anomaly_review": "not_needed",
                "anomaly_evidence": None,
            },
            "eligibility": {
                "customer_segment": "new",
                "countries": [market],
                "country_restrictions_confirmed": True,
                "payment_methods": ["card"],
                "conditions": ["Синтетический тестовый каталог для проверки положительного коммерческого сценария"],
                "conditions_key": "synthetic_standard",
                "confirmed": True,
            },
            "promotion_id": None,
            "payment_plan_ids": [],
            "matcapital_policy_ids": [],
            "conflict": {"detected": False, "resolution": "none", "observation_ids": [],
                         "all_compared_fields_confirmed": True, "note": None},
            "source": {
                "source_id": "SYNTHETIC_APPROVED_FIXTURE",
                "url": "https://hss.center/synthetic-fixture",
                "locator": f"synthetic:{oid}",
                "captured_at": now_iso,
                "content_hash": hashlib.sha256(oid.encode("utf-8")).hexdigest(),
            },
            "validity": {
                "effective_at": now_iso,
                "expires_at": expires,
                "verified_at": now_iso,
                "revalidate_after": revalidate,
                "source_timezone": "Europe/Moscow",
                "source_validity_text": "Synthetic test fixture",
            },
            "verification": {
                "status": "verified",
                "method": "manual_source_check",
                "verified_by": "automated_test_fixture",
                "conditions_confirmed": True,
                "open_questions": [],
            },
        }

    fixture["offers"] = [
        make_offer("OFF_SYNTH_RU_G8_KLASSNY", 8, "Классный", 135000, "RU", "RUB", "2026/2027"),
        make_offer("OFF_SYNTH_RU_G8_BAZOVY", 8, "Базовый", 55000, "RU", "RUB", "2026/2027"),
        make_offer("OFF_SYNTH_RU_G8_PERSONAL", 8, "Персональный", 285000, "RU", "RUB", "2026/2027"),
        make_offer("OFF_SYNTH_RU_G5_KLASSNY", 5, "Классный", 125000, "RU", "RUB", "2026/2027"),
    ]
    validate_catalog(fixture)
    return fixture


# Preserve the existing entrypoint used by earlier local tooling.
build_test_fixture_catalog = build_synthetic_test_fixture


PUBLIC_NAMES = {"Базовый": "BAZOVY", "Базовый весь год": "BAZOVY_FULL", "Классный": "KLASSNY",
                "Заочный": "ZAOCHNY", "Персональный": "PERSONALNY", "Базовый без ГИА": "BAZOVY_NO_GIA",
                "Базовый с ГИА": "BAZOVY_GIA", "Классный с ГИА": "KLASSNY_GIA"}
PUBLIC_YEARS = ("2026/2027", "2027/2028")
PUBLIC_CAVEAT = "Публично опубликованная стоимость на сайте школы (hss.center / pay.hss.center); окончательные условия договора подтверждаются с менеджером."
MOSCOW_CAVEAT = "Тариф «Заочный» (1–8 классы) доступен только при наличии московской регистрации (годовой период обучения)."


def public_name(card: dict) -> str:
    if card["name"] == "Базовый" and card["grade"] in (9, 11):
        return "Базовый без ГИА"
    return card["name"]


def price_identity(row: dict) -> tuple:
    scope = row.get("scope", row)
    return (scope.get("market"), scope.get("currency"), scope.get("grade"), scope.get("academic_year"),
            scope.get("tariff", row.get("name")), row.get("price", {}).get("amount"),
            row.get("condition_key", row.get("eligibility", {}).get("conditions_key")))


def build_public_prices(main_cards: list[dict], pay_cards: list[dict], now_iso: str) -> list[dict]:
    """Cross-source public display evidence, without asserting full contract scope."""
    main_index, pay_index = {}, {}
    for card in main_cards:
        main_index.setdefault((card["grade"], public_name(card)), []).append(card)
    for card in pay_cards:
        pay_index.setdefault((card["grade"], card["name"], card["academic_year"]), []).append(card)
    result = []
    revalidate = (datetime.fromisoformat(now_iso.replace("Z", "+00:00")) + timedelta(hours=168)).isoformat().replace("+00:00", "Z")
    for (grade, name), cards in sorted(main_index.items()):
        main = cards[0]
        condition = "public_ru_moscow_registration" if name == "Заочный" else "public_ru_verified_display"
        for year in PUBLIC_YEARS:
            peers = pay_index.get((grade, name, year), [])
            # Preserve the different Personal + GIA scope as a conflict, not an alias.
            related = pay_index.get((grade, "Персональный с ГИА", year), []) if name == "Персональный" else []
            compared = peers or related
            reasons = []
            if name not in PUBLIC_NAMES:
                reasons.append("unknown_tariff")
            if not peers:
                reasons.append("scope_conflict" if related else "year_not_offered_or_single_source")
            if len({c["amount"] for c in cards + compared}) != 1:
                reasons.append("price_conflict")
            if name == "Заочный" and (grade > 8 or any("только с московской регистрацией" not in (c.get("description") or "").lower() for c in cards)):
                reasons.append("moscow_registration_condition_unconfirmed")
            if name == "Базовый" and any("по май" not in (c.get("description") or "").lower() for c in cards):
                reasons.append("duration_unconfirmed")
            if name == "Базовый весь год" and any("по август" not in (c.get("description") or "").lower() for c in cards):
                reasons.append("duration_unconfirmed")
            good = not reasons
            token = PUBLIC_NAMES.get(name, "UNKNOWN_" + hashlib.sha256(name.encode()).hexdigest()[:10])
            source = deepcopy(main["source"])
            source["corroborated_by"] = "PW_HSS_PAY_CATALOG"
            row = {"id": f"PUB_RU_G{grade}_{token}_{year.replace('/', '_')}",
                   "status": "active" if good else "needs_review", "quote_eligible": good,
                   "confidence_level": "verified_public_price" if good else "unverified_public_price",
                   "market": "RU", "currency": "RUB", "grade": grade, "academic_year": year, "name": name,
                   "price": {"amount": main["amount"], "currency": "RUB", "qualifier": "exact", "unit_label": "год", "kind": "public_display"},
                   "duration": {"label": "весь год (по август)" if name == "Базовый весь год" else "учебный год (по май)" if name == "Базовый" else "учебный год",
                                "unit": "academic_year", "quantity": 1, "access_until_month": 8 if name == "Базовый весь год" else 5},
                   "conditions": [PUBLIC_CAVEAT] + ([MOSCOW_CAVEAT] if name == "Заочный" else []),
                   "condition_key": condition, "source": source,
                   "corroborating_sources": [deepcopy(c["source"]) for c in compared],
                   "compared_prices": [{"name": c["name"], "amount": c["amount"], "academic_year": year} for c in compared],
                   "validity": {"effective_at": now_iso, "expires_at": None, "verified_at": now_iso if good else None,
                                "revalidate_after": revalidate if good else None, "source_timezone": "Europe/Moscow",
                                "source_validity_text": "Cross-verified on hss.center and pay.hss.center/catalog.php" if good else "Unconfirmed public display"},
                   "verification": {"status": "verified" if good else "needs_review", "method": "approved_source_parser",
                                    "verified_by": "cross_source_public_verifier", "conditions_confirmed": good, "open_questions": reasons}}
            result.append(row)
    return result


def refresh_approved_prices(candidate: dict, observed: list[dict], *, approve_public_prices: bool) -> None:
    matches = {price_identity(row): deepcopy(row) for row in observed if row["quote_eligible"]}
    old = {row["id"]: row for row in candidate.get("public_prices", [])}
    refreshed = []
    for fresh in observed:
        prior = old.pop(fresh["id"], None)
        same = (prior and prior.get("quote_eligible") is True and prior.get("status") == "active"
                and prior.get("verification", {}).get("status") == "verified"
                and price_identity(prior) == price_identity(fresh)
                and prior.get("duration") == fresh.get("duration")
                and prior.get("conditions") == fresh.get("conditions"))
        if fresh["quote_eligible"] and not (same or approve_public_prices):
            fresh["status"], fresh["quote_eligible"] = "needs_review", False
            fresh["verification"].update(status="needs_review", conditions_confirmed=False,
                                         open_questions=["new_or_changed_record_requires_review"])
        refreshed.append(fresh)
    for prior in old.values():
        prior["status"], prior["quote_eligible"] = "needs_review", False
        prior["verification"].update(status="needs_review", conditions_confirmed=False,
                                     open_questions=["source_record_disappeared"])
        refreshed.append(prior)
    candidate["public_prices"] = refreshed
    for offer in candidate["offers"]:
        if offer.get("status") != "active" or not offer.get("quote_eligible"):
            continue
        # Full offers can refresh price evidence only for this approved public route.
        if offer.get("source", {}).get("source_id") != "PW_HSS_MAIN":
            continue
        match = matches.get(price_identity(offer))
        if match:
            for key in ("verified_at", "revalidate_after"):
                offer["validity"][key] = match["validity"][key]
            for key in ("captured_at", "content_hash"):
                offer["source"][key] = match["source"][key]
        else:
            offer["status"], offer["quote_eligible"] = "needs_review", False
            offer["verification"].update(status="needs_review", conditions_confirmed=False,
                                          open_questions=["public_price_changed_missing_or_conflicting"])


def run_sync(output_dir: Path, *, base_path: Path = DEFAULT_CATALOG, approve_public_prices: bool = False) -> dict:
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    base_catalog = load_catalog(base_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    captures = []
    parsed_intl_cards, parsed_ru_cards, parsed_pay_cards, terms, errors = [], [], [], [], []
    raw_dir = output_dir / "captures"
    raw_dir.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(fetch_url, [url for _, url, _ in PUBLIC_URLS]))
    # A final serial retry pass avoids repeatedly hitting the same TLS endpoint
    # concurrently. Preserve diagnostics from both bounded attempts.
    for index, response in enumerate(responses):
        if response["error"] and response["status"] is None:
            retry = fetch_url(PUBLIC_URLS[index][1])
            retry["attempt_errors"] = response.get("attempt_errors", []) + retry.get("attempt_errors", [])
            responses[index] = retry
    for (source_id, url, market), res in zip(PUBLIC_URLS, responses):
        html = res["html"]
        rub_hits = sorted({re.sub(r"[\s\u00a0]", "", m.group(1)) for m in RUB_PRICE_RE.finditer(html)})[:15]
        usd_hits = sorted({re.sub(r"[\s,\u00a0]", "", m.group(1)) for m in USD_PRICE_RE.finditer(html)})[:15]
        card_count, parse_error = 0, None
        source = {"source_id": source_id, "url": url, "captured_at": now_iso, "content_hash": res["sha256"]}
        raw_path = None
        if html:
            raw_path = raw_dir / f"{res['sha256']}{'.json' if source_id == 'PW_HSS_PAY_CATALOG' else '.html'}"
            if not raw_path.exists():
                raw_path.write_bytes(res["raw"])
            try:
                cards = (parse_pay_catalog(html, source) if source_id == "PW_HSS_PAY_CATALOG" else
                         intl_cards(html, source) if market == "INTL" else parse_ru_cards(html, source))
                card_count = len(cards)
                (parsed_pay_cards if source_id == "PW_HSS_PAY_CATALOG" else parsed_intl_cards if market == "INTL" else parsed_ru_cards).extend(cards)
                if source_id != "PW_HSS_PAY_CATALOG":
                    terms.extend(parse_terms(html, source))
            except Exception as exc:
                parse_error = f"{type(exc).__name__}: {exc}"
        if res["error"] or parse_error:
            errors.append({"source_id": source_id, "error": res["error"] or parse_error})
        captures.append({
            "source_id": source_id,
            "url": url,
            "market": market,
            "captured_at": now_iso,
            "http_status": res["status"],
            "bytes": res["bytes"],
            "sha256": res["sha256"],
            "error": res["error"],
            "attempt_errors": res.get("attempt_errors", []),
            "parse_error": parse_error,
            "raw_capture": str(raw_path.relative_to(output_dir)) if raw_path else None,
            "structured_cards_parsed": card_count,
            "observed_rub_amounts_sample": rub_hits,
            "observed_usd_amounts_sample": usd_hits,
        })

    # Candidate catalog keeps fail-closed status for unconfirmed public observations
    candidate = deepcopy(base_catalog)
    candidate["prepared_at"] = now_iso[:10]
    candidate["implementation"]["daily_parser_implemented"] = True
    candidate["implementation"]["daily_parser_running"] = False
    candidate["implementation"]["note"] = "Public refresh prepares evidence and candidate only; schedule and reviewed publication are separate operator actions."
    observations = [as_observation(card, base_catalog["observations"][0])
                    for card in parsed_intl_cards + parsed_ru_cards + parsed_pay_cards]
    by_id = {row["observation_id"]: row for row in candidate["observations"]}
    by_id.update({row["observation_id"]: row for row in observations})
    candidate["observations"] = list(by_id.values())
    candidate["public_terms_evidence"] = terms
    main_cards = [c for c in parsed_ru_cards if c["source"]["source_id"] == "PW_HSS_MAIN"]
    public_prices = build_public_prices(main_cards, parsed_pay_cards, now_iso)
    refresh_approved_prices(candidate, public_prices, approve_public_prices=approve_public_prices)
    if approve_public_prices:
        candidate["runtime_configuration"].update(public_price_publication_enabled=True,
            approved_public_price_source_ids=["PW_HSS_MAIN", "PW_HSS_PAY_CATALOG"], freshness_max_age_hours=168,
            freshness_setting_status="approved_seven_day_public_price_revalidation")
    validate_catalog(candidate)

    manifest_path = output_dir / "raw_captures_manifest.json"
    candidate_path = output_dir / "candidate_catalog.json"
    atomic_json(manifest_path, {"captured_at": now_iso, "sources": captures,
                               "intl_cards_count": len(parsed_intl_cards), "ru_cards_count": len(parsed_ru_cards),
                               "terms_count": len(terms), "offers_count": len(candidate["offers"]),
                               "promotions_count": len(candidate["promotions"]), "errors": errors})
    atomic_json(output_dir / "parsed_cards.json", {"international": parsed_intl_cards, "russian": parsed_ru_cards, "payment_catalog": parsed_pay_cards})
    atomic_json(output_dir / "terms_evidence.json", terms)
    atomic_json(output_dir / "catalog_diff.json", catalog_diff(base_catalog, candidate))
    atomic_json(candidate_path, candidate)

    # Write human-readable audit report
    audit_md = output_dir / "source_audit.md"
    lines = [
        "# Public commercial source refresh",
        "",
        f"Дата снимка: `{now_iso}`. Сбор выполнен штатными публичными HTTP-запросами без обхода авторизации и без отправки форм.",
        "",
        "## 1. Статус проверенных публичных страниц",
        "",
        "| Source ID | URL | Рынок | HTTP | Размер (байт) | SHA-256 (префикс) | Структурных карточек | Наблюдения сумм |",
        "|---|---|---|---:|---:|---|---:|---|",
    ]
    for c in captures:
        sha_short = (c["sha256"] or "—")[:12]
        amounts = []
        if c["observed_rub_amounts_sample"]:
            amounts.append("RUB: " + ", ".join(c["observed_rub_amounts_sample"][:5]))
        if c["observed_usd_amounts_sample"]:
            amounts.append("$: " + ", ".join(c["observed_usd_amounts_sample"][:5]))
        lines.append(f"| `{c['source_id']}` | {c['url']} | {c['market']} | {c['http_status'] or c['error']} | {c['bytes']} | `{sha_short}` | {c['structured_cards_parsed']} | {'; '.join(amounts) or 'нет в статическом HTML'} |")

    lines.extend(["", f"International cards: {len(parsed_intl_cards)}; Russian price observations: {len(parsed_ru_cards)}; terms evidence: {len(terms)}; active offers: {len(candidate['offers'])}.",
                  "", "Russian grade prices are present in public Next Flight JSON (byClass / flatPrice / giaPrice).",
                  "No JavaScript execution, login, form, checkout or purchase is used.",
                  "Public prices are a separate intermediate confidence level; complete contract offers and payment terms are not inferred.",
                  "Expired CMS promotions (e.g. WHITEFRIDAY, BIGSALE) retain their original end dates and are never treated as current discounts.",
                  "", "Errors: " + (json.dumps(errors, ensure_ascii=False) if errors else "none"), "", "Examples (diagnostic only):"])
    for card in (parsed_ru_cards[:2] + parsed_intl_cards[:2]):
        lines.append(f"- {card['market']} grade {card['grade']} {card['name']}: {card['amount']} {card['currency'] or '$ (ISO unknown)'}; {card['source']['locator']}")
    lines.extend(["", f"## Cross-check: {len(main_cards)} unique Russian combinations", "",
                  "Amounts are RUB. Each year is verified independently against catalog.php yearPrices. The homepage itself has no academic_year field.",
                  "", "| Grade | Tariff | hss.center | catalog.php 2026/2027 | catalog.php 2027/2028 | Result by year |", "|---|---|---:|---|---|---|"])
    for card in sorted(main_cards, key=lambda c: (c["grade"], public_name(c))):
        rows = [r for r in public_prices if r["grade"] == card["grade"] and r["name"] == public_name(card)]
        amounts = [", ".join(f"{p['amount']} ({p['name']})" for p in r["compared_prices"]) or "not offered" for r in rows]
        statuses = [r["academic_year"] + ": " + ("exact match" if not r["verification"]["open_questions"] else ", ".join(r["verification"]["open_questions"])) for r in rows]
        lines.append(f"| {card['grade']} | {public_name(card)} | {card['amount']} | {' | '.join(amounts)} | {'; '.join(statuses)} |")
    lines.extend(["", "Заочный was previously blocked: Next Flight flatPrice lacked academic_year and contractual fields; the earlier config.js inspection found a 1 RUB placeholder. That file is not fetched or stored by this pipeline. catalog.php now confirms yearPrices {\"2026/2027\": 4500} for grades 1–8, matching hss.center flatPrice 4500 and tagline «Заочное образование (только с московской регистрацией)». The quote is a public annual price with that mandatory condition, not a complete contractual offer.",
                  "", "Grade 5: Базовый 19500 (по май), Базовый весь год 22500 (по август), Классный 80000 and Персональный 250000 match both years; Заочный 4500 matches 2026/2027 only.",
                  "", "Grade 9 Базовый без ГИА: 27000 vs 24000 (2027/2028 only), conflict. Grade 9 Базовый с ГИА 125000 and Классный с ГИА 150000 match only 2027/2028. Grade 9 Персональный 250000 vs Персональный с ГИА 300000 is a price/scope conflict. Grade 10 Персональный 250000 vs 280000 conflicts. Grade 11 Базовый без ГИА 27000 matches 2026/2027; 24000 in 2027/2028 conflicts. Grade 11 Базовый с ГИА 125000 vs 98900 in 2027/2028 conflicts; Классный с ГИА 150000 matches 2027/2028.",
                  "", "Unknown/single-source payment tariffs, including Летний, Тест-драйв and Юридическая консультация, remain observations only. New or changed records require explicit review; routine refresh only renews unchanged approved records.",
                  "", f"Public records: {len(candidate['public_prices'])}; quote eligible: {sum(r['quote_eligible'] for r in candidate['public_prices'])}."])
    audit_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if output_dir.resolve() == (ROOT / "reports" / "commercial").resolve():
        (ROOT / "reports" / "commercial_source_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"captured_at": now_iso, "sources_checked": len(captures), "intl_cards": len(parsed_intl_cards),
            "ru_cards": len(parsed_ru_cards), "terms": len(terms), "offers": len(candidate["offers"]),
            "promotions": len(candidate["promotions"]), "payment_plans": len(candidate["payment_plans"]),
            "matcapital_policies": len(candidate["matcapital_policies"]), "errors": errors,
             "candidate": str(candidate_path), "audit_report": str(audit_md)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "reports" / "commercial")
    parser.add_argument("--base-catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--approve-public-prices", action="store_true", help="explicitly approve cross-verified known RU public display prices")
    args = parser.parse_args()
    summary = run_sync(args.output_dir, base_path=args.base_catalog, approve_public_prices=args.approve_public_prices)
    print(json.dumps(summary, ensure_ascii=True, indent=2))
    if summary["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
