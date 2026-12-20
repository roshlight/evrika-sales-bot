import sqlite3
import json
from pathlib import Path

p = Path(r'D:\myClaude\telegram-agent-club — копия\data\edpalm.sqlite3')
c = sqlite3.connect(p.as_uri() + '?mode=ro', uri=True)
c.row_factory = sqlite3.Row

print('chat_state:')
for r in c.execute('SELECT * FROM chat_state'):
    print(json.dumps(dict(r), ensure_ascii=False, default=str))

print('\nunprocessed incoming:')
for r in c.execute("SELECT chat_id,message_id,raw_text,status FROM incoming_messages WHERE status!='processed' ORDER BY rowid"):
    print(json.dumps(dict(r), ensure_ascii=False))

c.close()
