"""Durable per-contact state; synchronous operations on the event-loop thread."""
import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

def now(): return datetime.now(timezone.utc).isoformat()

class SQLiteStore:
    @classmethod
    def open_existing(cls, path, *, read_only=True):
        """Open an operator connection without migrations or delivery recovery."""
        store = cls.__new__(cls)
        mode = 'ro' if read_only else 'rw'
        store.db = sqlite3.connect(Path(path).resolve().as_uri() + f'?mode={mode}', uri=True)
        store.db.row_factory = sqlite3.Row
        store.db.execute('PRAGMA foreign_keys=ON')
        return store

    def __init__(self, path='./data/edpalm.sqlite3'):
        if str(path) != ':memory:': Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
        PRAGMA journal_mode=WAL;
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS incoming_messages(chat_id INTEGER, message_id INTEGER, raw_text TEXT, created_at TEXT, status TEXT DEFAULT 'buffered', UNIQUE(chat_id,message_id));
        CREATE TABLE IF NOT EXISTS conversation_turns(id INTEGER PRIMARY KEY, chat_id INTEGER, role TEXT, content TEXT, revision INTEGER, delivery_status TEXT, batch_message_ids TEXT, created_at TEXT);
        CREATE TABLE IF NOT EXISTS chat_state(chat_id INTEGER PRIMARY KEY, bot_paused INTEGER DEFAULT 0, pause_reason TEXT, customer_type TEXT DEFAULT 'unknown', country TEXT, timezone TEXT, academic_year TEXT, facts_json TEXT DEFAULT '{}', updated_at TEXT);
        CREATE TABLE IF NOT EXISTS children(id INTEGER PRIMARY KEY, chat_id INTEGER, label TEXT, current_grade INTEGER, target_grade INTEGER, completed_grade INTEGER, attends_local_school INTEGER, notes TEXT, academic_year TEXT, updated_at TEXT, UNIQUE(chat_id,label));
        CREATE TABLE IF NOT EXISTS service_requests(id INTEGER PRIMARY KEY, chat_id INTEGER, child_id INTEGER REFERENCES children(id), service_type TEXT, status TEXT DEFAULT 'active', academic_year TEXT, details TEXT, source_message_id INTEGER, updated_at TEXT);
        CREATE TABLE IF NOT EXISTS handoffs(id INTEGER PRIMARY KEY, chat_id INTEGER, handoff_key TEXT, reason TEXT, client_consent INTEGER, summary TEXT, status TEXT, created_at TEXT, UNIQUE(chat_id,handoff_key));
        ''')
        self._ensure_columns('conversation_turns', {'sent_chunks':'INTEGER DEFAULT 0','fragments_json':'TEXT'})
        self._ensure_columns('chat_state', {'hold_notice_at':'REAL','lead_temperature':'TEXT','lead_score':'INTEGER','lead_urgency':'TEXT','lead_notes':'TEXT'})
        self._ensure_columns('chat_state', {'qualification_json':"TEXT DEFAULT '{}'"})
        # V2.1 sales funnel state: stage/readiness/objections survive restarts and
        # are stored per chat; legacy lead_* columns are kept untouched.
        self._ensure_columns('chat_state', {
            'stage':'TEXT',
            'request_kind':'TEXT',
            'readiness':'TEXT',
            'last_customer_intent':'TEXT',
            'open_questions_json':'TEXT',
            'objections_json':'TEXT',
            'next_step':'TEXT',
            'recommendation_json':'TEXT',
            'handoff_consent':'INTEGER',
            'decision_deadline_raw':'TEXT',
            'child_recommendations_json':"TEXT DEFAULT '{}'",
            'commercial_quotes_json':"TEXT DEFAULT '[]'",
            'active_child_label':'TEXT',
        })
        self._ensure_columns('children', {
            'need':'TEXT',
            'primary_tariff':'TEXT',
            'alternative_tariff':'TEXT',
            'recommendation_reason':'TEXT',
            'commercial_offer_id':'TEXT',
            'quoted_amount':'INTEGER',
            'quoted_currency':'TEXT',
        })
        self._ensure_columns('handoffs', {
            'card_status':"TEXT DEFAULT 'pending'",
            'file_status':"TEXT DEFAULT 'pending'",
            'transcript_path':'TEXT',
            'source_message_ids':'TEXT',
            'trigger':'TEXT',
            'recommended_manager_action':'TEXT',
            'updated_at':'TEXT',
        })
        self.db.execute("UPDATE conversation_turns SET delivery_status='uncertain' WHERE delivery_status='pending'")
        self.db.commit()

    def _ensure_columns(self, table, columns):
        existing={row['name'] for row in self.db.execute(f'PRAGMA table_info({table})')}
        for name, definition in columns.items():
            if name not in existing: self.db.execute(f'ALTER TABLE {table} ADD COLUMN {name} {definition}')

    def close(self): self.db.close()
    def rows(self, sql, args=()): return [dict(r) for r in self.db.execute(sql, args)]
    def state(self, chat_id):
        self.db.execute('INSERT OR IGNORE INTO chat_state(chat_id,updated_at) VALUES (?,?)', (chat_id, now()))
        self.db.commit()
        r = self.rows('SELECT * FROM chat_state WHERE chat_id=?', (chat_id,))[0]
        r['facts'] = json.loads(r.pop('facts_json'))
        r['qualification'] = json.loads(r.pop('qualification_json', '{}') or '{}')
        r['open_questions'] = json.loads(r.pop('open_questions_json', '[]') or '[]')
        r['objections'] = json.loads(r.pop('objections_json', '[]') or '[]')
        r['recommendation'] = json.loads(r.pop('recommendation_json', '{}') or '{}')
        r['child_recommendations'] = json.loads(r.pop('child_recommendations_json', '{}') or '{}')
        r['commercial_quotes'] = json.loads(r.pop('commercial_quotes_json', '[]') or '[]')
        r['handoff_consent'] = bool(r.get('handoff_consent')) if r.get('handoff_consent') is not None else None
        r['bot_paused'] = bool(r['bot_paused'])
        return r

    def context(self, chat_id):
        r = self.state(chat_id)
        r['children'] = self.rows('SELECT * FROM children WHERE chat_id=? ORDER BY id', (chat_id,))
        for child in r['children']:
            v = child['attends_local_school']
            child['attends_local_school'] = None if v is None else bool(v)
        r['service_requests'] = self.rows('SELECT * FROM service_requests WHERE chat_id=?', (chat_id,))
        return r

    def last_incoming_buffer_text(self, chat_id, batch):
        if batch:
            return '\n'.join(m['raw_text'] for m in batch)
        return None

    def pause(self, chat_id, paused=True, reason=None):
        self.state(chat_id)
        self.db.execute('UPDATE chat_state SET bot_paused=?, pause_reason=?, updated_at=? WHERE chat_id=?', (paused, reason, now(), chat_id))
        self.db.commit()

    def reset_chat(self, chat_id) -> dict:
        # Delete requests before their referenced children.
        with self.db:
            return {
                table: self.db.execute(f'DELETE FROM {table} WHERE chat_id=?', (chat_id,)).rowcount
                for table in ('incoming_messages', 'conversation_turns', 'service_requests',
                              'children', 'handoffs', 'chat_state')
            }

    def add_incoming(self, chat_id, message_id, text):
        cur = self.db.execute('INSERT OR IGNORE INTO incoming_messages(chat_id,message_id,raw_text,created_at) VALUES (?,?,?,?)', (chat_id,message_id,text,now()))
        self.db.commit()
        return cur.rowcount == 1

    def buffered(self, chat_id):
        return self.rows("SELECT * FROM incoming_messages i WHERE chat_id=? AND status='buffered' AND NOT EXISTS (SELECT 1 FROM conversation_turns t, json_each(t.batch_message_ids) j WHERE t.chat_id=i.chat_id AND t.role='assistant' AND t.delivery_status IN ('pending','uncertain','failed') AND j.value=i.message_id) ORDER BY rowid", (chat_id,))

    def pending_chats(self):
        return [r['chat_id'] for r in self.rows("SELECT DISTINCT chat_id FROM incoming_messages WHERE status='buffered'")]

    def history(self, chat_id):
        return self.rows("SELECT role,content FROM conversation_turns WHERE chat_id=? AND delivery_status='sent' ORDER BY id", (chat_id,))

    def full_history(self, chat_id):
        # Planned handoff acknowledgements and uncertain sends are not receipts.
        return self.rows("SELECT id,role,content,revision,delivery_status,batch_message_ids,created_at FROM conversation_turns WHERE chat_id=? AND delivery_status='sent' ORDER BY id", (chat_id,))

    def begin_delivery(self, chat_id, revision, batch, answer, fragments=None):
        cur = self.db.execute('INSERT INTO conversation_turns(chat_id,role,content,revision,delivery_status,batch_message_ids,created_at,fragments_json) VALUES (?,?,?,?,?,?,?,?)', (chat_id,'assistant',answer,revision,'pending',json.dumps([m['message_id'] for m in batch]),now(),json.dumps(fragments or [answer],ensure_ascii=False)))
        self.db.commit()
        return cur.lastrowid

    def complete_delivery(self, turn_id, chat_id, revision, batch, status, delivered_prefix=None):
        with self.db:
            row=self.db.execute('SELECT content,fragments_json FROM conversation_turns WHERE id=?',(turn_id,)).fetchone()
            fragments=json.loads(row['fragments_json'] or '[]')
            k=(len(fragments) if status=='sent' else 0) if delivered_prefix is None else delivered_prefix
            if status == 'sent':
                answer='\n\n'.join(fragments[:k])
                self.db.execute("UPDATE conversation_turns SET role='user',content=?,delivery_status='sent',sent_chunks=? WHERE id=?", ('\n'.join(m['raw_text'] for m in batch),k,turn_id))
                self.db.execute('INSERT INTO conversation_turns(chat_id,role,content,revision,delivery_status,batch_message_ids,created_at,sent_chunks,fragments_json) VALUES (?,?,?,?,?,?,?,?,?)', (chat_id,'assistant',answer,revision,'sent',json.dumps([m['message_id'] for m in batch]),now(),k,row['fragments_json']))
                self.db.executemany("UPDATE incoming_messages SET status='processed' WHERE chat_id=? AND message_id=?", [(chat_id,m['message_id']) for m in batch])
            else:
                prefix='\n\n'.join(fragments[:k])
                self.db.execute('UPDATE conversation_turns SET content=?,delivery_status=?,sent_chunks=? WHERE id=?', (prefix,status,k,turn_id))
                if k > 0:
                    # Keep the uncertain delivery record (and its batch hold)
                    # for reconciliation, but expose the confirmed prefix as
                    # delivered history. Never include the unsent suffix.
                    ids=json.dumps([m['message_id'] for m in batch])
                    self.db.execute('INSERT INTO conversation_turns(chat_id,role,content,revision,delivery_status,batch_message_ids,created_at) VALUES (?,?,?,?,?,?,?)', (chat_id,'user','\n'.join(m['raw_text'] for m in batch),revision,'sent',ids,now()))
                    self.db.execute('INSERT INTO conversation_turns(chat_id,role,content,revision,delivery_status,batch_message_ids,created_at,sent_chunks,fragments_json) VALUES (?,?,?,?,?,?,?,?,?)', (chat_id,'assistant',prefix,revision,'sent',ids,now(),k,json.dumps(fragments[:k],ensure_ascii=False)))

    def update_context(self, chat_id, source_message_id=None, children_updates=None, service_requests_updates=None, **facts):
        state = self.state(chat_id)
        qualification_updates=facts.pop('qualification_updates',None)
        allowed_fields = {
            'customer_type','country','timezone','academic_year',
            'lead_temperature','lead_score','lead_urgency','lead_notes',
            'stage','request_kind','readiness','last_customer_intent','next_step',
            'open_questions','resolved_open_questions','replace_open_questions',
            'objections','recommendation','recommendations','handoff_consent',
            'decision_deadline_raw','commercial_quotes','active_child_label',
        }
        if set(facts) - allowed_fields: raise ValueError('Unsupported customer field')
        if 'customer_type' in facts and facts['customer_type'] not in ('new','renewal','unknown'): raise ValueError('Invalid customer type')
        if 'lead_temperature' in facts and facts['lead_temperature'] not in ('cold','warm','hot','support'): raise ValueError('Invalid lead temperature')
        if 'lead_urgency' in facts and facts['lead_urgency'] not in ('low','normal','high'): raise ValueError('Invalid lead urgency')
        if 'lead_score' in facts and (type(facts['lead_score']) is not int or not 0 <= facts['lead_score'] <= 10): raise ValueError('Invalid lead score')
        if 'lead_notes' in facts and (not isinstance(facts['lead_notes'],str) or len(facts['lead_notes'])>1000): raise ValueError('Invalid lead notes')
        if 'stage' in facts and facts['stage'] not in ('entry','qualification','needs','recommendation','objection','decision','handoff','service','closed_won','closed_lost'): raise ValueError('Invalid stage')
        if 'request_kind' in facts and facts['request_kind'] not in ('sales','support','information','complaint','mixed'): raise ValueError('Invalid request kind')
        if 'readiness' in facts and facts['readiness'] not in ('unknown','exploring','comparing','selected','ready_to_buy','declined'): raise ValueError('Invalid readiness')
        if 'last_customer_intent' in facts and facts['last_customer_intent'] is not None and (not isinstance(facts['last_customer_intent'],str) or len(facts['last_customer_intent'])>500): raise ValueError('Invalid last customer intent')
        if 'next_step' in facts and facts['next_step'] is not None and (not isinstance(facts['next_step'],str) or len(facts['next_step'])>500): raise ValueError('Invalid next step')
        if 'decision_deadline_raw' in facts and facts['decision_deadline_raw'] is not None and (not isinstance(facts['decision_deadline_raw'],str) or len(facts['decision_deadline_raw'])>300): raise ValueError('Invalid decision deadline')
        if 'active_child_label' in facts and facts['active_child_label'] is not None and (not isinstance(facts['active_child_label'],str) or len(facts['active_child_label'])>120): raise ValueError('Invalid active child label')
        if 'replace_open_questions' in facts:
            rep=facts.pop('replace_open_questions')
            if not isinstance(rep,list) or len(rep)>20 or any(not isinstance(x,str) or len(x)>300 for x in rep): raise ValueError('Invalid replace open questions')
            facts['open_questions_json']=json.dumps(rep,ensure_ascii=False)
        if 'open_questions' in facts or 'resolved_open_questions' in facts:
            base_raw=facts.get('open_questions_json')
            existing=json.loads(base_raw) if base_raw is not None else json.loads(self.db.execute('SELECT open_questions_json FROM chat_state WHERE chat_id=?',(chat_id,)).fetchone()[0] or '[]')
            merged=list(existing)
            if 'open_questions' in facts:
                v=facts.pop('open_questions')
                if not isinstance(v,list) or len(v)>20 or any(not isinstance(x,str) or len(x)>300 for x in v): raise ValueError('Invalid open questions')
                for q in v:
                    if not any(q.casefold().strip()==e.casefold().strip() for e in merged): merged.append(q)
            if 'resolved_open_questions' in facts:
                resolved=facts.pop('resolved_open_questions')
                if not isinstance(resolved,list) or len(resolved)>20 or any(not isinstance(x,str) or len(x)>300 for x in resolved): raise ValueError('Invalid resolved open questions')
                merged=[q for q in merged if not any(q.casefold().strip()==r.casefold().strip() for r in resolved)]
            facts['open_questions_json']=json.dumps(merged,ensure_ascii=False)
        rec_items=[]
        if 'recommendation' in facts:
            v=facts.pop('recommendation')
            if v is not None:
                if not isinstance(v,dict) or set(v)-{'child_label','primary_tariff','alternative_tariff','reason','need'} or any(val is not None and (not isinstance(val,str) or len(val)>500) for val in v.values()): raise ValueError('Invalid recommendation')
                rec_items.append({k:val for k,val in v.items() if val is not None})
        if 'recommendations' in facts:
            v_list=facts.pop('recommendations')
            if not isinstance(v_list,list) or len(v_list)>10: raise ValueError('Invalid recommendations list')
            for v in v_list:
                if not isinstance(v,dict) or set(v)-{'child_label','primary_tariff','alternative_tariff','reason','need'} or any(val is not None and (not isinstance(val,str) or len(val)>500) for val in v.values()): raise ValueError('Invalid recommendation item')
                rec_items.append({k:val for k,val in v.items() if val is not None})
        if rec_items:
            existing=json.loads(self.db.execute('SELECT recommendation_json FROM chat_state WHERE chat_id=?',(chat_id,)).fetchone()[0] or '{}')
            by_child=json.loads(self.db.execute('SELECT child_recommendations_json FROM chat_state WHERE chat_id=?',(chat_id,)).fetchone()[0] or '{}')
            for item in rec_items:
                existing.update(item)
                c_label=(item.get('child_label') or 'default').strip()
                prev_child=dict(by_child.get(c_label) or {})
                prev_child.update(item)
                by_child[c_label]=prev_child
            facts['recommendation_json']=json.dumps(existing,ensure_ascii=False)
            facts['child_recommendations_json']=json.dumps(by_child,ensure_ascii=False)
        if 'commercial_quotes' in facts:
            cq=facts.pop('commercial_quotes')
            if not isinstance(cq,list) or len(cq)>20: raise ValueError('Invalid commercial quotes')
            facts['commercial_quotes_json']=json.dumps(cq,ensure_ascii=False)
        if 'handoff_consent' in facts and facts['handoff_consent'] not in (True,False,None): raise ValueError('Invalid handoff consent')
        if 'objections' in facts:
            v=facts['objections']
            allowed_obj_keys={'id','text','status','child_label','topic','service_type'}
            if not isinstance(v,list) or len(v)>20 or any((not isinstance(x,dict)) or set(x)-allowed_obj_keys or not isinstance(x.get('text'),str) or len(x['text'])>300 or x.get('status','open') not in ('open','answered','returned') for x in v): raise ValueError('Invalid objections')
            existing=json.loads(self.db.execute('SELECT objections_json FROM chat_state WHERE chat_id=?',(chat_id,)).fetchone()[0] or '[]')
            def _child_anchor(obj):
                lbl=(obj.get('child_label') or '').casefold().strip()
                if lbl:
                    return lbl
                t=(obj.get('text') or '').casefold()
                for token in ('младш','старш','средн','перв','втор','сын','доч'):
                    if token in t:
                        return token
                return ''
            def _match(a,b):
                if a.get('id') and b.get('id') and a['id']==b['id']:
                    return True
                ca,cb=a['text'].casefold().strip(), b['text'].casefold().strip()
                ma,mb=_child_anchor(a), _child_anchor(b)
                if ma != mb:
                    return False
                if ca == cb:
                    return True
                if a.get('topic') and b.get('topic') and a['topic']==b['topic']:
                    return True
                return len(ca)>=6 and len(cb)>=6 and ((ca in cb) or (cb in ca))
            merged=[dict(e) for e in existing]
            for idx_e, e in enumerate(merged, 1):
                e.setdefault('id', f'OBJ-{idx_e}')
            for new in v:
                target=next((e for e in merged if _match(e,new)),None)
                if target is None:
                    entry=dict(new)
                    entry.setdefault('status','open')
                    entry.setdefault('id', f'OBJ-{len(merged)+1}')
                    if not entry.get('child_label') and _child_anchor(entry):
                        entry['child_label']=_child_anchor(entry)
                    merged.append(entry)
                else:
                    target['status']=new.get('status', target.get('status','open'))
                    for k in ('child_label','topic','service_type'):
                        if new.get(k):
                            target[k]=new[k]
            facts.pop('objections')
            facts['objections_json']=json.dumps(merged,ensure_ascii=False)
        with self.db:
            for key, value in facts.items():
                self.db.execute(f'UPDATE chat_state SET {key}=? WHERE chat_id=?',(value,chat_id))
                if key not in ('open_questions_json','objections_json','child_recommendations_json','commercial_quotes_json'):
                    state['facts'][key] = {'value':value,'updated_at':now(),'source_message_id':source_message_id}
            self.db.execute('UPDATE chat_state SET facts_json=?,updated_at=? WHERE chat_id=?',(json.dumps(state['facts'],ensure_ascii=False),now(),chat_id))
            if qualification_updates is not None:
                if not isinstance(qualification_updates,dict) or len(qualification_updates)>40 or any(not isinstance(k,str) or len(k)>80 or not isinstance(v,str) or len(v)>1000 for k,v in qualification_updates.items()): raise ValueError('Invalid qualification updates')
                qualification=json.loads(self.db.execute('SELECT qualification_json FROM chat_state WHERE chat_id=?',(chat_id,)).fetchone()[0] or '{}')
                for k, val in qualification_updates.items():
                    # TZ §25: do not overwrite known facts with "не знаю" as a negative fact
                    if isinstance(val, str) and val.strip().casefold() in ('не знаю','неизвестно','unknown','нет данных') and qualification.get(k):
                        continue
                    qualification[k]=val
                self.db.execute('UPDATE chat_state SET qualification_json=? WHERE chat_id=?',(json.dumps(qualification,ensure_ascii=False),chat_id))
            supported_child_fields={'current_grade','target_grade','completed_grade','attends_local_school','notes','academic_year','need','primary_tariff','alternative_tariff','recommendation_reason','commercial_offer_id','quoted_amount','quoted_currency'}
            for update in children_updates or []:
                u = dict(update); label = u.pop('label'); child_id = u.pop('id',None)
                for key in set(u)-supported_child_fields:
                    # Only identifier-like names enter logs, never supplied values.
                    field = key if key.isascii() and key.isidentifier() and len(key)<=48 else '<invalid-name>'
                    logging.getLogger(__name__).warning('unsupported child field=%s',field)
                    del u[key]
                if child_id is not None:
                    row = self.db.execute('SELECT label FROM children WHERE id=? AND chat_id=?',(child_id,chat_id)).fetchone()
                    if not row: raise ValueError('Child is not in this chat')
                    if label != row[0]:
                        self.db.execute('UPDATE children SET label=?,updated_at=? WHERE id=? AND chat_id=?',(label,now(),child_id,chat_id))
                    for key,value in u.items(): self.db.execute(f'UPDATE children SET {key}=?,updated_at=? WHERE id=? AND chat_id=?',(value,now(),child_id,chat_id))
                else:
                    self.db.execute('INSERT OR IGNORE INTO children(chat_id,label,updated_at) VALUES (?,?,?)',(chat_id,label,now()))
                    for key,value in u.items(): self.db.execute(f'UPDATE children SET {key}=?,updated_at=? WHERE chat_id=? AND label=?',(value,now(),chat_id,label))
            for item in rec_items:
                c_label=item.get('child_label')
                if c_label:
                    self.db.execute('INSERT OR IGNORE INTO children(chat_id,label,updated_at) VALUES (?,?,?)',(chat_id,c_label,now()))
                    for src_k, dst_k in (('primary_tariff','primary_tariff'),('alternative_tariff','alternative_tariff'),('reason','recommendation_reason'),('need','need')):
                        if item.get(src_k):
                            self.db.execute(f'UPDATE children SET {dst_k}=?,updated_at=? WHERE chat_id=? AND label=?',(item[src_k],now(),chat_id,c_label))
            for update in service_requests_updates or []:
                u = dict(update); request_id = u.pop('id',None); label = u.pop('child_label',None)
                if label:
                    self.db.execute('INSERT OR IGNORE INTO children(chat_id,label,updated_at) VALUES (?,?,?)',(chat_id,label,now()))
                    child = self.db.execute('SELECT id FROM children WHERE chat_id=? AND label=?',(chat_id,label)).fetchone()
                    u['child_id'] = child[0]
                if u.get('child_id') is not None and not self.db.execute('SELECT 1 FROM children WHERE id=? AND chat_id=?',(u['child_id'],chat_id)).fetchone(): raise ValueError('Child is not in this chat')
                if set(u)-{'child_id','service_type','status','academic_year','details'}: raise ValueError('Unsupported request field')
                if u.get('status','active') not in ('active','deferred','cancelled','completed'): raise ValueError('Invalid service status')
                if request_id is None:
                    existing = self.db.execute('SELECT id FROM service_requests WHERE chat_id=? AND child_id IS ? AND service_type=? AND academic_year IS ?', (chat_id,u.get('child_id'),u.get('service_type'),u.get('academic_year'))).fetchone()
                    if existing: request_id=existing[0]
                    else:
                        if not u.get('service_type'): raise ValueError('service_type required')
                        request_id=self.db.execute('INSERT INTO service_requests(chat_id,service_type) VALUES (?,?)',(chat_id,u['service_type'])).lastrowid
                if not self.db.execute('SELECT 1 FROM service_requests WHERE id=? AND chat_id=?',(request_id,chat_id)).fetchone(): raise ValueError('Request is not in this chat')
                for key,value in u.items(): self.db.execute(f'UPDATE service_requests SET {key}=? WHERE id=? AND chat_id=?',(value,request_id,chat_id))
                self.db.execute('UPDATE service_requests SET source_message_id=?,updated_at=? WHERE id=?',(source_message_id,now(),request_id))
        return self.context(chat_id)

    def handoff(self, chat_id, key, reason, consent, summary, status, *, card_status='pending', file_status='pending', transcript_path=None, source_message_ids=None, trigger=None, recommended_manager_action=None):
        with self.db:
            self.db.execute(
                'INSERT OR IGNORE INTO handoffs(chat_id,handoff_key,reason,client_consent,summary,status,created_at,card_status,file_status,transcript_path,source_message_ids,trigger,recommended_manager_action,updated_at) '
                'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (chat_id,key,reason,consent,summary,status,now(),card_status,file_status,transcript_path,json.dumps(source_message_ids or []),trigger,recommended_manager_action,now()),
            )
        return self.rows('SELECT * FROM handoffs WHERE chat_id=? AND handoff_key=?',(chat_id,key))[0]

    def update_handoff(self, chat_id, key, **fields):
        allowed={'status','card_status','file_status','transcript_path','source_message_ids','trigger','recommended_manager_action','summary','reason'}
        if set(fields)-allowed:
            raise ValueError('Unsupported handoff update field')
        if 'source_message_ids' in fields and not isinstance(fields['source_message_ids'], str):
            fields['source_message_ids']=json.dumps(fields['source_message_ids'])
        fields['updated_at']=now()
        with self.db:
            for k, v in fields.items():
                self.db.execute(f'UPDATE handoffs SET {k}=? WHERE chat_id=? AND handoff_key=?',(v,chat_id,key))
        rows=self.rows('SELECT * FROM handoffs WHERE chat_id=? AND handoff_key=?',(chat_id,key))
        return rows[0] if rows else None
