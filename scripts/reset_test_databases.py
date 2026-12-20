import os
import sqlite3
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(r'D:\myClaude\telegram-agent-club — копия')
TEMP = Path(os.environ['LOCALAPPDATA']) / 'Temp' / 'opencode'
stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
safety = TEMP / f'edpalm-pre-reset-{stamp}'
safety.mkdir(parents=True, exist_ok=True)

targets = [
    ROOT / 'data' / 'edpalm.sqlite3',
    ROOT / 'data' / 'backups' / 'before-test-chat-reset-20261125T164312Z.sqlite3',
]

report = {'safety_dir': str(safety), 'targets': []}

for db_path in targets:
    entry = {'path': db_path.name, 'exists': db_path.exists()}
    if not db_path.exists():
        report['targets'].append(entry)
        continue

    # 1. Safety copy (read-only source, backup API) BEFORE any mutation.
    src = sqlite3.connect(db_path.as_uri() + '?mode=ro', uri=True)
    copy_path = safety / db_path.name
    dst = sqlite3.connect(copy_path)
    src.backup(dst)
    dst.close()
    src.close()
    entry['safety_copy'] = str(copy_path)
    entry['safety_copy_bytes'] = copy_path.stat().st_size

    # 2. Clear all data, keep schema.
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=OFF')
    tables = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    )]
    entry['tables'] = tables
    before = {}
    for t in tables:
        before[t] = con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
    entry['rows_before'] = before

    with con:
        for t in tables:
            con.execute(f'DELETE FROM "{t}"')
    con.execute('PRAGMA foreign_keys=ON')
    con.execute('VACUUM')
    con.execute('PRAGMA wal_checkpoint(TRUNCATE)')

    after = {}
    for t in tables:
        after[t] = con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
    entry['rows_after'] = after
    entry['integrity'] = con.execute('PRAGMA integrity_check').fetchone()[0]
    con.close()

    # 3. Remove leftover WAL/SHM so a fresh run starts clean.
    removed = []
    for suffix in ('-wal', '-shm', '-journal'):
        side = Path(str(db_path) + suffix)
        if side.exists():
            side.unlink()
            removed.append(side.name)
    entry['sidecars_removed'] = removed
    entry['final_bytes'] = db_path.stat().st_size
    report['targets'].append(entry)

print(json.dumps(report, ensure_ascii=False, indent=2))
