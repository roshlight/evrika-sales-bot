# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.storage.sqlite_store import SQLiteStore

s = SQLiteStore(':memory:')
s.update_context(1, objections=[{'text': 'Беспокоит качество обучения младшего ребёнка', 'status': 'open', 'child_label': 'младший'}])
s.update_context(1, objections=[{'text': 'Беспокоит качество обучения старшего ребёнка', 'status': 'answered', 'child_label': 'старший'}])
objs = {(o['child_label'], o['text']): o['status'] for o in s.context(1)['objections']}
assert objs[('младший', 'Беспокоит качество обучения младшего ребёнка')] == 'open', objs
assert objs[('старший', 'Беспокоит качество обучения старшего ребёнка')] == 'answered', objs
print('per-child objections OK:', objs)

s.update_context(1, replace_open_questions=['Актуальная стоимость тарифов для пятого класса'])
s.update_context(1, open_questions=['Вторая пара'])
qs = s.context(1)['open_questions']
assert qs == ['Актуальная стоимость тарифов для пятого класса', 'Вторая пара'], qs
print('replace+merge open_questions OK')

s.update_context(1, recommendations=[
    {'child_label': 'младший', 'primary_tariff': 'Классный', 'reason': 'нужно общение'},
    {'child_label': 'старший', 'primary_tariff': 'Базовый', 'reason': 'только аттестация'},
])
recs = s.context(1)['child_recommendations']
assert recs['младший']['primary_tariff'] == 'Классный' and recs['старший']['primary_tariff'] == 'Базовый', recs
children = {c['label']: c for c in s.context(1)['children']}
assert children['младший']['primary_tariff'] == 'Классный'
assert children['старший']['primary_tariff'] == 'Базовый'
print('per-child recommendations + child columns OK')

s.handoff(1, 'k1', 'r', True, 'sum', 'local_recorded', card_status='sent', file_status='failed',
          transcript_path='x.md', source_message_ids=[5, 6], trigger='ready_to_buy',
          recommended_manager_action='Позвонить')
row = s.update_handoff(1, 'k1', file_status='sent')
assert row['card_status'] == 'sent' and row['file_status'] == 'sent' and row['trigger'] == 'ready_to_buy'
print('handoff card/file statuses OK')

# TZ §25: «не знаю» не затирает известный факт
s.update_context(1, qualification_updates={'goal': 'подготовка к ЕГЭ'})
s.update_context(1, qualification_updates={'goal': 'не знаю'})
assert s.context(1)['qualification']['goal'] == 'подготовка к ЕГЭ'
print('unknown answer does not erase known fact OK')

s.close()
print('ALL OK')
