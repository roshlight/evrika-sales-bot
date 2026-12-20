"""Deterministic FTS5, exact cosine and reciprocal-rank fusion retrieval.

No scope is inferred from answer text. An absent/empty/``any`` scope is universal.
FTS uses Unicode words (including Russian), ё→е, and no optional stemmer so that
installing an unrelated library cannot silently change an experiment.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import time
from pathlib import Path

import numpy as np

from raglab import core

TOKENIZER_VERSION = 'unicode-words-yo-v1'
RRF_CONSTANT = 60
FILTER_FIELDS = {
    'grade': ('grades', 'grade'), 'market': ('markets', 'market'),
    'country': ('countries', 'country'),
    'academic_year': ('academic_year', 'academic_years'),
    'tariff': ('tariffs', 'tariff'),
}
UNIVERSAL = {'', 'any', 'all', '*', 'все', 'любой'}


def tokenize(text):
    return re.findall(r'[^\W_]+', str(text).casefold().replace('ё', 'е'), re.UNICODE)


def compose_query(query, context=''):
    text = '\n'.join(s.strip() for s in (context, query) if s.strip())
    return core.sanitize(text) if text else ''


def _values(value):
    if value is None:
        return set()
    if not isinstance(value, (list, tuple, set)):
        value = [value]
    return {str(v).strip().casefold() for v in value}


def applicable(chunk, filters=None):
    """Only explicit structured restrictions can exclude a chunk.

    Country and market are separate dimensions; neither is guessed from the other.
    A list filter means any of its values. Unknown filter keys are rejected.
    """
    filters = filters or {}
    unknown = set(filters) - set(FILTER_FIELDS)
    if unknown:
        raise ValueError('Unknown applicability filter: ' + ', '.join(sorted(unknown)))
    scope = chunk.get('scope') or {}
    for key, requested in filters.items():
        wanted = _values(requested)
        if not wanted or wanted & UNIVERSAL:
            continue
        for alias in FILTER_FIELDS[key]:
            if alias in scope:
                allowed = _values(scope[alias])
                break
            if alias in chunk:
                allowed = _values(chunk[alias])
                break
        else:
            allowed = set()
        if allowed and not allowed & UNIVERSAL and not allowed & wanted:
            return False
    return True


class SearchEngine:
    def __init__(self, chunks=None, client=None, fts_path=None, index_loader=None, identity_loader=None):
        self.chunks = sorted(core.load_chunks() if chunks is None else chunks, key=lambda c: c['id'])
        if len({c['id'] for c in self.chunks}) != len(self.chunks):
            raise ValueError('Duplicate chunk IDs')
        self.by_id = {c['id']: c for c in self.chunks}
        self.client = client
        self.index_loader = index_loader or core.load_index
        # Production corpus vectors always retain their manifest identity.
        # Injected loaders may supply identities or opt out for synthetic vectors.
        self.identity_loader = (identity_loader if identity_loader is not None else
                                core.index_response_models if self.index_loader is core.load_index else None)
        self._indexes = {}
        self._index_identities = {}
        self._query_vectors = {}
        self.fts_path = str(fts_path or core.ROOT / 'indexes' / 'fts.sqlite3')
        if self.fts_path != ':memory:':
            Path(self.fts_path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.fts_path, check_same_thread=False)
        self.db.execute('CREATE TABLE IF NOT EXISTS fts_state (key TEXT PRIMARY KEY, value TEXT)')
        self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS documents USING fts5(id UNINDEXED, variant UNINDEXED, body, tokenize='unicode61 remove_diacritics 2')")
        documents = [(c['id'], v, ' '.join(tokenize(core.representation(c, v))))
                     for v in ('A', 'B', 'C') for c in self.chunks]
        fingerprint = hashlib.sha256(json.dumps([TOKENIZER_VERSION, documents], ensure_ascii=False).encode()).hexdigest()
        previous = self.db.execute("SELECT value FROM fts_state WHERE key='fingerprint'").fetchone()
        if not previous or previous[0] != fingerprint:
            with self.db:
                self.db.execute('DELETE FROM documents')
                self.db.executemany('INSERT INTO documents(id,variant,body) VALUES (?,?,?)', documents)
                self.db.execute("INSERT OR REPLACE INTO fts_state VALUES ('fingerprint', ?)", (fingerprint,))
        self.fingerprint = fingerprint

    def close(self):
        self.db.close()

    def _index(self, model, variant):
        key = (model, variant)
        if key not in self._indexes:
            chunks, vectors = self.index_loader(model, variant)
            vectors = core.normalize(vectors)
            if len(chunks) != len(vectors) or len({c['id'] for c in chunks}) != len(chunks):
                raise ValueError('Invalid index rows')
            if {c['id'] for c in chunks} != set(self.by_id):
                raise ValueError('Vector index corpus differs from FTS corpus; rebuild indexes')
            if self.identity_loader is not None:
                self._index_identities[key] = self._identity(self.identity_loader(model, variant), 'Index')
            self._indexes[key] = (chunks, vectors)
        return self._indexes[key]

    @staticmethod
    def _identity(response_models, source):
        if (not isinstance(response_models, (list, tuple)) or len(response_models) != 1 or
                not isinstance(response_models[0], str) or len(response_models[0]) > 200 or
                not re.fullmatch(r'[A-Za-z0-9_.:/-]+', response_models[0])):
            raise ValueError(f'{source} response model identity missing or ambiguous')
        return tuple(response_models)

    def _embed(self, text, model):
        key = (model, text)
        if key in self._query_vectors:
            vector, identities = self._query_vectors[key]
            return vector, dict(api_ms=0.0, cache_hit=True, cache_source='memory', requests=0, tokens=0, errors=0,
                                response_models=list(identities))
        if self.client is None:
            self.client = core.EmbeddingClient()
        vectors, meta = self.client.embed([text], model)
        vector = core.normalize(vectors)[0]
        identities = meta.get('response_models', [])
        if self.identity_loader is not None:
            identities = self._identity(identities, 'Query')
        self._query_vectors[key] = (vector, tuple(identities))
        return vector, dict(meta, cache_source='persistent' if meta.get('cache_hit') else 'api')

    def search(self, query, context='', model='text-embedding-3-small', variant='A',
               method='hybrid', k=5, filters=None):
        started = time.perf_counter()
        if method not in ('fts', 'vector', 'hybrid') or variant not in ('A', 'B', 'C'):
            raise ValueError('Unknown retrieval method/variant')
        if isinstance(k, bool) or not isinstance(k, int) or k < 1:
            raise ValueError('k must be a positive integer')
        text = compose_query(query, context)
        eligible = {c['id'] for c in self.chunks if applicable(c, filters)}
        lexical = {}
        if method in ('fts', 'hybrid') and text and eligible:
            # Quoted tokens never pass FTS operators/punctuation through to SQLite.
            terms = list(dict.fromkeys(tokenize(text)))
            expression = ' OR '.join('"' + t + '"' for t in terms)
            if expression:
                rows = self.db.execute('SELECT id,bm25(documents) FROM documents WHERE documents MATCH ? AND variant=? ORDER BY bm25(documents),id', (expression, variant))
                lexical = {cid: -float(score) for cid, score in rows if cid in eligible}
        cosine = {}
        vector = None
        meta = dict(api_ms=0.0, cache_hit=None, cache_source='not_applicable', requests=0, tokens=0, errors=0)
        if method in ('vector', 'hybrid') and text and eligible:
            chunks, matrix = self._index(model, variant)
            vector, meta = self._embed(text, model)
            if self.identity_loader is not None:
                actual = self._identity(meta.get('response_models'), 'Query')
                if actual != self._index_identities[(model, variant)]:
                    raise ValueError('Query/index provider model identities differ; validate provider routing and rebuild compatible embeddings')
            if matrix.shape[1] != len(vector):
                raise ValueError('Query/index embedding dimensions differ')
            scores = matrix @ vector
            cosine = {c['id']: float(np.clip(s, -1, 1)) for c, s in zip(chunks, scores) if c['id'] in eligible}
        lex_order = sorted(lexical, key=lambda cid: (-lexical[cid], cid))
        vec_order = sorted(cosine, key=lambda cid: (-cosine[cid], cid))
        if method == 'fts':
            scores = lexical
        elif method == 'vector':
            scores = cosine
        else:
            scores = {}
            # Full eligible rankings: no arbitrary candidate cutoff before RRF.
            for ranking in (lex_order, vec_order):
                for rank, cid in enumerate(ranking, 1):
                    scores[cid] = scores.get(cid, 0.0) + 1.0 / (RRF_CONSTANT + rank)
        order = sorted(scores, key=lambda cid: (-scores[cid], cid))[:k]
        results = [dict(id=cid, score=scores[cid], cosine=cosine.get(cid),
                        lexical_score=lexical.get(cid), chunk=self.by_id[cid]) for cid in order]
        elapsed = (time.perf_counter() - started) * 1000
        api_ms = float(meta.get('api_ms', 0.0))
        return dict(results=results, query_vector=vector.tolist() if vector is not None else None,
                    timing=dict(api_ms=api_ms, local_ms=max(0.0, elapsed-api_ms), total_ms=elapsed,
                                cache_hit=meta.get('cache_hit'), cache_source=meta.get('cache_source')),
                    usage={key: meta.get(key, 0) for key in ('tokens', 'requests', 'errors')})


# Fixed before inspecting labels. These are conservative missing-fact heuristics,
# not proof of answer sufficiency; false positives/negatives are reported separately.
MISSING_FACT_PATTERNS = (
    r'\b(?:точн\w*|конкретн\w*)\s+(?:цен\w*|стоимост\w*|сумм\w*|дат\w*|врем\w*|расписан\w*)',
    r'\b(?:гарантиру\w*|гарантирован\w*)\b',
    r'\b(?:фамили\w*|имя)\s+(?:учител\w*|наставник\w*|преподавател\w*)',
    r'\b(?:api|модел\w*)\s+(?:эврик\w*|нейросет\w*)',
)
NO_ANSWER_RULE_VERSION = 'fixed-missing-facts-v1'


def abstention_features(record, response, method):
    results = response['results']
    score_key = 'lexical_score' if method == 'fts' else 'cosine'
    # Confidence belongs to the top returned item, not an unrelated best vector.
    confidence = results[0].get(score_key) if results else None
    text = compose_query(record['query'], record.get('context', '')).casefold().replace('ё', 'е')
    marker = any(re.search(pattern, text) for pattern in MISSING_FACT_PATTERNS)
    return dict(confidence=confidence, missing_fact_marker=marker, empty=not results)


def should_abstain(features, config):
    confidence = features['confidence']
    return bool(features['empty'] or confidence is None or
                confidence < config['threshold'] or
                (config.get('use_missing_fact_markers', False) and features['missing_fact_marker']))
