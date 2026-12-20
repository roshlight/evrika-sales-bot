# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.agent.runtime import _commercial_scope, _extract_relative_deadline, _needs_commercial, _needs_retrieval

# 1. Greeting variants incl. «Здрасте»
for g in ['Здрасте', 'Здрасьте', 'Здравствуйте', 'Доброе утро!', 'Доброго утра']:
    assert _needs_retrieval(g, []) is False, g
print('PASS greetings skip retrieval')

# 2. Short commercial questions & 'Мы в России' after country question for price (§3)
hist_price = [{'role': 'assistant', 'content': 'Подскажите страну для расчёта стоимости «Классного».'}]
ctx_single = {'country': None, 'academic_year': '2026/2027',
              'children': [{'label': 'сын', 'current_grade': 6, 'target_grade': 6}], 'open_questions': []}
assert _needs_commercial('Мы в России', ctx_single, hist_price) is True
scope_ru = _commercial_scope('Мы в России', ctx_single)
assert scope_ru['request']['market'] == 'RU' and scope_ru['request']['grade'] == 6 and scope_ru['missing'] == [], scope_ru
scope_no_year = _commercial_scope('Мы в России', {**ctx_single, 'academic_year': None})
assert scope_no_year['missing'] == ['academic_year'], scope_no_year
print('PASS "Мы в России" triggers commercial lookup with complete scope:', scope_ru['request'])

# 3. Multi-child family (5th grade younger, 9th grade older): all 4 cases from §3
ctx_two = {
    'country': 'RU',
    'academic_year': '2026/2027',
    'children': [
        {'label': 'младшая', 'current_grade': 5, 'target_grade': 5},
        {'label': 'старший', 'current_grade': 9, 'target_grade': 9},
    ],
    'qualification': {},
    'open_questions': [],
}

assert _needs_commercial('А сколько для старшего?', ctx_two, []) is True
sc_elder = _commercial_scope('А сколько для старшего?', ctx_two)
assert sc_elder['request']['grade'] == 9 and sc_elder['all_children'] is False, sc_elder
print('PASS "А сколько для старшего?" -> grade 9')

assert _needs_commercial('А второй?', ctx_two, hist_price) is True
sc_second = _commercial_scope('А второй?', ctx_two)
assert sc_second['request']['grade'] == 9 and sc_second['child_label'] == 'старший', sc_second
print('PASS "А второй?" -> second child (grade 9)')

assert _needs_commercial('А на двоих?', ctx_two, hist_price) is True
sc_both = _commercial_scope('А на двоих?', ctx_two)
assert sc_both['all_children'] is True and sc_both['grades'] == [5, 9], sc_both
print('PASS "А на двоих?" -> all_children=True, grades=[5, 9]')

# 4. Relative deadlines (§21)
raw1, y1 = _extract_relative_deadline('Хотим поступить прямо сейчас')
assert raw1 == 'прямо сейчас' and y1 == '2026/2027'
raw2, y2 = _extract_relative_deadline('Рассматриваем перевод в следующем учебном году')
assert 'следующем' in raw2 and y2 == '2027/2028'
print('PASS relative deadlines:', (raw1, y1), (raw2, y2))

# 5. Audit P1: explicit message overrides stored country/year, and per-child academic_year is respected
sc_next_year = _commercial_scope('Сколько на следующий учебный год?', ctx_single)
assert sc_next_year['request']['academic_year'] == '2027/2028', sc_next_year
sc_germany = _commercial_scope('Мы теперь в Германии, сколько стоит?', {**ctx_single, 'country': 'RU'})
assert sc_germany['request']['market'] == 'INTL', sc_germany
ctx_two_diff_years = {
    'country': 'RU',
    'academic_year': '2026/2027',
    'children': [
        {'label': 'младшая', 'current_grade': 5, 'target_grade': 5, 'academic_year': '2026/2027'},
        {'label': 'старший', 'current_grade': 9, 'target_grade': 9, 'academic_year': '2027/2028'},
    ],
    'qualification': {},
    'open_questions': [],
}
sc_elder_year = _commercial_scope('А сколько для старшего?', ctx_two_diff_years)
assert sc_elder_year['request']['grade'] == 9 and sc_elder_year['request']['academic_year'] == '2027/2028', sc_elder_year
print('PASS explicit message overrides & per-child academic_year')
print('ALL CONTEXT FIXES OK')
