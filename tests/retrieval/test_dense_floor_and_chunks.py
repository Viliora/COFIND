"""Ambang dense (COFIND_DENSE_MIN_SIM) dan mode potongan (COFIND_DENSE_CHUNKS)."""

import os
from unittest.mock import MagicMock, patch

import numpy as np

from retrieval import embedding_store as store
from retrieval import hybrid as hr


def _profiles():
    return [
        {'place_id': p, 'name': p, 'reviews': [{'id': i, 'text': 'tempat kopi enak'}]}
        for i, p in enumerate(('A', 'B', 'C'), start=1)
    ]


def _run(env):
    dense = {'A': 0.9, 'B': 0.5, 'C': 0.7}
    with (
        patch.dict(os.environ, env, clear=False),
        patch.object(hr, 'score_shops_dense', return_value=(dict(dense), {})),
        patch.object(hr, 'score_bm25_for_hybrid_retrieval', return_value=({}, {})),
    ):
        return hr.retrieve_top_k_by_text(
            _profiles(),
            query_tokens=['kopi'],
            dense_query_text='kopi enak',
            top_k=3,
        )


def test_dense_floor_off_by_default_keeps_all_shops():
    out = _run({'COFIND_DENSE_MIN_SIM': '0'})
    assert [c['place_id'] for c in out['candidates']] == ['A', 'C', 'B']
    assert 'dense_below_floor' not in out['telemetry']


def test_dense_floor_removes_weak_shops_from_dense_list_only():
    out = _run({'COFIND_DENSE_MIN_SIM': '0.6'})
    assert [c['place_id'] for c in out['candidates']] == ['A', 'C']
    assert out['telemetry']['dense_below_floor'] == 1


def test_sentence_chunks_are_default():
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        not in (
            'COFIND_DENSE_CHUNKS',
            'COFIND_REVIEW_CHUNK_EMBEDDINGS_TABLE',
            'COFIND_REVIEW_EMBEDDINGS_TABLE',
        )
    }
    with patch.dict(os.environ, env, clear=True):
        assert store.dense_chunks_enabled() is True
        assert store.chunk_embeddings_table() == 'review_embeddings_gemini_sentences'


def test_chunk_mode_uses_best_chunk_per_review_sql():
    cursor = MagicMock()
    cursor.fetchall.return_value = [(11, 'A', 0.1)]
    conn = MagicMock()
    conn.cursor.return_value = cursor
    with (
        patch.dict(os.environ, {'COFIND_DENSE_CHUNKS': 'true'}),
        patch.object(store, 'use_pgvector_store', return_value=True),
        patch.object(store, 'get_connection', return_value=conn),
    ):
        rows, tel = store.ann_search_reviews(
            np.zeros(store.PGVECTOR_DIM, dtype=np.float32),
            ['A'],
            per_place_k=5,
        )
    sql, params = cursor.execute.call_args[0]
    assert 'MIN(c.embedding <=> %s::vector)' in sql and store.chunk_embeddings_table() in sql
    assert params[-1] == 5 and tel['unit'] == 'chunk'
    assert rows == [{'review_id': 11, 'place_id': 'A', 'similarity': 0.9}]


def test_review_mode_filters_active_model():
    cursor = MagicMock()
    cursor.fetchall.return_value = []
    conn = MagicMock()
    conn.cursor.return_value = cursor
    with (
        patch.dict(os.environ, {'COFIND_DENSE_CHUNKS': 'false'}),
        patch.object(store, 'use_pgvector_store', return_value=True),
        patch.object(store, 'get_connection', return_value=conn),
    ):
        store.ann_search_reviews(
            np.zeros(store.PGVECTOR_DIM, dtype=np.float32), ['A'], per_place_k=5
        )
    sql, params = cursor.execute.call_args[0]
    assert 're.model_id = %s' in sql and store.model_name() in params
