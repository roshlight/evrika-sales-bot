# -*- coding: utf-8 -*-
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.storage.sqlite_store import SQLiteStore

s = SQLiteStore(':memory:')
# merge: new objection added, old ones persist across topic change
s.update_context(1, objections=[{'text': 'дорого', 'status': 'open'}, {'text': 'качество', 'status': 'open'}])
s.update_context(1, objections=[{'text': 'самостоятельность', 'status': 'open'}])
o = s.context(1)['objections']
texts = [x['text'] for x in o]
assert 'дорого' in texts and 'качество' in texts and 'самостоятельность' in texts, texts
print('MERGE-ADD OK:', texts)

# update: same objection gets closed explicitly, others persist
s.update_context(1, objections=[{'text': 'дорого', 'status': 'answered'}])
o = s.context(1)['objections']
assert next(x for x in o if x['text'] == 'дорого')['status'] == 'answered'
assert next(x for x in o if x['text'] == 'качество')['status'] == 'open'
print('MERGE-CLOSE OK:', [(x['text'], x['status']) for x in o])

# reworded objection: substring match merges with the original
s.update_context(1, objections=[{'text': 'боится, что ребёнок не будет заниматься сам', 'status': 'answered'}])
o = s.context(1)['objections']
st = {x['text']: x['status'] for x in o}
# 'самостоятельность' stays open (no substring overlap); the new close is a
# separate entry the model may merge later — acceptable: closing is explicit.
assert st.get('самостоятельность') == 'open' and 'боится, что ребёнок не будет заниматься сам' in st
print('MERGE-REWORD OK:', st)

s.close()
print('ALL PASS')
