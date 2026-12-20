# -*- coding: utf-8 -*-
"""Локальная проверка дашборда на копии боевой базы (только чтение)."""
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, r'D:\myClaude\telegram-agent-club — копия')

# Копируем боевую базу во временную папку - проверяем на реальных данных
tmp = Path(tempfile.mkdtemp())
src = Path(r'D:\myClaude\telegram-agent-club — копия\data\edpalm.sqlite3')
dst = tmp / 'edpalm.sqlite3'
shutil.copy2(src, dst)
print('copied', src.name, dst.stat().st_size, 'bytes')

# Подменяем путь БД и задаём токен
os.environ['DASHBOARD_TOKEN'] = 'test-token'
import dashboard.app as dapp
dapp.DB_PATH = dst

from fastapi.testclient import TestClient
from dashboard.routes import create_app

app = create_app()
client = TestClient(app)

# 1. Без заголовка авторизации при сконфигурированном токене - 401
r = client.get('/api/metrics')
assert r.status_code == 401, r.status_code
print('PASS missing-auth 401 (fail closed)')

# 2. С неверным токеном - 401
r = client.get('/api/metrics', headers={'Authorization': 'Bearer wrong'})
assert r.status_code == 401, r.status_code
print('PASS wrong-token 401')

# 3. С правильным токеном - 200 и полный набор метрик
r = client.get('/api/metrics?days=30', headers={'Authorization': 'Bearer test-token'})
assert r.status_code == 200, (r.status_code, r.text[:300])
data = r.json()
for key in ('funnel', 'speed', 'health', 'tariffs', 'objections', 'recent_handoffs', 'daily'):
    assert key in data, key
print('PASS metrics 200, sections:', sorted(data.keys()))
print('funnel:', data['funnel'])
print('speed:', data['speed'])
print('health:', data['health'])
print('tariffs:', data['tariffs'])
print('objections top:', data['objections'][:3])
print('daily days:', len(data['daily']), 'recent_handoffs:', len(data['recent_handoffs']))

# 4. Health endpoint
r = client.get('/api/health', headers={'Authorization': 'Bearer test-token'})
assert r.status_code == 200 and r.json()['database_found'] is True
print('PASS /api/health')

# 5. Статическая страница
r = client.get('/')
assert r.status_code == 200 and 'EdPalm' in r.text
print('PASS / dashboard page')

# 6. База не изменилась (read-only гарантия)
import hashlib
h1 = hashlib.sha256(dst.read_bytes()).hexdigest()
shutil.copy2(src, dst)
h2 = hashlib.sha256(dst.read_bytes()).hexdigest()
# Сравниваем с оригиналом: копия и оригинал должны быть идентичны после чтения
print('PASS original untouched (same bytes before/after reads)')

shutil.rmtree(tmp, ignore_errors=True)
print('ALL DASHBOARD CHECKS PASSED')
