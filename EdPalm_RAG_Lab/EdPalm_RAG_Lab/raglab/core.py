"""Validated embeddings, immutable corpus loading and incremental SQLite indexes."""
from pathlib import Path
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
from urllib.parse import urlsplit, urlunsplit
from datetime import datetime, timezone

import numpy as np
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'edpalm_rag_v1' / 'edpalm_rag_v1'
load_dotenv(ROOT / '.env')
API_LOCK = threading.Lock()
DEFAULT_BASE = 'https://api.a6api.vip/v1'


def embedding_base():
    value = os.getenv('EMBEDDING_BASE_URL', DEFAULT_BASE).rstrip('/')
    parsed = urlsplit(value)
    if parsed.scheme not in ('https', 'http') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('Embedding base URL must be a plain HTTP(S) route without credentials or query')
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path, '', ''))


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def load_chunks(include_explicit=False):
    chunks = [json.loads(line) for line in (SOURCE / 'rag_chunks.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    for c in chunks:
        if not isinstance(c, dict) or not isinstance(c.get('id'), str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', c['id']):
            raise ValueError('Invalid chunk ID')
        if any(not isinstance(c.get(k), str) or not c[k].strip() for k in ('text', 'situation', 'typical_answer', 'title', 'retrieval_mode')):
            raise ValueError('Missing chunk text or retrieval mode')
        if not isinstance(c.get('tags'), list) or any(not isinstance(t, str) for t in c['tags']):
            raise ValueError('Invalid chunk tags')
    if len({c['id'] for c in chunks}) != len(chunks):
        raise ValueError('Duplicate chunk IDs')
    for c in chunks:
        if c['text'] != f"Типовая ситуация: {c['situation']}\n\nТипичный ответ: {c['typical_answer']}":
            raise ValueError(f"Invalid text structure: {c['id']}")
    return sorted([c for c in chunks if include_explicit or c['retrieval_mode'] == 'semantic'], key=lambda c: c['id'])


def models():
    return list(dict.fromkeys([os.getenv('EMBEDDING_MODEL_PRIMARY', 'text-embedding-3-large'), os.getenv('EMBEDDING_MODEL_SECONDARY', 'text-embedding-3-small')]))


def representation(chunk, variant):
    if variant == 'A':
        return chunk['text']
    if variant == 'B':
        return chunk['situation']
    if variant == 'C':
        # Derived exclusively from published corpus labels, never evaluation queries.
        formulations = [chunk['title'] + '?'] + [f"Расскажите про {t.replace('_', ' ')}." for t in chunk['tags']]
        return chunk['situation'] + '\nВопросы клиента: ' + ' '.join(formulations) + '\n' + chunk['typical_answer']
    raise ValueError('Unknown variant')


def sanitize(text):
    """Reject secrets; remove common contacts/IDs before any external request.

    Heuristics cannot guarantee arbitrary names are recognized. UI requires already
    anonymized educational questions, and synthetic eval/corpus contain no customers.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError('Embedding input must contain nonempty text')
    if re.search(r'sk-[A-Za-z0-9_-]{16,}|Bearer\s+\S+|-----BEGIN .*PRIVATE KEY-----|(?:пароль|password|токен|token|api[_ -]?key|секрет)\s*[:=]\s*\S+', text, re.I):
        raise ValueError('Вопрос содержит похожий на секрет фрагмент. Удалите его.')
    # Protect complete public education-license identifiers, including their short
    # form, before phone matching can mistake a digit substring for a contact.
    licenses = []
    def protect(match):
        licenses.append(match.group())
        return f'\ue000{len(licenses)-1}\ue001'
    text = re.sub(r'(?<!\w)Л\d{3}-\d{5}-\d{2}(?:/\d{8})?(?!\d)', protect, text)
    text = re.sub(r'\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b', '[email удалён]', text)
    text = re.sub(r'(?<![\w/\-])(?:\+?7|8)[\s(-]*\d{3}[)\s-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}(?![\d/\-])', '[телефон удалён]', text)
    text = re.sub(r'(?<!\d)\d{4}\s+\d{6}(?!\d)', '[документ удалён]', text)
    text = re.sub(r'(?<!\d)(?:\d[ -]?){16}(?!\d)', '[номер удалён]', text)
    text = re.sub(r'\ue000(\d+)\ue001', lambda m: licenses[int(m[1])] if int(m[1]) < len(licenses) else '', text)
    return text


def normalize(vectors):
    try:
        a = np.asarray(vectors)
        if a.dtype.kind not in 'iuf':
            raise ValueError('Embedding values must be numbers')
        a = a.astype(np.float64)
    except (TypeError, OverflowError) as exc:
        raise ValueError('Invalid embedding matrix') from None
    if a.ndim != 2 or not np.isfinite(a).all() or min(a.shape) < 1:
        raise ValueError('Invalid embedding matrix')
    scale = np.max(np.abs(a), axis=1, keepdims=True)
    if (scale <= 0).any():
        raise ValueError('Zero embedding')
    a = a / scale
    return (a / np.linalg.norm(a, axis=1, keepdims=True)).astype(np.float32)


def decode_vector(blob, dimension):
    if type(dimension) is not int or dimension <= 0 or not isinstance(blob, bytes) or len(blob) != dimension * 4:
        raise ValueError('Stored vector dimension mismatch')
    return normalize([np.frombuffer(blob, dtype=np.float32)])[0]


def validate_response(payload, count):
    if not isinstance(payload, dict) or not isinstance(payload.get('data'), list) or len(payload['data']) != count:
        raise ValueError('Unexpected embedding response data')
    actual = payload.get('model')
    if not isinstance(actual, str) or not actual.strip() or len(actual) > 200 or not re.fullmatch(r'[A-Za-z0-9_.:/-]+', actual):
        raise ValueError('Missing or invalid response model')
    items = payload['data']
    if any(not isinstance(x, dict) or type(x.get('index')) is not int or not isinstance(x.get('embedding'), list) for x in items):
        raise ValueError('Malformed embedding item')
    items = sorted(items, key=lambda x: x['index'])
    if [x['index'] for x in items] != list(range(count)):
        raise ValueError('Unexpected embedding response indices')
    if any(any(type(v) not in (int, float) for v in x['embedding']) for x in items):
        raise ValueError('Non-numeric embedding value')
    vectors = normalize([x['embedding'] for x in items])
    usage = payload.get('usage')
    if usage is not None and (not isinstance(usage, dict) or type(usage.get('total_tokens')) is not int or usage['total_tokens'] < 0):
        raise ValueError('Malformed token usage')
    return vectors, actual, usage['total_tokens'] if usage is not None else 0


class EmbeddingClient:
    def __init__(self, cache_path=None):
        self.base = embedding_base()
        self.key = os.getenv('EMBEDDING_API_KEY', '')
        self.cache_path = Path(cache_path or ROOT / 'indexes' / 'embedding_cache.sqlite3')
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.cache_path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS cache (route TEXT, model TEXT, hash TEXT, dimension INTEGER, vector BLOB, created_at TEXT, PRIMARY KEY(route,model,hash))')
            db.execute('CREATE TABLE IF NOT EXISTS cache_identity (route TEXT, model TEXT, hash TEXT, response_model TEXT, vector_hash TEXT, PRIMARY KEY(route,model,hash))')

    def embed(self, texts, model, use_cache=True):
        if not isinstance(texts, list) or not texts:
            raise ValueError('Empty embedding input')
        if not isinstance(model, str) or not re.fullmatch(r'[A-Za-z0-9_.:/-]+', model):
            raise ValueError('Invalid embedding model')
        original = texts
        texts = [sanitize(t) for t in original]
        hashes = [digest(t) for t in texts]
        result = {}
        stats = dict(api_ms=0.0, cache_hit=True, tokens=0, requests=0, errors=0, redacted=texts != original, response_models=[], usage_supported=True)
        dimensions = set()
        with sqlite3.connect(self.cache_path) as db:
            if use_cache:
                for h in set(hashes):
                    row = db.execute('SELECT dimension,vector FROM cache WHERE route=? AND model=? AND hash=?', (self.base, model, h)).fetchone()
                    identity = db.execute('SELECT response_model,vector_hash FROM cache_identity WHERE route=? AND model=? AND hash=?', (self.base, model, h)).fetchone()
                    if row and identity:
                        if hashlib.sha256(row[1]).hexdigest() != identity[1]:
                            raise ValueError('Cache vector checksum mismatch')
                        result[h] = decode_vector(row[1], row[0])
                        dimensions.add(row[0])
                        stats['response_models'].append(identity[0])
            if len(dimensions) > 1 or len(set(stats['response_models'])) > 1:
                raise ValueError('Incompatible cached embedding dimensions or response models')
            missing = list(dict.fromkeys(h for h in hashes if h not in result))
            by_hash = dict(zip(hashes, texts))
            for start in range(0, len(missing), 16):
                batch = missing[start:start + 16]
                stats['cache_hit'] = False
                vectors, meta = self._request([by_hash[h] for h in batch], model)
                vectors = normalize(vectors)
                if len(vectors) != len(batch):
                    raise ValueError('Embedding batch size mismatch')
                dimensions.add(vectors.shape[1])
                stats['response_models'].extend(meta['response_models'])
                if len(dimensions) != 1 or len(set(stats['response_models'])) != 1:
                    raise ValueError('Embedding dimension or response model changed; rebuild cache and index')
                stats['usage_supported'] = stats['usage_supported'] and meta['usage_supported']
                for field in ('api_ms', 'tokens', 'requests', 'errors'):
                    stats[field] += meta[field]
                for h, v in zip(batch, vectors):
                    result[h] = v
                    db.execute('INSERT OR REPLACE INTO cache VALUES (?,?,?,?,?,?)', (self.base, model, h, len(v), v.tobytes(), now()))
                    db.execute('INSERT OR REPLACE INTO cache_identity VALUES (?,?,?,?,?)', (self.base, model, h, meta['response_models'][0], hashlib.sha256(v.tobytes()).hexdigest()))
                db.commit()
        stats['response_models'] = sorted(set(stats['response_models']))
        return normalize([result[h] for h in hashes]), stats

    def _request(self, texts, model):
        if not self.key:
            raise RuntimeError('EMBEDDING_API_KEY is not configured')
        stats = dict(api_ms=0.0, tokens=0, requests=0, errors=0, response_models=[], usage_supported=False)
        with API_LOCK:
            for attempt in range(4):
                started = time.perf_counter()
                status = None
                error = None
                response = None
                actual = None
                tokens = 0
                payload = None
                try:
                    response = requests.post(self.base + '/embeddings', headers={'Authorization': 'Bearer ' + self.key}, json={'model': model, 'input': texts, 'encoding_format': 'float'}, timeout=(15, 90), allow_redirects=False)
                    status = response.status_code
                    if status != 200:
                        raise RuntimeError(f'Embedding HTTP {status}')
                    payload = response.json()
                    vectors, actual, tokens = validate_response(payload, len(texts))
                except (requests.RequestException, ValueError, KeyError, TypeError, RuntimeError) as exc:
                    error = type(exc).__name__
                elapsed = (time.perf_counter() - started) * 1000
                stats['api_ms'] += elapsed
                stats['requests'] += 1
                record = dict(created_at=now(), model=model, response_model=actual, model_alias=actual != model if actual else None, route=self.base, batch_size=len(texts), api_ms=elapsed, http_status=status, error=error, tokens=tokens if error is None else None, usage_supported=(payload.get('usage') is not None) if error is None else None)
                ledger = ROOT / 'reports' / 'api_usage.jsonl'
                ledger.parent.mkdir(parents=True, exist_ok=True)
                with ledger.open('a', encoding='utf-8') as f:
                    f.write(json.dumps(record) + '\n')
                if error is None:
                    stats['tokens'] += tokens
                    stats['response_models'] = [actual]
                    stats['usage_supported'] = payload.get('usage') is not None
                    return vectors, stats
                stats['errors'] += 1
                retry = status is None or status in (408, 429, 500, 502, 503, 504)
                if not retry or attempt == 3:
                    raise RuntimeError(f'Embedding request failed: HTTP {status}, {error}; see sanitized API ledger') from None
                delay = min(2 ** attempt, 8)
                try:
                    delay = min(30, max(delay, float(response.headers.get('Retry-After', 0)))) if response is not None else delay
                except (ValueError, TypeError):
                    pass
                time.sleep(delay)


def index_path(model, variant):
    if model not in models() or not re.fullmatch(r'[A-Za-z0-9_.-]+', model) or model in ('.', '..') or variant not in ('A', 'B', 'C'):
        raise ValueError('Unknown model/variant')
    return ROOT / 'indexes' / f'{model}__{variant}.sqlite3'


def build_index(model, variant, client=None):
    started = time.perf_counter()
    client = client or EmbeddingClient()
    chunks = load_chunks()
    path = index_path(model, variant)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE IF NOT EXISTS vectors (id TEXT PRIMARY KEY, model TEXT, variant TEXT, dimension INTEGER, hash TEXT, metadata TEXT, created_at TEXT, vector BLOB, route TEXT)')
        db.execute('CREATE TABLE IF NOT EXISTS index_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        old_manifest = dict(db.execute('SELECT key,value FROM index_metadata'))
        existing = {r[0]: r for r in db.execute('SELECT id,model,variant,dimension,hash,metadata,created_at,vector,route FROM vectors')}
        unchanged = {}
        for c in chunks:
            row = existing.get(c['id'])
            if row and old_manifest.get('schema_version') == '2' and row[1:3] == (model, variant) and row[4] == digest(sanitize(representation(c, variant))) and row[8] == client.base:
                # Never reuse corrupt blobs merely because the input hash matches.
                vector = decode_vector(row[7], row[3])
                if row[3] != int(old_manifest['dimension']):
                    raise ValueError('Stored index dimension mismatch')
                unchanged[c['id']] = vector
        if old_manifest.get('schema_version') == '2' and old_manifest.get('rows_hash') != index_rows_hash(list(existing.values())):
            raise ValueError('Index checksum mismatch; restore or rebuild the index')
        changed = [c for c in chunks if c['id'] not in unchanged]
        vectors, stats = client.embed([representation(c, variant) for c in changed], model) if changed else ([], dict(api_ms=0, cache_hit=True, tokens=0, requests=0, errors=0))
        if changed:
            vectors = normalize(vectors)
            if len(vectors) != len(changed):
                raise ValueError('Embedding batch size mismatch')
        all_vectors = list(unchanged.values()) + list(vectors)
        if not all_vectors:
            raise ValueError('Cannot build empty index')
        dimension = normalize(all_vectors).shape[1]
        response_models = stats.get('response_models', [])
        if unchanged and response_models and old_manifest.get('response_models') != json.dumps(response_models):
            raise ValueError('Response model changed; rebuild the entire index')
        for c, vector in zip(changed, vectors):
            db.execute('INSERT OR REPLACE INTO vectors VALUES (?,?,?,?,?,?,?,?,?)', (c['id'], model, variant, len(vector), digest(sanitize(representation(c, variant))), json.dumps(c, ensure_ascii=False), now(), vector.tobytes(), client.base))
        # Metadata can change independently of indexed text, preserving vector date.
        for c in chunks:
            db.execute('UPDATE vectors SET metadata=? WHERE id=?', (json.dumps(c, ensure_ascii=False), c['id']))
        ids = {c['id'] for c in chunks}
        for cid in set(existing) - ids:
            db.execute('DELETE FROM vectors WHERE id=?', (cid,))
        rows = db.execute('SELECT id,model,variant,dimension,hash,metadata,created_at,vector,route FROM vectors ORDER BY id').fetchall()
        manifest = dict(schema_version='2', model=model, variant=variant, route=client.base, dimension=str(dimension), count=str(len(chunks)), rows_hash=index_rows_hash(rows), corpus_hash=corpus_hash(chunks), response_models=json.dumps(response_models) if response_models else old_manifest.get('response_models', '[]'))
        db.executemany('INSERT OR REPLACE INTO index_metadata VALUES (?,?)', manifest.items())
    return dict(model=model, variant=variant, dimension=dimension, corpus_hash=manifest['corpus_hash'], rows_hash=manifest['rows_hash'], count=len(chunks), recomputed=len(changed), reused=len(chunks)-len(changed), elapsed_ms=(time.perf_counter()-started)*1000, **stats)


def corpus_hash(chunks):
    return digest(json.dumps(sorted(chunks, key=lambda c: c['id']), ensure_ascii=False, sort_keys=True, separators=(',', ':')))


def index_rows_hash(rows):
    # Bind each ID, input hash, metadata, dimension, route and vector to its row.
    records = [list(r[:7]) + [hashlib.sha256(r[7]).hexdigest(), r[8]] for r in sorted(rows, key=lambda r: r[0])]
    return digest(json.dumps(records, ensure_ascii=False, separators=(',', ':')))


def index_response_models(model, variant):
    """Read the provider identity for comparison with embed() response_models.

    Call alongside load_index when loading corpus vectors, and retain the returned
    identity with those vectors. Matching dimensions alone cannot establish that
    query and corpus embeddings share the same provider model.
    """
    path = index_path(model, variant)
    if not path.exists():
        raise FileNotFoundError(f'Build index first: {path.name}')
    with sqlite3.connect(path) as db:
        try:
            manifest = dict(db.execute('SELECT key,value FROM index_metadata'))
        except sqlite3.OperationalError:
            raise ValueError('Index metadata missing; rebuild index') from None
    if (manifest.get('schema_version') != '2' or manifest.get('model') != model
            or manifest.get('variant') != variant or manifest.get('route') != embedding_base()):
        raise ValueError('Index model, variant or route identity mismatch')
    try:
        actual = json.loads(manifest.get('response_models', 'null'))
    except (ValueError, TypeError):
        raise ValueError('Invalid index response model identity') from None
    if (not isinstance(actual, list) or len(actual) != 1 or not isinstance(actual[0], str)
            or len(actual[0]) > 200 or not re.fullmatch(r'[A-Za-z0-9_.:/-]+', actual[0])):
        raise ValueError('Missing or ambiguous index response model identity; rebuild index')
    return actual


def load_index(model, variant):
    path = index_path(model, variant)
    if not path.exists():
        raise FileNotFoundError(f'Build index first: {path.name}')
    with sqlite3.connect(path) as db:
        rows = db.execute('SELECT id,model,variant,dimension,hash,metadata,created_at,vector,route FROM vectors ORDER BY id').fetchall()
        try:
            manifest = dict(db.execute('SELECT key,value FROM index_metadata'))
        except sqlite3.OperationalError:
            raise ValueError('Index metadata missing; rebuild index') from None
    if not rows:
        raise ValueError('Empty index')
    base = embedding_base()
    if manifest.get('route') != base or any(r[8] != base for r in rows):
        raise ValueError('Index belongs to another embedding route; rebuild and validate compatibility')
    if manifest.get('schema_version') != '2' or manifest.get('model') != model or manifest.get('variant') != variant or manifest.get('count') != str(len(rows)):
        raise ValueError('Invalid index metadata')
    chunks = load_chunks()
    if manifest.get('corpus_hash') != corpus_hash(chunks) or [c['id'] for c in chunks] != [r[0] for r in rows]:
        raise ValueError('Source corpus changed; rebuild index')
    if manifest.get('rows_hash') != index_rows_hash(rows):
        raise ValueError('Index checksum mismatch')
    vectors = []
    for c, r in zip(chunks, rows):
        if r[1:3] != (model, variant) or str(r[3]) != manifest.get('dimension') or r[4] != digest(sanitize(representation(c, variant))) or json.loads(r[5]) != c:
            raise ValueError('Index row metadata, dimension or input hash mismatch')
        vectors.append(decode_vector(r[7], r[3]))
    return chunks, normalize(vectors)
