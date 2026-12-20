import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.commercial.catalog import (CatalogError, DEFAULT_CATALOG, load_catalog,
                                    lookup_commercial_context, select_offers,
                                    select_public_prices, validate_catalog,
                                    validate_claims)
from scripts.update_commercial_catalog import install


LAB_DIAGNOSTIC_CATALOG = (Path(__file__).resolve().parents[1] / "EdPalm_RAG_Lab" /
                          "EdPalm_RAG_Lab" / "edpalm_rag_v1" / "edpalm_rag_v1" /
                          "commercial_data.json")


def sample():
    return load_catalog(LAB_DIAGNOSTIC_CATALOG)


def test_diagnostic_snapshot_has_eight_nonquotable_observations_and_no_offers():
    data = sample()
    assert len(data["observations"]) == 8
    assert not data["offers"]
    assert data["runtime_configuration"]["price_publication_enabled"] is False
    assert select_offers(data, {"grade": 9}, now="2026-11-30T00:00:00Z") == []
    assert not validate_claims("Цена 125000 RUB за год", [])


def test_rejects_quoteable_observation_even_if_otherwise_valid():
    data = sample()
    data["observations"][0]["quote_eligible"] = True
    with pytest.raises(CatalogError, match="observations"):
        validate_catalog(data)


def test_active_offer_only_projects_if_all_freshness_and_scope_checks_pass(monkeypatch):
    # This synthetic minimal row isolates runtime applicability; full-record
    # schema constraints are independently exercised by the candidate loader.
    import app.commercial.catalog as catalog_module
    monkeypatch.setattr(catalog_module, "validate_catalog", lambda value: value)
    data = sample()
    offer = {"id": "test", "status": "active", "quote_eligible": True,
             "source": {"source_id": "approved", "url": "https://example.invalid"},
             "verification": {"status": "verified", "conditions_confirmed": True, "open_questions": []},
             "validity": {"verified_at": "2026-11-30T00:00:00Z", "revalidate_after": "2026-12-01T00:00:00Z", "expires_at": None},
             "scope": {"market": "RU", "currency": "RUB", "grade": 7, "academic_year": "2026/2027", "tariff": "approved", "contract_type": "platform_access",
                       "duration": {"confirmed": True}, "attestation": "included", "GIA": {"confirmed": True}, "services": {"complete": True}},
             "eligibility": {"confirmed": True}, "price": {"amount": 10, "qualifier": "exact", "unit_label": "year"}}
    data["offers"] = [offer]
    data["runtime_configuration"].update(price_publication_enabled=True, approved_price_source_ids=["approved"], freshness_max_age_hours=24)
    request = {"market": "RU", "currency": "RUB", "grade": 7, "academic_year": "2026/2027", "tariff": "approved", "contract_type": "platform_access"}
    picked = select_offers(data, request, now="2026-11-30T12:00:00Z")
    assert len(picked) == 1 and picked[0]["price"]["amount"] == 10
    assert validate_claims("Цена 10 RUB в год", picked)
    assert not validate_claims("Цена 11 RUB в год", picked)
    assert select_offers(data, {**request, "grade": 8}, now="2026-11-30T12:00:00Z") == []
    assert select_offers(data, request, now="2026-12-02T00:00:00Z") == []


def test_invalid_candidate_leaves_last_good_catalog_untouched(tmp_path):
    old = DEFAULT_CATALOG.read_bytes()
    existing = tmp_path / "catalog.json"
    existing.write_bytes(old)
    bad = tmp_path / "bad.json"
    bad.write_text('{"schema_version":"wrong"}', encoding="utf-8")
    with pytest.raises(CatalogError):
        install(bad, existing, note="attempt invalid", now=datetime.now(timezone.utc))
    assert existing.read_bytes() == old
    assert not (tmp_path / "commercial_catalog_history" / "changes.jsonl").exists()


def test_valid_manual_install_snapshots_prior_and_logs_change(tmp_path):
    existing = tmp_path / "catalog.json"
    prior = DEFAULT_CATALOG.read_bytes()
    existing.write_bytes(prior)
    candidate = tmp_path / "candidate.json"
    data = json.loads(prior)
    candidate.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    digest = install(candidate, existing, note="reviewed diagnostic snapshot", now=datetime(2026, 11, 30, tzinfo=timezone.utc))
    assert len(digest) == 64
    validate_catalog(json.loads(existing.read_text(encoding="utf-8")))
    history = tmp_path / "commercial_catalog_history"
    assert list(history.glob("*.json"))
    change = json.loads((history / "changes.jsonl").read_text(encoding="utf-8"))
    assert change["note"] == "reviewed diagnostic snapshot"


def test_published_working_catalog_exposes_verified_public_prices_with_conditions():
    working = load_catalog(DEFAULT_CATALOG, allow_synthetic_fixture=False)
    assert working["runtime_configuration"]["price_publication_enabled"] is False
    assert working["runtime_configuration"]["public_price_publication_enabled"] is True
    assert working["offers"] == []
    assert len(working["public_prices"]) == 102
    quotable = [r for r in working["public_prices"] if r.get("quote_eligible") is True]
    blocked = [r for r in working["public_prices"] if r.get("quote_eligible") is False]
    assert len(quotable) == 82 and len(blocked) == 20
    now_iso = quotable[0]["validity"]["verified_at"]
    ctx_g5 = lookup_commercial_context(
        working, {"grade": 5, "market": "RU", "academic_year": "2026/2027"}, now=now_iso
    )
    assert ctx_g5["offers"] == []
    by_name = {p["name"]: p for p in ctx_g5["public_prices"]}
    assert by_name["Базовый"]["price"]["amount"] == 19500
    assert by_name["Базовый весь год"]["price"]["amount"] == 22500
    assert by_name["Классный"]["price"]["amount"] == 80000
    assert by_name["Заочный"]["price"]["amount"] == 4500
    assert by_name["Заочный"]["condition_key"] == "public_ru_moscow_registration"
    assert any("московск" in c.lower() and "регистрац" in c.lower() for c in by_name["Заочный"]["conditions"])
    assert by_name["Персональный"]["price"]["amount"] == 250000
    assert len(ctx_g5["expired_promotions"]) >= 1

    # Fixture catalog validates against full schema and is blocked when allow_synthetic_fixture=False
    fixture_path = Path(__file__).resolve().parents[1] / "knowledge" / "commercial" / "test_fixture_catalog.json"
    fix = load_catalog(fixture_path, allow_synthetic_fixture=True)
    assert len(fix["offers"]) == 4
    with pytest.raises(CatalogError, match="synthetic"):
        load_catalog(fixture_path, allow_synthetic_fixture=False)
