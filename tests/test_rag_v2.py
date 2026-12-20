import json
import sqlite3

import numpy as np
import pytest

from app.knowledge.rag_v2 import ARTIFACTS, DIMENSION, MODEL, RagV2, _chunks, _index, sanitize


def test_artifact_integrity_and_semantic_corpus():
    chunks = _chunks()
    assert len(chunks) == 108
    vectors, provider = _index(chunks)
    assert vectors.shape == (108, DIMENSION)
    assert provider == MODEL
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5)
    assert all(c["retrieval_mode"] == "semantic" for c in chunks)


def test_sensitive_contact_removed_before_embedder():
    assert "person@example.com" not in sanitize("Есть вопрос person@example.com и класс")
    assert "9001234567" not in sanitize("Позвоните 8 900 123-45-67 по вопросу")


def test_embedding_failure_falls_back_to_original_fts_chunks():
    def broken(_):
        raise RuntimeError("offline")

    engine = RagV2(embedder=broken)
    results = engine.search("Как подготовить ученика к экзамену?", mode="semantic", k=3)
    assert results
    assert len(results) <= 3
    assert all(row["chunk"]["id"] == row["id"] for row in results)
    assert all(row["provenance"]["retrieval"] == "fts_fallback" for row in results)


def test_no_cosine_threshold_discards_low_similarity_chunk():
    chunks = _chunks()
    vector = np.zeros(DIMENSION, dtype=np.float32)
    vector[0] = 1
    engine = RagV2(embedder=lambda _: vector)
    results = engine.search("вопрос xyzqwerty", mode="semantic", k=8)
    assert len(results) == 8


def test_fallback_fts_is_read_only():
    before = ARTIFACTS.joinpath("fts.sqlite3").stat().st_mtime_ns
    RagV2(embedder=lambda _: (_ for _ in ()).throw(RuntimeError())).search("подготовка к экзамену", mode="semantic", k=2)
    assert ARTIFACTS.joinpath("fts.sqlite3").stat().st_mtime_ns == before
