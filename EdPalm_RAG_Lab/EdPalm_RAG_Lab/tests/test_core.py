import numpy as np
import pytest
import json
import sqlite3
import raglab.core as core
from raglab.core import normalize, sanitize


def test_normalize_returns_unit_rows():
    out = normalize([[3, 4], [1, 0]])
    assert np.allclose(np.linalg.norm(out, axis=1), [1, 1])
    assert out.dtype == np.float32


def test_normalize_rejects_invalid_vectors():
    with pytest.raises(ValueError):
        normalize([[0, 0]])
    with pytest.raises(ValueError):
        normalize([[np.nan, 1]])


def test_sanitize_rejects_secrets_and_redacts_contacts():
    with pytest.raises(ValueError):
        sanitize('мой пароль: secret123')
    assert '[email удалён]' in sanitize('Напишите me@example.org')
    assert '[телефон удалён]' in sanitize('+7 999 123-45-67')


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('Unit tests must not access the external API')
    monkeypatch.setattr(core.requests, 'post', forbidden)


def chunk(cid, answer='Ответ'):
    situation = f'Ситуация {cid}'
    return dict(id=cid, title=f'Заголовок {cid}', topic='test', situation=situation,
                typical_answer=answer, text=f'Типовая ситуация: {situation}\n\nТипичный ответ: {answer}',
                tags=['тест'], retrieval_mode='semantic', scope={'grades': [], 'markets': ['RU']})


class FakeClient:
    base = 'https://route-one.invalid/v1'

    def __init__(self, alias='provider-alias', dimension=2):
        self.alias, self.dimension, self.calls = alias, dimension, []

    def embed(self, texts, model, use_cache=True):
        self.calls.append(list(texts))
        vectors = [[float(i + j + 1) for j in range(self.dimension)] for i in range(len(texts))]
        return core.normalize(vectors), dict(api_ms=0., cache_hit=False, tokens=len(texts),
            requests=1, errors=0, response_models=[self.alias], usage_supported=True)


@pytest.fixture
def index_env(monkeypatch, tmp_path):
    current = [chunk('A'), chunk('B')]
    path = tmp_path / 'index.sqlite3'
    monkeypatch.setattr(core, 'index_path', lambda m, v: path)
    monkeypatch.setattr(core, 'load_chunks', lambda include_explicit=False: list(current))
    monkeypatch.setenv('EMBEDDING_BASE_URL', FakeClient.base)
    return current, path, FakeClient()


def test_public_license_preserved():
    text = 'Л035-01298-77/00179932, ИНН 9718072880, Л035-01298-77; +7 999 123-45-67'
    result = sanitize(text)
    assert 'Л035-01298-77/00179932' in result and '9718072880' in result
    assert 'Л035-01298-77;' in result and '[телефон удалён]' in result


@pytest.mark.parametrize('matrix', [[], [[]], [[0, 0]], [[np.nan, 1]], [[np.inf, 1]],
    [['1', '2']], [[True]], [[1], [1, 2]], [1, 2]])
def test_invalid_matrices(matrix):
    with pytest.raises(ValueError):
        normalize(matrix)


def test_normalize_extreme_finite_values():
    out = normalize([[1e308, 1e308], [1e-300, 1e-300]])
    assert np.isfinite(out).all()
    np.testing.assert_allclose(np.linalg.norm(out, axis=1), 1, atol=1e-6)


def test_response_reordered_and_alias():
    payload = dict(model='provider-alias', data=[{'index': 1, 'embedding': [0, 2]},
        {'index': 0, 'embedding': [3, 0]}], usage={'total_tokens': 4})
    vectors, actual, tokens = core.validate_response(payload, 2)
    np.testing.assert_array_equal(vectors, [[1, 0], [0, 1]])
    assert actual == 'provider-alias' and tokens == 4


@pytest.mark.parametrize('payload', [None, [], {}, {'model': 'm', 'data': None},
    {'model': 'm', 'data': [{'index': True, 'embedding': [1]}]},
    {'model': 'm', 'data': [{'index': 1, 'embedding': [1]}]},
    {'model': 'm', 'data': [{'index': 0, 'embedding': ['1']}]},
    {'model': 'm', 'data': [{'index': 0, 'embedding': [True]}]},
    {'model': 'm', 'data': [{'index': 0, 'embedding': [0]}]},
    {'model': 'm', 'data': [{'index': 0, 'embedding': [float('inf')]}]},
    {'model': 'm', 'data': [{'index': 0, 'embedding': [1]}], 'usage': {'total_tokens': -1}},
    {'model': 'm', 'data': [{'index': 0, 'embedding': [1]}], 'usage': {'total_tokens': True}},
    {'data': [{'index': 0, 'embedding': [1]}]},
])
def test_malformed_responses(payload):
    with pytest.raises(ValueError):
        core.validate_response(payload, 1)


def test_duplicate_response_indices():
    with pytest.raises(ValueError):
        core.validate_response(dict(model='m', data=[{'index': 0, 'embedding': [1]}] * 2), 2)


def test_incremental_index(index_env):
    current, path, client = index_env
    first = core.build_index('m', 'A', client)
    assert first['recomputed'] == 2
    with sqlite3.connect(path) as db:
        original = db.execute('SELECT created_at,vector FROM vectors WHERE id="A"').fetchone()
    again = core.build_index('m', 'A', client)
    assert again['recomputed'] == 0 and again['reused'] == 2 and len(client.calls) == 1
    current[1] = chunk('B', 'Новый ответ')
    changed = core.build_index('m', 'A', client)
    assert changed['recomputed'] == 1 and len(client.calls[-1]) == 1
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT created_at,vector FROM vectors WHERE id="A"').fetchone() == original
    chunks, vectors = core.load_index('m', 'A')
    assert chunks == current and vectors.shape == (2, 2)


def test_metadata_update_and_stale_removal(index_env):
    current, path, client = index_env
    core.build_index('m', 'B', client)
    current[0]['topic'] = 'new-topic'
    current.pop()
    result = core.build_index('m', 'B', client)
    assert result['recomputed'] == 0 and result['reused'] == 1
    chunks, vectors = core.load_index('m', 'B')
    assert chunks[0]['topic'] == 'new-topic' and vectors.shape == (1, 2)


def test_index_route_isolation(index_env, monkeypatch):
    _, _, client = index_env
    core.build_index('m', 'A', client)
    monkeypatch.setenv('EMBEDDING_BASE_URL', 'https://another.invalid/v1')
    with pytest.raises(ValueError, match='another embedding route'):
        core.load_index('m', 'A')


@pytest.mark.parametrize('mutation', ['dimension', 'hash', 'metadata', 'zero', 'nan', 'swapped'])
def test_index_corruption(index_env, mutation):
    _, path, client = index_env
    core.build_index('m', 'A', client)
    with sqlite3.connect(path) as db:
        if mutation in ('dimension', 'hash', 'metadata'):
            value = {'dimension': 999, 'hash': 'bad', 'metadata': '{}'}[mutation]
            db.execute(f'UPDATE vectors SET {mutation}=? WHERE id="A"', (value,))
        elif mutation == 'swapped':
            blobs = db.execute('SELECT vector FROM vectors ORDER BY id').fetchall()
            db.execute('UPDATE vectors SET vector=? WHERE id="A"', (blobs[1][0],))
            db.execute('UPDATE vectors SET vector=? WHERE id="B"', (blobs[0][0],))
        else:
            vector = [0., 0.] if mutation == 'zero' else [np.nan, 1.]
            db.execute('UPDATE vectors SET vector=? WHERE id="A"', (np.asarray(vector, dtype=np.float32).tobytes(),))
    with pytest.raises(ValueError):
        core.load_index('m', 'A')


def test_corpus_change_requires_rebuild(index_env):
    current, _, client = index_env
    core.build_index('m', 'A', client)
    current[0]['topic'] = 'changed'
    with pytest.raises(ValueError, match='corpus changed'):
        core.load_index('m', 'A')


def test_incremental_alias_drift_rejected(index_env):
    current, _, client = index_env
    core.build_index('m', 'A', client)
    current[1] = chunk('B', 'Новый ответ')
    client.alias = 'other-alias'
    with pytest.raises(ValueError, match='Response model changed'):
        core.build_index('m', 'A', client)


@pytest.fixture
def cache_env(monkeypatch, tmp_path):
    monkeypatch.setenv('EMBEDDING_BASE_URL', FakeClient.base)
    client = core.EmbeddingClient(tmp_path / 'cache.sqlite3')
    fake = FakeClient()
    monkeypatch.setattr(core.EmbeddingClient, '_request', lambda self, texts, model: fake.embed(texts, model))
    return client, fake


def test_cache_dedup_privacy_route_model_isolation(cache_env, monkeypatch):
    client, fake = cache_env
    text = 'Контакт me@example.org'
    vectors, stats = client.embed([text, text], 'm')
    assert vectors.shape == (2, 2) and stats['redacted'] and len(fake.calls[0]) == 1
    assert 'me@example.org' not in fake.calls[0][0]
    _, stats = client.embed([text], 'm')
    assert stats['cache_hit'] and stats['response_models'] == ['provider-alias']
    assert len(fake.calls) == 1
    client.embed([text], 'm2')
    monkeypatch.setenv('EMBEDDING_BASE_URL', 'https://another.invalid/v1')
    core.EmbeddingClient(client.cache_path).embed([text], 'm')
    assert len(fake.calls) == 3
    assert b'me@example.org' not in client.cache_path.read_bytes()


@pytest.mark.parametrize('field', ['dimension', 'vector'])
def test_corrupt_cache_rejected(cache_env, field):
    client, fake = cache_env
    client.embed(['question'], 'm')
    with sqlite3.connect(client.cache_path) as db:
        db.execute(f'UPDATE cache SET {field}=?', (999 if field == 'dimension' else b'corrupt',))
    with pytest.raises(ValueError):
        client.embed(['question'], 'm')
    assert len(fake.calls) == 1


def test_mixed_cache_and_live_alias_rejected(cache_env):
    client, fake = cache_env
    client.embed(['cached'], 'm')
    fake.alias = 'other-alias'
    with pytest.raises(ValueError, match='response model changed'):
        client.embed(['cached', 'new'], 'm')


def test_legacy_cache_without_identity_is_miss(cache_env):
    client, fake = cache_env
    client.embed(['question'], 'm')
    with sqlite3.connect(client.cache_path) as db:
        db.execute('DELETE FROM cache_identity')
    _, stats = client.embed(['question'], 'm')
    assert not stats['cache_hit'] and len(fake.calls) == 2


def test_secret_rejection_and_retry_ledger(monkeypatch, tmp_path):
    monkeypatch.setattr(core, 'ROOT', tmp_path)
    monkeypatch.setenv('EMBEDDING_API_KEY', 'test-secret-never-log')
    client = core.EmbeddingClient(tmp_path / 'cache.sqlite3')
    calls = []
    def fail(*args, **kwargs):
        calls.append(kwargs)
        raise core.requests.ConnectionError('test-secret-never-log sensitive body')
    monkeypatch.setattr(core.requests, 'post', fail)
    monkeypatch.setattr(core.time, 'sleep', lambda _: None)
    with pytest.raises(ValueError):
        client.embed(['api_key=never-send-this'], 'm')
    assert not calls
    with pytest.raises(RuntimeError) as error:
        client.embed(['PRIVATE INPUT TEXT'], 'm')
    assert len(calls) == 4 and all(c['allow_redirects'] is False for c in calls)
    ledger = (tmp_path / 'reports/api_usage.jsonl').read_text()
    assert len(ledger.splitlines()) == 4
    for secret in ('PRIVATE INPUT TEXT', 'test-secret-never-log', 'sensitive body'):
        assert secret not in ledger and secret not in str(error.value)


@pytest.mark.parametrize('blob,dim', [(np.ones(2, dtype=np.float32).tobytes(), 3),
    (np.zeros(2, dtype=np.float32).tobytes(), 2), (b'bad', 1)])
def test_decode_vector_invalid(blob, dim):
    with pytest.raises(ValueError):
        core.decode_vector(blob, dim)


def test_index_provider_identity_for_query_guard(index_env, cache_env):
    _, _, builder = index_env
    core.build_index('m', 'A', builder)
    actual = core.index_response_models('m', 'A')
    assert actual == ['provider-alias']
    client, fake = cache_env
    query, stats = client.embed(['question'], 'm')
    _, corpus = core.load_index('m', 'A')
    assert query.shape[1] == corpus.shape[1] and stats['response_models'] == actual
    fake.alias = 'different-provider-model'
    query, stats = client.embed(['another question'], 'm')
    assert query.shape[1] == corpus.shape[1]
    assert stats['response_models'] != actual  # Search must reject this despite matching dimensions.


@pytest.mark.parametrize('value', ['null', '[]', '["one","two"]', '[null]', '[""]', 'broken-json'])
def test_invalid_index_provider_identity(index_env, value):
    _, path, client = index_env
    core.build_index('m', 'A', client)
    with sqlite3.connect(path) as db:
        db.execute('UPDATE index_metadata SET value=? WHERE key="response_models"', (value,))
    with pytest.raises(ValueError, match='identity'):
        core.index_response_models('m', 'A')


def test_identity_accessor_rejects_wrong_route(index_env, monkeypatch):
    _, _, client = index_env
    core.build_index('m', 'A', client)
    monkeypatch.setenv('EMBEDDING_BASE_URL', 'https://another.invalid/v1')
    with pytest.raises(ValueError, match='identity mismatch'):
        core.index_response_models('m', 'A')
