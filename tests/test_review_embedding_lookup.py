"""Lookup vektor ulasan tersimpan di `score_reviews_by_id` (regresi T9).

Vektor ulasan hanya di-embed ulang + di-upsert bila memang hilang/basi dan teksnya
cukup panjang untuk disimpan. Ulasan sangat pendek ("nice") tidak pernah disimpan,
jadi upsert untuknya hanya membuang satu query DB per request.
"""

from __future__ import annotations

import numpy as np

import review_embedding_store as store
import semantic_match


def _unit(seed: int) -> np.ndarray:
    vec = np.random.default_rng(seed).standard_normal(8).astype(np.float32)
    return vec / np.linalg.norm(vec)


def _setup(monkeypatch, stored: dict):
    upserts = []
    query_vec = _unit(0)
    monkeypatch.setattr(semantic_match, 'model_available', lambda: True)
    monkeypatch.setattr(semantic_match, '_embed_query_vector', lambda text: (query_vec, text))
    monkeypatch.setattr(
        semantic_match, 'embed_texts', lambda texts, **kw: {t: _unit(len(t)) for t in texts}
    )
    monkeypatch.setattr(store, 'use_pgvector_store', lambda: True)
    monkeypatch.setattr(
        store, 'fetch_embeddings', lambda ids: {i: stored[i] for i in ids if i in stored}
    )
    monkeypatch.setattr(
        store, 'upsert_review_embedding', lambda rid, raw: upserts.append(rid) or True
    )
    return upserts, query_vec


def _stored_entry(raw: str, vec: np.ndarray):
    canon = store.canonical_embedding_text(raw)
    return (vec, store.source_text_hash(canon), store.model_name())


def test_fresh_stored_vector_is_used_without_upsert(monkeypatch):
    raw = 'Kopinya enak\n\nTempatnya sunyi buat kerja.'
    stored_vec = _unit(42)
    upserts, query_vec = _setup(monkeypatch, {1: _stored_entry(raw, stored_vec)})

    scores, tel = semantic_match.score_reviews_by_id('tempat tenang', [(1, raw)])

    assert upserts == []
    assert scores == [float(np.dot(query_vec, stored_vec))]
    assert tel['encoded'] == 1


def test_short_review_is_scored_but_never_upserted(monkeypatch):
    upserts, _ = _setup(monkeypatch, {})

    scores, tel = semantic_match.score_reviews_by_id('tempat tenang', [(5, 'nice'), (6, 'Cozy.')])

    assert upserts == []
    assert tel['encoded'] == 2
    assert all(s != 0.0 for s in scores)


def test_missing_long_review_is_upserted(monkeypatch):
    upserts, _ = _setup(monkeypatch, {})

    semantic_match.score_reviews_by_id('tempat tenang', [(7, 'Tempatnya sunyi buat kerja.')])

    assert upserts == [7]


def test_embeddable_threshold_matches_store():
    assert not store.is_embeddable(store.canonical_embedding_text('nice'))
    assert store.is_embeddable(store.canonical_embedding_text('enak buat kerja'))
