from app.storage.sqlite_store import SQLiteStore


def test_delivery_and_lead_columns_migrate_idempotently(tmp_path):
    path=tmp_path/'migration.sqlite3'
    store=SQLiteStore(path); store.close()
    store=SQLiteStore(path)
    delivery={row['name'] for row in store.rows('PRAGMA table_info(conversation_turns)')}
    state={row['name'] for row in store.rows('PRAGMA table_info(chat_state)')}
    assert {'sent_chunks','fragments_json'} <= delivery
    assert {'hold_notice_at','lead_temperature','lead_score','lead_urgency','lead_notes'} <= state
    store.close()
