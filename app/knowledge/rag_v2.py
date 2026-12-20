"""Read-only EdPalm RAG v1 index adapter (large/C, vector-first, FTS fallback).

The artifact identity and ranking semantics follow EdPalm_RAG_Lab/raglab/core.py
and search.py. This module never builds indexes. Each semantic query calls the
configured embedding endpoint; FTS is used only when that request fails.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
logger = logging.getLogger(__name__)
ARTIFACTS = ROOT / "knowledge" / "edpalm_rag_v1"
CORPUS = ARTIFACTS / "rag_chunks.jsonl"
VECTOR_DB = ARTIFACTS / "large__C.sqlite3"
FTS_DB = ARTIFACTS / "fts.sqlite3"
MODEL, VARIANT, DIMENSION = "text-embedding-3-large", "C", 3072
ROUTE_DEFAULT = "https://api.a6api.vip/v1"
LAB_ROOT = ROOT / "EdPalm_RAG_Lab" / "EdPalm_RAG_Lab"
import importlib.util


def _load_lab_core():
    """Import raglab.core by file path WITHOUT polluting sys.path.

    Inserting LAB_ROOT into sys.path made the Lab's own `scripts` package
    shadow the project `scripts` package (test ImportError) and created a
    hard production dependency on the lab folder layout.
    """
    spec = importlib.util.spec_from_file_location(
        "edpalm_raglab_core", LAB_ROOT / "raglab" / "core.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_lab_core = _load_lab_core()


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _route() -> str:
    # The route is part of index identity; it may be overridden only with the
    # exact route used to build the checked index.
    value = os.getenv("EMBEDDING_BASE_URL", ROUTE_DEFAULT).rstrip("/")
    if not re.fullmatch(r"https?://[^/?#]+(?:/[^?#]*)?", value):
        raise ValueError("Invalid embedding route")
    return value


def sanitize(text: str) -> str:
    """Strip common contacts before sending query text to an embedding service."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Query must contain nonempty text")
    if re.search(r"sk-[A-Za-z0-9_-]{16,}|Bearer\s+\S+|-----BEGIN .*PRIVATE KEY-----|(?:password|token|api[_ -]?key)\s*[:=]\s*\S+", text, re.I):
        raise ValueError("Query contains credential-like content")
    text = re.sub(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", " ", text)
    text = re.sub(r"(?<![\w/\-])(?:\+?7|8)[\s(-]*\d{3}[)\s-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}(?![\d/\-])", " ", text)
    text = re.sub(r"(?<!\d)(?:\d[ -]?){16}(?!\d)|(?<!\d)\d{4}\s+\d{6}(?!\d)", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _chunks():
    rows = [json.loads(line) for line in CORPUS.read_text(encoding="utf-8").splitlines() if line.strip()]
    semantic = [row for row in rows if row.get("retrieval_mode") == "semantic"]
    if len(rows) != 109 or len(semantic) != 108 or any(r.get("id") == "OP010" and r.get("retrieval_mode") != "explicit_only" for r in rows):
        raise ValueError("EdPalm RAG corpus count or explicit follow-up identity mismatch")
    if len({r.get("id") for r in semantic}) != len(semantic):
        raise ValueError("Duplicate semantic chunk IDs")
    return sorted(semantic, key=lambda c: c["id"])


def _index(chunks):
    with sqlite3.connect(f"file:{VECTOR_DB.as_posix()}?mode=ro", uri=True) as db:
        rows = db.execute("SELECT id,model,variant,dimension,hash,metadata,created_at,vector,route FROM vectors ORDER BY id").fetchall()
        manifest = dict(db.execute("SELECT key,value FROM index_metadata"))
    if manifest.get("schema_version") != "2" or manifest.get("model") != MODEL or manifest.get("variant") != VARIANT:
        raise ValueError("Vector index schema/model/variant mismatch")
    route = _route()
    if manifest.get("route") != route or any(r[8] != route for r in rows):
        raise ValueError("Vector index embedding route mismatch")
    ids = [c["id"] for c in chunks]
    if len(rows) != 108 or manifest.get("count") != "108" or [r[0] for r in rows] != ids:
        raise ValueError("Vector index IDs/count differ from semantic corpus")
    records = [list(r[:7]) + [hashlib.sha256(r[7]).hexdigest(), r[8]] for r in rows]
    actual_rows_hash = _sha(json.dumps(records, ensure_ascii=False, separators=(",", ":")))
    corpus_hash = _sha(json.dumps(chunks, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    if manifest.get("rows_hash") != actual_rows_hash or manifest.get("corpus_hash") != corpus_hash:
        raise ValueError("Vector index integrity/corpus checksum mismatch")
    try:
        provider_models = json.loads(manifest["response_models"])
    except (KeyError, ValueError, TypeError):
        raise ValueError("Invalid vector provider identity") from None
    if provider_models != [MODEL]:
        raise ValueError("Unexpected vector provider model identity")
    vectors = []
    for chunk, row in zip(chunks, rows):
        dim = row[3]
        if row[1:3] != (MODEL, VARIANT) or dim != DIMENSION or str(dim) != manifest.get("dimension"):
            raise ValueError("Vector row model/variant/dimension mismatch")
        if json.loads(row[5]) != chunk:
            raise ValueError("Vector source metadata mismatch")
        # Variant C is generated by the lab from published labels.
        rep = _lab_core.representation(chunk, VARIANT)
        if row[4] != _sha(_lab_core.sanitize(rep)):
            raise ValueError("Vector source text hash mismatch")
        blob = row[7]
        if len(blob) != DIMENSION * 4:
            raise ValueError("Stored vector byte dimension mismatch")
        vec = np.frombuffer(blob, dtype=np.float32).astype(np.float64)
        norm = np.linalg.norm(vec)
        if not np.isfinite(vec).all() or not np.isclose(norm, 1.0, atol=1e-5):
            raise ValueError("Stored vector is not finite unit vector")
        vectors.append(vec / norm)
    return np.asarray(vectors, dtype=np.float32), provider_models[0]


class RagV2:
    def __init__(self, *, embedder=None, chunks=None, vector_db=None, fts_db=None):
        global VECTOR_DB, FTS_DB
        self.embedder = embedder
        self.chunks = _chunks() if chunks is None else sorted(chunks, key=lambda c: c["id"])
        self.by_id = {c["id"]: c for c in self.chunks}
        if len(self.by_id) != len(self.chunks):
            raise ValueError("Duplicate chunk IDs")
        self.vector_db = Path(vector_db) if vector_db else VECTOR_DB
        self.fts_db = Path(fts_db) if fts_db else FTS_DB
        self.metrics = {"search_calls": 0, "vector": 0, "fts": 0, "fts_fallback": 0, "errors": 0}
        # The verified matrix is loaded and checked once, not on every query.
        # Integrity checks (hashes, identity, route) still run at first load.
        self._cached_matrix = None
        self._cached_model = None

    def _vector_data(self):
        if self._cached_matrix is not None:
            return self._cached_matrix, self._cached_model
        if self.vector_db == VECTOR_DB:
            matrix, model = _index(self.chunks)
        else:
            # Test fixture path still validates the lab row/metadata shape and unit vectors.
            with sqlite3.connect(f"file:{self.vector_db.as_posix()}?mode=ro", uri=True) as db:
                rows = db.execute("SELECT id,dimension,metadata,vector FROM vectors ORDER BY id").fetchall()
            if [r[0] for r in rows] != [c["id"] for c in self.chunks]:
                raise ValueError("Fixture vector index IDs mismatch")
            vectors = np.asarray([np.frombuffer(r[3], dtype=np.float32) for r in rows])
            if any(r[1] != vectors.shape[1] or json.loads(r[2]) != c for r, c in zip(rows, self.chunks)):
                raise ValueError("Fixture vector index metadata/dimension mismatch")
            norms = np.linalg.norm(vectors, axis=1)
            if not np.isfinite(vectors).all() or not np.allclose(norms, 1, atol=1e-5):
                raise ValueError("Fixture vectors must be finite unit vectors")
            matrix, model = vectors, MODEL
        self._cached_matrix, self._cached_model = matrix, model
        return matrix, model

    def _embed(self, text):
        if self.embedder is None:
            import requests
            # Existing deployment key is reused for the selected embedding route;
            # an explicit embedding key takes precedence when supplied.
            key = os.getenv("EMBEDDING_API_KEY") or os.getenv("China_KEY", "")
            if not key:
                raise RuntimeError("Embedding provider is not configured")
            started = time.monotonic()
            response = requests.post(_route() + "/embeddings", headers={"Authorization": "Bearer " + key},
                                     json={"model": MODEL, "input": [text], "encoding_format": "float"}, timeout=(15, 45), allow_redirects=False)
            response.raise_for_status()
            payload = response.json()
            if payload.get("model") != MODEL or len(payload.get("data", [])) != 1 or payload["data"][0].get("index") != 0:
                raise ValueError("Embedding provider model/response mismatch")
            vector = np.asarray(payload["data"][0]["embedding"], dtype=np.float64)
            logger.info("embedding call completed model=%s route=%s dimension=%d elapsed_seconds=%.3f",
                        MODEL, _route(), vector.size, time.monotonic() - started)
        else:
            result = self.embedder(text)
            if isinstance(result, tuple):
                result, identity = result
                if identity != MODEL:
                    raise ValueError("Query/index provider model identities differ")
            vector = np.asarray(result, dtype=np.float64)
        if vector.ndim != 1 or vector.size != DIMENSION or not np.isfinite(vector).all():
            raise ValueError("Query/index embedding dimensions or values differ")
        norm = np.linalg.norm(vector)
        if norm <= 0:
            raise ValueError("Zero query embedding")
        return (vector / norm).astype(np.float32)

    def _fts(self, text, k):
        tokens = list(dict.fromkeys(re.findall(r"[^\W_]+", text.casefold().replace("ё", "е"), re.UNICODE)))
        if not tokens:
            return []
        expr = " OR ".join('"' + t.replace('"', '""') + '"' for t in tokens)
        with sqlite3.connect(f"file:{self.fts_db.as_posix()}?mode=ro", uri=True) as db:
            rows = db.execute("SELECT id,bm25(documents) FROM documents WHERE documents MATCH ? AND variant=? ORDER BY bm25(documents),id", (expr, VARIANT)).fetchall()
        found = [(self.by_id[cid], -float(score), "fts") for cid, score in rows if cid in self.by_id]
        return found[:k]

    def search(self, query, history_context="", state=None, mode="semantic", k=8):
        started = time.monotonic()
        self.metrics["search_calls"] += 1
        if mode not in ("semantic", "fts", "hybrid"):
            raise ValueError("mode must be semantic, fts or hybrid")
        if isinstance(k, bool) or not isinstance(k, int) or k < 1:
            raise ValueError("k must be a positive integer")
        text = sanitize("\n".join(s for s in (history_context, query) if isinstance(s, str) and s.strip()))
        lexical = self._fts(text, max(k, len(self.chunks))) if mode in ("fts", "hybrid", "semantic") else []
        if mode == "fts":
            ordered = lexical[:k]
            self.metrics["fts"] += 1
        else:
            try:
                matrix, index_model = self._vector_data()
                vector = self._embed(text)
                if index_model != MODEL or matrix.shape[1] != vector.size:
                    raise ValueError("Query/index identity or dimension mismatch")
                scores = matrix @ vector
                ranked = sorted(zip(self.chunks, scores), key=lambda item: (-float(item[1]), item[0]["id"]))
                semantic = [(c, float(score), "vector") for c, score in ranked]
                self.metrics["vector"] += 1
                if mode == "hybrid":
                    # Lab reciprocal-rank fusion, RRF constant 60; full rankings only.
                    lex_order = [x[0]["id"] for x in lexical]
                    vec_order = [x[0]["id"] for x in semantic]
                    rank_score = {}
                    for ranking in (lex_order, vec_order):
                        for rank, cid in enumerate(ranking, 1):
                            rank_score[cid] = rank_score.get(cid, 0.0) + 1 / (60 + rank)
                    ordered = [(self.by_id[cid], rank_score[cid], "hybrid") for cid in sorted(rank_score, key=lambda c: (-rank_score[c], c))[:k]]
                else:
                    ordered = semantic[:k]
            except Exception as exc:
                self.metrics["errors"] += 1
                # FTS fallback is intentionally broad on embedding errors, including
                # unavailable provider, corrupt vector artifact, and response mismatch.
                logger.warning("vector retrieval failed; using explicit FTS fallback exception=%s detail=%s",
                               type(exc).__name__, str(exc)[:240])
                ordered = [(c, score, "fts_fallback") for c, score, _ in lexical[:k]]
                self.metrics["fts_fallback"] += 1
        results = [dict(id=chunk["id"], score=score, chunk=chunk,
                      provenance={"sources": chunk.get("sources", []), "evidence_status": chunk.get("evidence_status"), "retrieval": source})
                for chunk, score, source in ordered]
        retrieval = results[0]["provenance"]["retrieval"] if results else ("fts" if mode == "fts" else "none")
        logger.info("retrieval completed requested_mode=%s actual_mode=%s candidates=%d elapsed_seconds=%.3f",
                    mode, retrieval, len(results), time.monotonic() - started)
        return results


_default = None


def search(query, history_context="", state=None, mode="semantic", k=8):
    """Convenience API returning ranked original chunks and source provenance."""
    global _default
    if _default is None:
        _default = RagV2()
    return _default.search(query, history_context=history_context, state=state, mode=mode, k=k)
