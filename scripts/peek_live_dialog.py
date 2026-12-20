import sqlite3
import json
from pathlib import Path

p = Path(r'D:\myClaude\telegram-agent-club — копия\data\edpalm.sqlite3')
c = sqlite3.connect(p.as_uri() + '?mode=ro', uri=True)
c.row_factory = sqlite3.Row
for table in ('incoming_messages', 'conversation_turns', 'handoffs'):
    print('\n' + table)
    for r in c.execute(f'SELECT * FROM {table} ORDER BY rowid'):
        d = dict(r)
        if table == 'conversation_turns' and d.get('content'):
            d['content'] = d['content'][:500]
        print(json.dumps(d, ensure_ascii=False, default=str))
c.close()
