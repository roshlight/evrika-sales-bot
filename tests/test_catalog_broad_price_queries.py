"""Offline regressions for the grade-9 live retrieval failure."""
import pytest

from app.knowledge.retriever import KnowledgeRetriever


@pytest.fixture
def retriever():
    instance = KnowledgeRetriever()
    yield instance
    instance.db.close()


@pytest.mark.parametrize('query', [
    'А сколько будет стоить каждое направление распишите пожалуйста',
    'распишите что вы знаете какие цены у вас есть вообще',
    'Все тарифы',
    'Что по стоимости',
    'Распишите тарифы пожалуйста',
    'Какие цены есть вообще',
    'Распишите цены',
])
def test_grade9_overview_keeps_known_prices_and_unknown_conflicts(retriever, query):
    result = retriever.search_school_knowledge(query, grade=9)
    records = result['records']
    assert len(records) == 4
    assert result['verified_fact_found'] and result['verified_price_found']
    assert all(r['grades'] == [9] and r['approval_status'] == 'approved' for r in records)
    assert {(r['tariff_family'], r['gia_variant'], r['price']) for r in records} == {
        ('basic', 'with_gia', 1600), ('basic', 'without_gia', 360),
        ('class', 'with_gia', 1900), ('personal', 'with_gia', 3500),
    }
    resolved = [r for r in records if r['price_status'] == 'temporary_duplicate_max']
    assert resolved and all(r['price_resolution_warning'] for r in resolved)
    assert 'temporary_duplicate_max' in result['instruction']
    assert 'quote that number' in result['instruction']


def test_broad_query_without_grade_does_not_expand_catalog(retriever):
    result = retriever.search_school_knowledge('А сколько будет стоить каждое направление распишите пожалуйста')
    assert result['records'] == []


def test_broad_query_without_grade_returns_available_grades_and_asks_for_class(retriever):
    result = retriever.search_school_knowledge('А сколько будет стоить каждое направление распишите пожалуйста')
    assert result['records'] == [] and result['verified_price_found'] is False
    assert 9 in result['available_grades'] and 1 in result['available_grades']
    assert 'Ask which class' in result['instruction']
    assert 'Do not claim that prices are unavailable' in result['instruction']


@pytest.mark.parametrize('query,expected', [
    ('думаем в девятый но не знаем какой тариф', {9}),
    ('Добрый вечер, думаем в девятый но не знаем какой именно тариф нам подходит', {9}),
    ('в девятом классе', {9}),
    ('9 класс', {9}),
    ('в 9-й класс', {9}),
    ('идём в десятый', {10}),
    ('хотим в 11 класс', {11}),
    ('ребёнок в девятом', {9}),
    ('в первый раз к вам обращаюсь', set()),
    ('второй ребёнок уже учится', set()),
])
def test_grade_numbers_reads_spelled_out_ordinals(query, expected):
    from app.knowledge.retriever import grade_numbers
    assert grade_numbers(query) == expected


@pytest.mark.parametrize('query', ['тарифы девятый класс', 'распишите цены для девятого класса'])
def test_spelled_out_grade_finds_grade9_prices_without_explicit_grade_param(retriever, query):
    result = retriever.search_school_knowledge(query)
    assert len(result['records']) == 4 and result['verified_price_found']
    assert {r['price'] for r in result['records']} == {1600, 360, 1900, 3500}


@pytest.mark.parametrize('query,family,count', [
    ('Распишите все цены на Базовый тариф', 'basic', 2),
    ('Какие цены есть вообще на Персональный?', 'personal', 1),
    ('Все тарифы Классный', 'class', 1),
])
def test_named_tariff_keeps_family_filter(retriever, query, family, count):
    records = retriever.search_school_knowledge(query, grade=9)['records']
    assert len(records) == count
    assert {r['tariff_family'] for r in records} == {family}


@pytest.mark.parametrize('query', ['Распишите цены на несуществующийпродукт', 'Все тарифы X'])
def test_unknown_product_does_not_turn_into_overview(retriever, query):
    assert retriever.search_school_knowledge(query, grade=9)['records'] == []


def test_service_query_still_filters_lexically(retriever):
    retriever.catalog = [
        {'name': 'Робототехника', 'grades': [9], 'service_type': 'robotics'},
        {'name': 'Рисование', 'grades': [9], 'service_type': 'drawing'},
    ]
    records = retriever.search_school_knowledge('Распишите цены на робототехнику', grade=9)['records']
    assert [r['service_type'] for r in records] == ['robotics']


@pytest.mark.parametrize('query,grade,price', [
    ('Базовый с ГИА',9,1600),
    ('Классный с ГИА',9,1900),
    ('Персональный',6,3500),
    ('Персональный',8,3500),
])
def test_conflicted_duplicate_group_uses_highest_numeric_price(retriever, query, grade, price):
    records=retriever.search_school_knowledge(query,grade=grade)['records']
    assert len(records)==1
    assert records[0]['price']==price and records[0]['price_status']=='temporary_duplicate_max'
    assert records[0]['duplicate_source_count'] >= 2
    assert records[0]['evidence'] and records[0]['price_resolution_warning']


def test_null_conflict_without_numeric_observations_remains_unknown(retriever):
    from copy import deepcopy
    record=deepcopy(next(r for r in retriever.catalog if r.get('price_status')=='conflicting_public_cards'))
    record['evidence']=[{**e,'observed_price':None} for e in record['evidence']]
    retriever.catalog=[record]
    found=retriever.search_school_knowledge('все тарифы',grade=record['grades'][0])['records']
    assert found[0]['price'] is None and found[0]['price_status']=='conflicting_public_cards'


def test_explicit_service_and_year_filters_survive_overview(retriever):
    retriever.catalog = [
        {'name': 'A', 'grades': [9], 'service_type': 'robotics', 'academic_year': '2026/2027'},
        {'name': 'B', 'grades': [9], 'service_type': 'drawing', 'academic_year': '2026/2027'},
        {'name': 'C', 'grades': [9], 'service_type': 'robotics', 'academic_year': '2025/2026'},
    ]
    records = retriever.search_school_knowledge(
        'Все тарифы', grade=9, service_type='robotics', academic_year='2026/2027')['records']
    assert [r['name'] for r in records] == ['A']


def test_duplicate_resolution_never_crosses_variant_dimensions(retriever):
    from copy import deepcopy
    from app.knowledge.retriever import resolve_website_duplicates
    base=deepcopy(next(r for r in retriever.catalog if r['id']=='website-basic-9-with_gia-annual'))
    def variant(id_, *, gia='with_gia', month=None, year=None, price=1000):
        item=deepcopy(base)
        item.update(id=id_,gia_variant=gia,access_until_month=month,academic_year=year,
                    price=price,price_status='public_website_observed',
                    evidence=[{'observed_price':price,'observed_qualifier':'exact'}])
        return item
    grouped=resolve_website_duplicates([
        variant('dup-a',price=1200),variant('dup-b',price=1600),
        variant('without-gia',gia='without_gia',price=360),
        variant('may',month=5,price=900),variant('august',month=8,price=1100),
        variant('next-year',year='2027/2028',price=1700),
    ])
    assert len(grouped)==5
    duplicate=next(r for r in grouped if 'duplicate_record_ids' in r)
    assert duplicate['price']==1600 and set(duplicate['duplicate_record_ids'])=={'dup-a','dup-b'}
    assert {r['gia_variant'] for r in grouped}=={'with_gia','without_gia'}
    assert {r['access_until_month'] for r in grouped}=={None,5,8}
    assert {r['academic_year'] for r in grouped}=={None,'2027/2028'}
