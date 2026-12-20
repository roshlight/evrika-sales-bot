"""Offline checks: synthetic DOM regressions and the audited public snapshot."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from app.knowledge.retriever import KnowledgeRetriever
from scripts.import_school_catalog import build_catalog, parse_cards, SOURCE_URL

ROOT = Path(__file__).resolve().parents[1]
CAPTURED = '2026-11-25T14:58:12.156412+00:00'


def tab(grade, key):
    return f'<div role="tab" id="tab-{key}" aria-controls="{key}"><span>{grade}</span></div>'


def panel(key, name='Тариф «Базовый»', price='$260 / год (по май) или $300 / год (по август)', description='Онлайн-аттестация с зачислением в школу', services='✅ Доступ на платформу ЭдПалм'):
    return (f'<div role="tabpanel" aria-labelledby="tab-{key}"><div id="{key}">'
            f'<div role="listitem" id="card-{key}"><div data-testid="richTextElement">{name}</div>'
            f'<div data-testid="richTextElement">{description}</div>'
            f'<div data-testid="richTextElement">{price}</div><p>{services}</p>'
            '</div></div></div>')


def catalog():
    return json.loads((ROOT / 'knowledge/product_catalog.json').read_text(encoding='utf-8'))


def write_catalog(tmp_path, records):
    path = tmp_path / 'catalog.json'
    path.write_text(json.dumps(records, ensure_ascii=False), encoding='utf-8')
    return path


def test_dom_mapping_uses_aria_not_panel_order():
    # Page order 11,10 differs from tab order 10,11 in the real source.
    html = tab(10, 'ten') + tab(11, 'eleven') + panel('eleven', price='$1600 / год') + panel('ten')
    cards = parse_cards(html)
    assert [(c['grade'], c['amount']) for c in cards] == [(11, 1600), (10, 260), (10, 300)]
    assert [c['access_until_month'] for c in cards] == [None, 5, 8]


def test_broken_panel_relationship_fails_closed():
    with pytest.raises(ValueError, match='does not control'):
        parse_cards(tab(7, 'seven') + panel('seven').replace('id="seven"', 'id="other"'))
    with pytest.raises(ValueError, match='No structurally verified'):
        parse_cards(panel('missing-tab'))


@pytest.mark.parametrize('price', ['$260 / месяц', 'от $260 / год или $500 / месяц', '$260 / год / месяц', '260 руб / год'])
def test_unrecognized_price_units_fail_closed(price):
    with pytest.raises(ValueError):
        parse_cards(tab(7, 'x') + panel('x', price=price))


def test_duplicate_price_conflict_remains_unknown():
    html = (tab(6, 'a') + tab(6, 'b') + panel('a', name='Тариф «Персональный»', price='$3000 / год')
            + panel('b', name='Тариф «Персональный»', price='$3500 / год'))
    records = build_catalog(html, CAPTURED, authorized=True)
    assert len(records) == 1
    r = records[0]
    assert r['price'] is None and r['price_qualifier'] is None
    assert r['price_status'] == 'conflicting_public_cards'
    assert {e['observed_price'] for e in r['evidence']} == {3000, 3500}
    assert r['description'] and r['approval_scope'] == 'user_authorized_public_website'


def test_from_qualifier_survives_duplicate_exact_wording():
    html = (tab(3, 'a') + tab(3, 'b') + panel('a', name='Тариф «Классный»', price='$920 / год')
            + panel('b', name='Тариф «Классный»', price='от&nbsp;$920 / год'))
    r = build_catalog(html, CAPTURED)[0]
    assert r['price'] == 920 and r['price_qualifier'] == 'from'
    assert r['qualifier_disagreement']
    assert r['approval_status'] == 'draft'


def test_split_mobile_variants_merge_with_desktop_prices():
    html = (tab(1, 'a') + panel('a', price='$150 / год (по май) или $200 / год (по август)')
            + tab(1, 'b') + panel('b', price='$150 / год', description='Онлайн-аттестация с зачислением в школу по май')
            + tab(1, 'c') + panel('c', name='Тариф «Базовый Весь год»', price='$200 / год', description='Онлайн-аттестация с зачислением в школу по август'))
    records = build_catalog(html, CAPTURED)
    assert [(r['access_until_month'], r['price'], len(r['evidence'])) for r in records] == [(5, 150, 2), (8, 200, 2)]


def test_inconsistent_descriptions_and_services_not_chosen_arbitrarily():
    html = (tab(5, 'a') + panel('a', description='Школа с наставниками', services='✅ Живой классный наставник')
            + tab(5, 'b') + panel('b', description='Маршрут с менеджером', services='✅ Персональный менеджер по образованию'))
    r = build_catalog(html, CAPTURED)[0]
    assert r['description'] is None and r['description_status'] == 'conflicting_public_cards'
    assert r['services'] == [] and r['services_status'] == 'intersection_only_due_to_conflict'


def test_public_snapshot_has_provenance_and_no_assumed_year():
    records = catalog()
    assert len(records) == 43 and len({r['id'] for r in records}) == 43
    assert sum(r['price'] is None for r in records) == 6
    for r in records:
        assert r['source_url'] == SOURCE_URL and r['retrieved_at'] == CAPTURED
        assert r['approval_status'] == 'approved'
        assert r['approval_scope'] == 'user_authorized_public_website'
        assert r['academic_year'] is None
        assert r['currency'] == 'USD' and r['payment_period'] == 'annual'
        assert len(r['source_sha256']) == 64 and r['evidence']
        assert all(e['tab_label'] == str(r['grades'][0]) and e['panel_id'] and e['card_id'] and e['price_quote'] for e in r['evidence'])
        assert not r.get('test_only')


@pytest.mark.parametrize('grade,may,aug', [(1,150,200),(2,220,260),(3,220,260),(4,220,260),(5,260,300),(6,260,300),(7,260,300),(8,320,360),(10,320,360)])
def test_audited_basic_prices(grade, may, aug):
    records = KnowledgeRetriever().search_school_knowledge('Сколько стоит Базовый?', grade=grade)['records']
    assert {(r['access_until_month'], r['price']) for r in records} == {(5, may), (8, aug)}


@pytest.mark.parametrize('grade,class_price,personal_price', [(1,920,3500),(2,920,3500),(3,920,3500),(4,920,3500),(5,1100,3500),(6,1100,3500),(7,1100,3500),(8,1200,3500),(9,1900,3500),(10,1200,3500),(11,1900,3500)])
def test_audited_class_and_personal_prices(grade, class_price, personal_price):
    retriever = KnowledgeRetriever()
    for name, expected in [('Классный', class_price), ('Персональный', personal_price)]:
        records = retriever.search_school_knowledge(name, grade=grade)['records']
        assert len(records) == 1 and records[0]['price'] == expected
        if grade == 3:
            assert records[0]['price_qualifier'] == 'from'


def test_all_six_audited_price_conflicts_preserve_both_observations():
    actual = {(r['grades'][0], r['tariff_family']): {e['observed_price'] for e in r['evidence']}
              for r in catalog() if r['price'] is None}
    assert actual == {(6, 'personal'): {3000,3500}, (8, 'personal'): {3000,3500},
                      (9, 'basic'): {1200,1600}, (11, 'basic'): {1200,1600},
                      (9, 'class'): {1800,1900}, (11, 'class'): {1800,1900}}


def test_audited_conflicting_services_preserve_evidence_only():
    record = next(r for r in catalog() if r['grades']==[5] and r['tariff_family']=='class')
    assert record['services'] == []
    assert record['services_status'] == 'intersection_only_due_to_conflict'
    observed = {s for e in record['evidence'] for s in e['observed_service_quotes']}
    assert 'Живой классный наставник' in observed
    assert 'Персональный менеджер по образованию' in observed


@pytest.mark.parametrize('query,grade,family,count', [
    ('Подскажите стоимость классного для ребенка', 7, 'class', 1),
    ('Сколько стоит персональное обучение?', 4, 'personal', 1),
    ('Что входит в базовый тариф?', 2, 'basic', 2),
    ('Классный для 8-го класса', None, 'class', 1),
    ('Какая цена базового в 10 классе по август?', None, 'basic', 1),
    ('Базовый весь год', 1, 'basic', 1),
    ('Базовый без ГИА', 9, 'basic', 1),
])
def test_russian_named_queries_narrow_grade(query, grade, family, count):
    result = KnowledgeRetriever().search_school_knowledge(query, grade=grade)
    assert result['verified_fact_found'] and len(result['records']) == count
    assert all(r['tariff_family'] == family for r in result['records'])


@pytest.mark.parametrize('query', ['цена', 'стоимость обучения', 'Сколько стоит онлайн-аттестация?', 'Проверка домашнего задания'])
def test_generic_and_service_queries_find_public_facts(query):
    assert KnowledgeRetriever().search_school_knowledge(query, grade=7)['verified_fact_found']


@pytest.mark.parametrize('query,kwargs', [
    ('несуществующийпродукт', {'grade':7}), ('тариф X', {'grade':7}),
    ('Классный', {'grade':7, 'academic_year':'2026/2027'}),
    ('Классный 2026/2027', {'grade':7}), ('Классный на 2027 год', {'grade':7}),
    ('цена', {'grade':12}),
])
def test_unknown_products_and_specific_years_have_no_facts(query, kwargs):
    result = KnowledgeRetriever().search_school_knowledge(query, **kwargs)
    assert not result['verified_fact_found'] and not result['verified_price_found']


@pytest.mark.parametrize('query,grade,price', [('Персональный',6,3500),('Персональный',8,3500),('Базовый с ГИА',9,1600),('Классный',11,1900)])
def test_conflict_lookup_uses_temporary_duplicate_price_policy(query, grade, price):
    result = KnowledgeRetriever().search_school_knowledge(query, grade=grade)
    assert result['verified_fact_found'] and result['verified_price_found']
    assert all(r['price'] == price and r['price_status'] == 'temporary_duplicate_max' for r in result['records'])
    assert all(r['price_resolution_warning'] and len(r['evidence']) >= 2 for r in result['records'])
    assert all(r['description'] or r['services'] for r in result['records'])


def test_public_conflict_without_usable_facts_is_not_verified(tmp_path):
    r = deepcopy(next(r for r in catalog() if r['price'] is None))
    r.update(description=None, services=[])
    retriever = KnowledgeRetriever(catalog_path=write_catalog(tmp_path, [r]))
    result=retriever.search_school_knowledge('цена', grade=r['grades'][0])
    assert result['verified_fact_found'] and result['verified_price_found']
    assert result['records'][0]['price']==max(e['observed_price'] for e in r['evidence'])


def test_fixture_and_draft_isolation_survives_public_catalog(tmp_path):
    fixture = deepcopy(catalog()[0])
    fixture['test_only'] = True
    draft = deepcopy(catalog()[1])
    draft['approval_status'] = 'draft'
    path = write_catalog(tmp_path, [fixture, draft])
    assert not KnowledgeRetriever(catalog_path=path).search_school_knowledge('цена', grade=1)['verified_fact_found']
    result = KnowledgeRetriever(catalog_path=path, allow_test_fixtures=True).search_school_knowledge('цена', grade=1)
    assert [r['id'] for r in result['records']] == [fixture['id']]
