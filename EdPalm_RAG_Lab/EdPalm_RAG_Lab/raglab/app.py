"""Loopback-only retrieval laboratory. No answer generation or corpus embedding."""
from __future__ import annotations

import json
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from raglab.core import ROOT, index_path, load_index, models, sanitize
from raglab.visualization import load_projection, project_query

app = FastAPI(title='EdPalm · Retrieval Lab', docs_url=None, redoc_url=None)
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')
TOKEN = secrets.token_urlsafe(32)
DB_PATH = ROOT / 'reports' / 'ui_reviews.sqlite3'
SEARCH_LOCK = threading.Lock()


@app.middleware('http')
async def local_only(request: Request, call_next):
    # Reject DNS rebinding/cross-origin writes; token is delivered only to local pages.
    host = request.url.hostname
    if host not in ('127.0.0.1', 'localhost', '::1', 'testserver'):
        return JSONResponse({'detail': 'Localhost access only'}, status_code=403)
    peer = request.client.host if request.client else ''
    if peer not in ('127.0.0.1', '::1', 'localhost', 'testclient'):
        return JSONResponse({'detail': 'Loopback clients only'}, status_code=403)
    if request.method == 'POST':
        if request.headers.get('x-lab-token') != TOKEN:
            return JSONResponse({'detail': 'Reload the local page before submitting'}, status_code=403)
        origin = request.headers.get('origin')
        if origin and origin != str(request.base_url).rstrip('/'):
            return JSONResponse({'detail': 'Cross-origin writes are disabled'}, status_code=403)
        try:
            if int(request.headers.get('content-length', '0')) > 150_000:
                return JSONResponse({'detail': 'Request too large'}, status_code=413)
        except ValueError:
            return JSONResponse({'detail': 'Invalid content length'}, status_code=400)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['Cache-Control'] = 'no-store'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'"
    return response


class Configuration(BaseModel):
    model: str
    variant: Literal['A', 'B', 'C'] = 'A'
    method: str = Field(default='hybrid', max_length=40)
    k: Literal[1, 3, 5, 8] = 5


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=6000)
    context: str = Field(default='', max_length=12000)
    filters: dict = Field(default_factory=dict)
    configs: list[Configuration] = Field(min_length=1, max_length=2)


class ReviewRequest(BaseModel):
    run_id: str = Field(min_length=1, max_length=80)
    labels: dict[str, Literal['relevant', 'partial', 'irrelevant', 'unjudged']]
    note: str = Field(default='', max_length=4000)


class ProjectionRequest(BaseModel):
    run_id: str = Field(min_length=1, max_length=80)
    side: int = Field(ge=0, le=1)
    method: Literal['pca', 'umap'] = 'pca'


@contextmanager
def database():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    try:
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, created_at TEXT, payload TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS reviews (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, created_at TEXT, labels TEXT, note TEXT)')
            yield db
    finally:
        db.close()


@lru_cache(maxsize=1)
def engine():
    from raglab.search import SearchEngine
    return SearchEngine()


def methods():
    return ['fts', 'vector', 'hybrid']


@app.get('/')
def home():
    return FileResponse(ROOT / 'static' / 'index.html')


@app.get('/map')
def map_page():
    return FileResponse(ROOT / 'static' / 'map.html')


@app.get('/api/config')
def configuration():
    indexes = []
    for model in models():
        for variant in ('A', 'B', 'C'):
            exists = index_path(model, variant).exists()
            indexes.append({'model': model, 'variant': variant, 'available': exists})
    return {'models': models(), 'variants': ['A', 'B', 'C'], 'methods': methods(),
            'ks': [1, 3, 5, 8], 'indexes': indexes, 'token': TOKEN}


@app.get('/api/plotly.js')
def plotly_js():
    from plotly.offline import get_plotlyjs
    return Response(get_plotlyjs(), media_type='application/javascript')


@app.get('/api/maps')
def maps():
    datasets, unavailable = [], []
    for model in models():
        for variant in ('A', 'B', 'C'):
            try:
                datasets.append(load_projection(model, variant))
            except (FileNotFoundError, ValueError, sqlite3.Error):
                unavailable.append({'model': model, 'variant': variant})
    return {'datasets': datasets, 'unavailable': unavailable}


def sanitized_filters(filters):
    result = {}
    for key, value in filters.items():
        if key not in ('grade', 'market', 'country', 'academic_year', 'tariff'):
            raise ValueError('Unknown filter field')
        if not isinstance(value, (str, int)) or isinstance(value, bool) or len(str(value)) > 120:
            raise ValueError('Invalid filter value')
        if str(value).strip():
            result[key] = sanitize(str(value).strip())
    return result


@app.post('/api/search')
def search(payload: SearchRequest):
    try:
        query = sanitize(payload.query).strip()
        context = sanitize(payload.context).strip() if payload.context.strip() else ''
        filters = sanitized_filters(payload.filters)
        if not query:
            raise ValueError('Enter a non-empty anonymized query')
        for config in payload.configs:
            if config.model not in models() or config.method not in methods():
                raise ValueError('Unknown model or retrieval method')
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    comparisons = []
    # Do not initialize a client/build indexes on startup. Existing retrieval entrypoint only.
    with SEARCH_LOCK:
        for config in payload.configs:
            record = {'config': config.model_dump()}
            try:
                if config.method != 'fts':
                    load_index(config.model, config.variant)  # fail before a paid query if missing
                record['response'] = engine().search(query=query, context=context, filters=filters, **config.model_dump())
            except FileNotFoundError:
                record['error'] = 'Index unavailable. Build the selected model/variant index first.'
            except (ImportError, RuntimeError, ValueError, sqlite3.Error):
                record['error'] = 'Retrieval unavailable. Check index compatibility and the sanitized API ledger.'
            comparisons.append(record)
    run_id = secrets.token_hex(16)
    saved = {'run_id': run_id, 'query': query, 'context': context, 'filters': filters,
             'redacted': query != payload.query.strip() or context != payload.context.strip(), 'comparisons': comparisons}
    with database() as db:
        db.execute('INSERT INTO runs VALUES (?,?,?)', (run_id, datetime.now(timezone.utc).isoformat(), json.dumps(saved, ensure_ascii=False)))
    # Keep query vectors local; projection endpoint uses the saved server-side result.
    public = json.loads(json.dumps(saved))
    for record in public['comparisons']:
        if 'response' in record:
            record['response'].pop('query_vector', None)
    return public


def load_run(run_id):
    with database() as db:
        row = db.execute('SELECT payload FROM runs WHERE id=?', (run_id,)).fetchone()
    if row is None:
        raise HTTPException(404, 'Saved run not found')
    return json.loads(row[0])


@app.post('/api/reviews')
def save_review(payload: ReviewRequest):
    run = load_run(payload.run_id)
    valid = {f'{side}:{item["id"]}' for side, record in enumerate(run['comparisons'])
             for item in record.get('response', {}).get('results', [])}
    if not set(payload.labels).issubset(valid):
        raise HTTPException(400, 'Labels must refer to this run’s displayed results')
    try:
        note = sanitize(payload.note) if payload.note.strip() else ''
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    with database() as db:
        cursor = db.execute('INSERT INTO reviews (run_id,created_at,labels,note) VALUES (?,?,?,?)',
                            (payload.run_id, datetime.now(timezone.utc).isoformat(), json.dumps(payload.labels), note))
        review_id = cursor.lastrowid
    return {'saved': True, 'review_id': review_id, 'storage': 'reports/ui_reviews.sqlite3'}


@app.post('/api/project')
def project(payload: ProjectionRequest):
    run = load_run(payload.run_id)
    if payload.side >= len(run['comparisons']):
        raise HTTPException(400, 'Comparison side not found')
    record = run['comparisons'][payload.side]
    vector = record.get('response', {}).get('query_vector')
    if vector is None:
        raise HTTPException(400, 'No query embedding for this result; choose an embedding method')
    config = record['config']
    try:
        xy = project_query(config['model'], config['variant'], vector, payload.method)
        data = load_projection(config['model'], config['variant'])
    except (FileNotFoundError, ValueError, sqlite3.Error):
        raise HTTPException(409, 'Projection unavailable or stale. Generate projections from the current indexes first.') from None
    return {'xy': xy, 'method': payload.method, 'model': config['model'], 'variant': config['variant'],
            'points': data[payload.method], 'ids': [chunk['id'] for chunk in data['chunks']]}
