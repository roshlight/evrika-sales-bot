import json
from pathlib import Path

p = Path(r'D:\myClaude\telegram-agent-club — копия\knowledge\product_catalog.json')
data = json.loads(p.read_text(encoding='utf-8'))
records = data.get('products', data.get('records', [])) if isinstance(data, dict) else data

for r in records:
    gs = r.get('grades') or [r.get('grade')]
    if 9 not in gs:
        continue
    print('=' * 70)
    print('NAME:', r.get('name'), '| family:', r.get('tariff_family'), '| service:', r.get('service_type'))
    print('price:', r.get('price'), '| status:', r.get('price_status'))
    ev = r.get('evidence') or []
    print('evidence count:', len(ev))
    for e in ev:
        print('   observed_price:', e.get('observed_price'),
              '| url:', str(e.get('source_url'))[:80],
              '| sha:', str(e.get('source_sha256'))[:12])
