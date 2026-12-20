import sqlite3
import json
from pathlib import Path

ROOT = Path(r'D:\myClaude\telegram-agent-club — копия')
targets = [
    ROOT / 'data' / 'edpalm.sqlite3',
    ROOT / 'data' / 'backups' / 'before-test-chat-reset-20261125T164312Z.sqlite3',
]
out = []
for p in targets:
    con = sqlite3.connect(p.as_uri() + '?mode=ro', uri=True)
    tables = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )]
    counts = {t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
    integrity = con.execute('PRAGMA integrity_check').fetchone()[0]
    con.close()
    out.append({'db': p.name, 'tables': len(tables), 'counts': counts,
                'total_rows': sum(counts.values()), 'integrity': integrity})
print(json.dumps(out, ensure_ascii=False, indent=2))
print('ALL_CLEAN', all(o['total_rows'] == 0 and o['integrity'] == 'ok' for o in out))
