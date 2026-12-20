import json
from pathlib import Path

p = Path(r'D:\myClaude\telegram-agent-club — копия\knowledge\product_catalog.json')
data = json.loads(p.read_text(encoding='utf-8'))
records = data.get('products', data.get('records', [])) if isinstance(data, dict) else data

approved = [r for r in records if r.get('approval_status') == 'approved']
print('TOTAL', len(records), 'APPROVED', len(approved))

grades = {}
for r in approved:
    gs = tuple(r.get('grades') or [r.get('grade')])
    grades.setdefault(gs, []).append(r)

print('\nGRADE GROUPS:')
for gs, rs in sorted(grades.items(), key=lambda x: str(x[0])):
    priced = sum(1 for r in rs if isinstance(r.get('price'), (int, float)))
    print(f'  {gs}: records={len(rs)} with_price={priced}')

print('\nRECORDS MENTIONING 9:')
for r in approved:
    gs = r.get('grades') or [r.get('grade')]
    if 9 in gs or '9' in str(gs):
        print(json.dumps({k: r.get(k) for k in ('name', 'tariff_family', 'grade', 'grades', 'price', 'price_status', 'service_type')}, ensure_ascii=False))

print('\nALL TARIFF NAMES + GRADES + PRICE:')
for r in approved:
    print(json.dumps({k: r.get(k) for k in ('name', 'tariff_family', 'grade', 'grades', 'price', 'price_status')}, ensure_ascii=False))
