"""Local API and genuine projection checks; outbound embedding is forbidden."""
import json
import sqlite3
from unittest.mock import Mock

import numpy as np
import pytest
from fastapi.testclient import TestClient

import raglab.app as web
import raglab.visualization as viz
from raglab import core


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(web, 'DB_PATH', tmp_path / 'reviews.sqlite3')
    monkeypatch.setattr(core.EmbeddingClient, 'embed', Mock(side_effect=AssertionError('No live API allowed')))
    fake = Mock()
    fake.search.return_value = {'results': [{'id': 'PR001', 'score': .8, 'cosine': .8, 'lexical_score': None,
                                           'chunk': {'id': 'PR001', 'text': '<script>test</script>', 'topic': 'learning'}}],
                                'query_vector': [1., 0., 0.],
                                'timing': {'api_ms': 0, 'local_ms': 1, 'total_ms': 1, 'cache_hit': True}}
    monkeypatch.setattr(web, 'engine', lambda: fake)
    monkeypatch.setattr(web, 'load_index', lambda *args: ([], np.empty((0, 3))))
    with TestClient(web.app) as session:
        session.headers['X-Lab-Token'] = web.TOKEN
        yield session, fake


def request_body(method='vector', **extra):
    return dict(query='Как устроено обучение?', context='', configs=[{'model': core.models()[0], 'variant': 'A', 'method': method, 'k': 5}], **extra)


def test_routes_and_methods(client):
    session, _ = client
    assert session.get('/').status_code == 200
    assert session.get('/map').status_code == 200
    assert '/api/plotly.js' in session.get('/').text
    assert session.get('/api/config').json()['methods'] == ['fts', 'vector', 'hybrid']
    assert session.post('/api/search', json=request_body('cosine')).status_code == 400
    assert session.post('/api/search', json=request_body(), headers={'X-Lab-Token': 'invalid'}).status_code == 403
    assert session.get('/api/config', headers={'host': 'untrusted.example'}).status_code == 403


def test_empty_context_and_empty_review_note(client):
    session, fake = client
    response = session.post('/api/search', json=request_body())
    assert response.status_code == 200
    run = response.json()
    assert fake.search.call_args.kwargs['context'] == ''
    assert 'query_vector' not in run['comparisons'][0]['response']
    saved = session.post('/api/reviews', json={'run_id': run['run_id'], 'labels': {'0:PR001': 'relevant'}, 'note': ''})
    assert saved.status_code == 200
    with sqlite3.connect(web.DB_PATH) as db:
        assert db.execute('SELECT note FROM reviews').fetchone()[0] == ''
        assert len(json.loads(db.execute('SELECT payload FROM runs').fetchone()[0])['comparisons'][0]['response']['query_vector']) == 3
    assert session.post('/api/reviews', json={'run_id': run['run_id'], 'labels': {'0:UNKNOWN': 'relevant'}}).status_code == 400


def test_sanitization_missing_index_and_fts(client, monkeypatch):
    session, fake = client
    body = request_body(); body['query'] = 'Обучение test@example.com'
    response = session.post('/api/search', json=body)
    assert response.status_code == 200
    assert 'test@example.com' not in json.dumps(response.json())
    body['query'] = 'password=supersecret'
    assert session.post('/api/search', json=body).status_code == 400
    fake.reset_mock()
    monkeypatch.setattr(web, 'load_index', Mock(side_effect=FileNotFoundError('missing')))
    response = session.post('/api/search', json=request_body()).json()
    assert 'error' in response['comparisons'][0]
    fake.search.assert_not_called()
    assert session.post('/api/search', json=request_body('fts')).status_code == 200
    fake.search.assert_called_once()


def test_actual_projection_and_standalone(client, monkeypatch, tmp_path):
    session, _ = client
    rng = np.random.default_rng(42)
    matrix = core.normalize(rng.normal(size=(12, 3)))
    chunks = [{'id': f'T{i:02}', 'text': f'Chunk {i} </script>', 'title': f'Item {i}', 'topic': f'topic{i % 3}'} for i in range(12)]
    monkeypatch.setattr(viz, 'PROJECTIONS', tmp_path)
    monkeypatch.setattr(viz, 'load_index', lambda *args: (chunks, matrix))
    model = core.models()[0]
    data, report = viz.build_projection(model, 'A')
    assert np.allclose(data['cosine'], np.clip(matrix @ matrix.T, -1, 1))
    assert report['dimension'] == 3
    assert np.isfinite(data['umap']).all()
    np.testing.assert_allclose(viz.project_query(model, 'A', matrix[0]), data['pca'][0], atol=1e-5)
    assert np.isfinite(viz.project_query(model, 'A', matrix[0], 'umap')).all()
    run = session.post('/api/search', json=request_body()).json()
    for method in ('pca', 'umap'):
        response = session.post('/api/project', json={'run_id': run['run_id'], 'side': 0, 'method': method})
        assert response.status_code == 200
        assert len(response.json()['xy']) == 2
        assert len(response.json()['points']) == len(chunks)
    output = viz.write_standalone([data], tmp_path / 'map.html').read_text(encoding='utf-8')
    assert '<script src=' not in output
    assert 'Chunk 0 </script>' not in output
    assert 'map-data' in output
    changed = matrix.copy(); changed[0] = matrix[1]
    monkeypatch.setattr(viz, 'load_index', lambda *args: (chunks, changed))
    with pytest.raises(ValueError, match='stale'):
        viz.load_projection(model, 'A')
