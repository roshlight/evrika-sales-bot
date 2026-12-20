# -*- coding: utf-8 -*-
"""Пункт 2 ТЗ: надёжность структурированного состояния.

Проверяет сохранение между репликами, после перезапуска (новый store на том же
файле), при смене потребности, при нескольких детях и при параллельных чатах.
"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.storage.sqlite_store import SQLiteStore

results = []
def check(name, ok, detail=''):
    results.append((name, ok, detail))
    print(('PASS' if ok else 'FAIL'), name, detail)

tmp = Path('reports') / 'state-persistence-test.sqlite3'
if tmp.exists(): tmp.unlink()
path = str(tmp)

# 1. Сохранение между репликами
s = SQLiteStore(path)
s.update_context(1, country='RU', stage='needs', request_kind='sales', readiness='exploring')
s.update_context(1, qualification_updates={'target_grade': '8', 'goal': 'школа с наставником'})
ctx = s.context(1)
check('persist-between-turns', ctx['country'] == 'RU' and ctx['stage'] == 'needs'
      and ctx['qualification'].get('target_grade') == '8', json.dumps({'country': ctx['country'], 'stage': ctx['stage']}, ensure_ascii=True))

# 2. После рестарта приложения (новый store, тот же файл)
s.close()
s2 = SQLiteStore(path)
ctx2 = s2.context(1)
check('persist-after-restart', ctx2['country'] == 'RU' and ctx2['stage'] == 'needs'
      and ctx2['qualification'].get('target_grade') == '8',
      json.dumps({'country': ctx2['country'], 'stage': ctx2['stage'], 'qualification': ctx2['qualification']}, ensure_ascii=True))

# 3. Смена потребности: старая не затирается, новая добавляется
s2.update_context(1, children_updates=[{'label': 'сын', 'current_grade': 7, 'target_grade': 8}])
s2.update_context(1, service_requests_updates=[{'child_label': 'сын', 'service_type': 'schooling', 'academic_year': '2026/27'}])
ctx3 = s2.context(1)
check('multi-child-support', len(ctx3['children']) == 1 and ctx3['children'][0]['target_grade'] == 8
      and len(ctx3['service_requests']) == 1, json.dumps({'children': len(ctx3['children']), 'requests': len(ctx3['service_requests'])}, ensure_ascii=True))

# 3b. Смена потребности: класс исправлен, рекомендация должна пересчитываться на уровне runtime
s2.update_context(1, children_updates=[{'label': 'сын', 'target_grade': 9}])
ctx3b = s2.context(1)
check('fact-correction-updates', ctx3b['children'][0]['target_grade'] == 9,
      json.dumps({'target_grade': ctx3b['children'][0]['target_grade']}, ensure_ascii=True))

# 4. Изоляция параллельных чатов
s2.update_context(2, country='KZ', stage='entry')
c1 = s2.context(1); c2 = s2.context(2)
check('chat-isolation', c1['country'] == 'RU' and c2['country'] == 'KZ' and c2['stage'] == 'entry')

# 5. Facts history сохраняет источник и время
fact = c1['facts'].get('country')
check('facts-evidence', isinstance(fact, dict) and fact.get('value') == 'RU' and 'updated_at' in fact,
      json.dumps(fact, ensure_ascii=True) if fact else 'no fact')

s2.close()
tmp.unlink(missing_ok=True)

fails = sum(1 for _, ok, _ in results if not ok)
print(f"\nFAILURES: {fails}")
sys.exit(1 if fails else 0)
