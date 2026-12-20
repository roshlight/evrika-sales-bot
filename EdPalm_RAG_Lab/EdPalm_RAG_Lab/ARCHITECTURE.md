# EdPalm RAG Lab — component contract

Project root is this workspace. Source root: `edpalm_rag_v1/edpalm_rag_v1`, immutable.
Python package `raglab`; scripts run from project root via `python -m scripts.NAME`.

## Core (index agent owns raglab/core.py, scripts/build_index.py, scripts/probe_api.py)

- `ROOT: Path`, `SOURCE: Path` absolute constants.
- `load_chunks(include_explicit=False) -> list[dict]` returns source objects, validates IDs, only semantic by default.
- `models() -> list[str]` returns configured models.
- `representation(chunk, variant: str) -> str` A=text; B=situation; C=situation + corpus-derived title/tags paraphrases + answer, no eval access.
- `index_path(model, variant) -> Path`.
- `load_index(model, variant) -> (chunks: list[dict], vectors: np.ndarray)` ordered same rows, normalized float32.
- `EmbeddingClient.embed(texts: list[str], model: str, use_cache=True) -> (np.ndarray, dict)` metadata includes `api_ms`, `cache_hit`, `tokens`, `requests`, `errors`. Persistent query cache; strict response validation; sequential retries; secrets never logged. Corpus build uses this API. API attempt ledger `reports/api_usage.jsonl` excludes text/key.
- SQLite per model/variant stores ID, text hash, metadata JSON, normalized vector blob, dimension, created_at, model, variant; stale vectors removed; unchanged vectors reused.
- `scripts/probe_api.py` writes `reports/api_probe.json` minimal single/batch/repeat comparison for both models before build.

## Evaluation (eval agent owns evals/*, scripts/prepare_evals.py)

180 total synthetic queries. JSONL record: `id`, `group_id`, `split` (tune/heldout), `query`, `context` (string), `filters` (dict grade/market/country/academic_year/tariff if explicit), `expected_ids` (list), `alternative_ids` (list), `required_groups` (list of lists of interchangeable chunk IDs, all groups necessary), `answerable` (bool: substantive confirmed answer), `category`, `sufficiency` (string), `label_status` (provisional_human_review), `origin`.
Group paraphrases in same split. Event-only and policy-only cases separately documented, not falsely counted as answerable retrieval. Distinguish unknown facts from useful refusal/limitation chunks. Freeze labels before benchmarking. Never use heldout for representation C.

## Retrieval (search agent owns raglab/search.py, raglab/metrics.py, scripts/benchmark_retrieval.py, tests/test_search.py)

- `SearchEngine()` builds/loads FTS from eligible chunks.
- `.search(query, context='', model='text-embedding-3-small', variant='A', method='hybrid', k=5, filters=None) -> dict` with `results` list items `{id, score, cosine, lexical_score, chunk}`, `timing` `{api_ms, local_ms, total_ms, cache_hit}`, `query_vector` list or null. Apply applicability only explicit structured metadata; universal grades remain. Query composed from context + query; deterministic FTS5 tokenizer preprocessing Russian stemmer if possible. RRF=60.
- threshold tuning per model/variant/method, saved config BEFORE heldout evaluation. Metrics for ranks independent of abstention. No-answer evaluation separate. Provide all five methods across A/B/C where meaningful and K=1,3,5,8. Include reproducibility repeat on cached vectors and split/group hashes. Save results JSON/CSV and per-query errors. Holdout never used to select configuration.

## UI and visualization (UI agent owns raglab/app.py, raglab/visualization.py, static/*, scripts/visualize_embeddings.py)

FastAPI on localhost port 8765. `python -m uvicorn raglab.app:app --host 127.0.0.1 --port 8765`.
API server embeds queries only; redact common PII before outbound embeddings; reject obvious secrets. UI enter query/context, model/variant/method/k, structured filters, side-by-side compare, ranking chunk contents/metadata, labels/save results locally. No unsafe HTML insertion of query/chunk data.
Standalone HTML PCA+UMAP map with model/variant toggle, category filter (ID prefix plus topic), search ID, click chunk text/neighbors, zoom, cosine heatmap. Save projections and transforms to enable query PCA/UMAP projection; full vectors remain. Quality report on duplicates/outliers/cross-topic/common chunks with measured neighbors, no automatic deletions.

## Integration (main agent)
Owns README, requirements, .env, .gitignore, integration tests and final retrieval_report.md. Runs real API probes, builds, benchmarks, visualizations, reproducibility, UI tests. No fabricated measurements. Confirmed API price unavailable => cost null, token counts reported. Single provider base URL, no unvalidated fallback routes.
