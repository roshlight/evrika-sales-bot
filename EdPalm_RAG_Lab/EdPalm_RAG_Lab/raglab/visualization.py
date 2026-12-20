"""Deterministic local projections and measured corpus diagnostics; never embeds."""
from __future__ import annotations

import hashlib
import json
import pickle
import re
from pathlib import Path

import numpy as np

from raglab.core import ROOT, load_index, models

PROJECTIONS = ROOT / 'reports' / 'projections'
SEED = 42


def _stem(model, variant):
    if model not in models() or variant not in ('A', 'B', 'C'):
        raise ValueError('Unknown model/variant')
    return hashlib.sha256(f'{model}/{variant}'.encode()).hexdigest()[:24]


def fingerprint(chunks, vectors):
    digest = hashlib.sha256()
    digest.update(json.dumps(chunks, sort_keys=True, ensure_ascii=False).encode())
    digest.update(np.ascontiguousarray(vectors, dtype=np.float32).tobytes())
    return digest.hexdigest()


def prefix(chunk):
    match = re.match(r'[^0-9]+', chunk['id'])
    return match.group() if match else chunk['id']


def quality_report(chunks, vectors):
    """Candidate flags are descriptive heuristics, not editorial judgments."""
    vectors = np.asarray(vectors, dtype=np.float32)
    vectors = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
    cosine = np.clip(vectors @ vectors.T, -1, 1)
    ranked = cosine.copy()
    np.fill_diagonal(ranked, -np.inf)
    n = len(chunks)
    count = min(5, n - 1)
    order = np.argsort(-ranked, axis=1, kind='stable')[:, :count]
    top_mean = np.take_along_axis(cosine, order, axis=1).mean(axis=1)
    cutoff = float(np.quantile(top_mean, .05))
    hubs = np.bincount(order.ravel(), minlength=n)
    hub_cutoff = float(np.quantile(hubs, .95))
    exact = {}
    for chunk in chunks:
        exact.setdefault(' '.join(chunk['text'].split()), []).append(chunk['id'])
    duplicates = [{'ids': [chunks[i]['id'], chunks[j]['id']], 'cosine': float(cosine[i, j])}
                  for i in range(n) for j in range(i + 1, n) if cosine[i, j] >= .95]
    diagnostics = []
    for i, chunk in enumerate(chunks):
        neighbors = [{'id': chunks[j]['id'], 'topic': chunks[j].get('topic', ''),
                      'prefix': prefix(chunks[j]), 'cosine': float(cosine[i, j])}
                     for j in order[i]]
        topics = {item['topic'] for item in neighbors}
        cross_prefix = sum(item['prefix'] != prefix(chunk) for item in neighbors)
        diagnostics.append({'id': chunk['id'], 'topic': chunk.get('topic', ''),
                            'mean_top5_cosine': float(top_mean[i]), 'top5_occurrences': int(hubs[i]),
                            'neighbor_topics': len(topics), 'cross_prefix_neighbors': cross_prefix,
                            'outlier_candidate': bool(top_mean[i] <= cutoff),
                            'broad_chunk_candidate': bool(hubs[i] >= hub_cutoff and len(topics) >= 3),
                            'cross_topic_candidate': bool(len(topics) >= 3 and cross_prefix >= 2),
                            'neighbors': neighbors})
    return {'count': n, 'dimension': vectors.shape[1], 'method': 'Cosine in original normalized embedding space',
            'thresholds': {'near_duplicate_cosine': .95, 'outlier_top5_mean_p05': cutoff,
                           'hub_top5_occurrences_p95': hub_cutoff},
            'caveat': 'Candidates require human review. Different topic labels do not establish a defect. '
                      'Broad chunks: top 5% neighbor frequency and at least 3 neighbor topics. '
                      'Cross-topic: at least 3 neighbor topics and 2 neighbors with a different ID prefix. '
                      'No source content or vectors were removed or changed.',
            'exact_text_duplicates': [ids for ids in exact.values() if len(ids) > 1],
            'near_duplicates': duplicates, 'chunks': diagnostics}


def build_projection(model, variant, output_dir=None):
    """Fit actual PCA/UMAP once and save both transforms and full-D fingerprints."""
    from sklearn.decomposition import PCA
    from umap import UMAP

    chunks, vectors = load_index(model, variant)
    if len(chunks) < 4 or vectors.shape[1] < 2:
        raise ValueError('Projection requires at least four chunks and two dimensions')
    target = Path(output_dir or PROJECTIONS)
    target.mkdir(parents=True, exist_ok=True)
    stem = _stem(model, variant)
    pca = PCA(n_components=2, svd_solver='full', random_state=SEED)
    pca_xy = pca.fit_transform(vectors)
    reducer = UMAP(n_components=2, n_neighbors=min(15, len(chunks) - 1), min_dist=.1,
                   metric='cosine', random_state=SEED, transform_seed=SEED, n_jobs=1)
    umap_xy = reducer.fit_transform(vectors)
    cosine = np.clip(vectors @ vectors.T, -1, 1)
    data = {'model': model, 'variant': variant, 'fingerprint': fingerprint(chunks, vectors),
            'seed': SEED, 'dimension': int(vectors.shape[1]), 'chunks': chunks,
            'pca': pca_xy.tolist(), 'umap': umap_xy.tolist(),
            'cosine': cosine.tolist(), 'explained_variance_ratio': pca.explained_variance_ratio_.tolist(),
            'parameters': {'pca_solver': 'full', 'umap_metric': 'cosine',
                           'umap_neighbors': min(15, len(chunks) - 1), 'umap_min_dist': .1}}
    # Reducers are trusted, locally generated artifacts; never accept uploaded pickle files.
    np.savez_compressed(target / f'{stem}.pca.npz', mean=pca.mean_, components=pca.components_)
    with (target / f'{stem}.umap.pkl').open('wb') as stream:
        pickle.dump(reducer, stream, protocol=pickle.HIGHEST_PROTOCOL)
    (target / f'{stem}.json').write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    report = quality_report(chunks, vectors)
    report.update(model=model, variant=variant, fingerprint=data['fingerprint'])
    (target / f'{stem}.quality.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return data, report


def load_projection(model, variant):
    path = PROJECTIONS / f'{_stem(model, variant)}.json'
    if not path.exists():
        raise FileNotFoundError('Projection unavailable. Run python -m scripts.visualize_embeddings after building indexes.')
    data = json.loads(path.read_text(encoding='utf-8'))
    chunks, vectors = load_index(model, variant)
    if data['fingerprint'] != fingerprint(chunks, vectors):
        raise ValueError('Projection is stale; rerun python -m scripts.visualize_embeddings')
    return data


def project_query(model, variant, vector, method='pca'):
    if method not in ('pca', 'umap'):
        raise ValueError('Unknown projection method')
    data = load_projection(model, variant)
    vector = np.asarray(vector, dtype=np.float32).reshape(1, -1)
    if vector.shape[1] != data['dimension'] or not np.isfinite(vector).all():
        raise ValueError('Query vector dimension mismatch')
    norm = np.linalg.norm(vector)
    if norm == 0:
        raise ValueError('Query vector is zero')
    vector /= norm
    stem = _stem(model, variant)
    if method == 'pca':
        with np.load(PROJECTIONS / f'{stem}.pca.npz', allow_pickle=False) as pca:
            xy = (vector - pca['mean']) @ pca['components'].T
    else:
        with (PROJECTIONS / f'{stem}.umap.pkl').open('rb') as stream:
            reducer = pickle.load(stream)
        xy = reducer.transform(vector)
    return xy[0].tolist()


def write_standalone(datasets, path):
    """One HTML file, including Plotly and corpus data, works without a network."""
    from plotly.offline import get_plotlyjs

    static = ROOT / 'static'
    payload = json.dumps(datasets, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    html = (static / 'map.html').read_text(encoding='utf-8')
    html = html.replace('<link rel="stylesheet" href="/static/style.css">',
                        '<style>' + (static / 'style.css').read_text(encoding='utf-8') + '</style>')
    html = html.replace('<script src="/api/plotly.js"></script>', '<script>' + get_plotlyjs() + '</script>')
    html = html.replace('<script src="/static/map.js" defer></script>',
                        '<script id="map-data" type="application/json">' + payload + '</script><script>'
                        + (static / 'map.js').read_text(encoding='utf-8') + '</script>')
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding='utf-8')
    return path
