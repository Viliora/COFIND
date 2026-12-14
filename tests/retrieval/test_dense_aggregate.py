"""Skor dense per toko: max vs top-k berbobot, dan ANN per toko (tanpa jaringan/DB)."""

from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import numpy as np

from retrieval.hybrid import aggregate_shop_similarities

LUCKY = 'satu_ulasan_kebetulan'  # satu ulasan sangat cocok, sisanya tidak relevan
CONSISTENT = 'banyak_ulasan_pendukung'
SIMS = {
    LUCKY: [0.88, 0.65, 0.64, 0.62],
    CONSISTENT: [0.81, 0.80, 0.79, 0.60],
}


def _ranked(scores):
    return sorted(scores, key=lambda pid: -scores[pid])


def test_max_mode_keeps_old_behaviour_and_prefers_lucky_shop():
    scores = aggregate_shop_similarities(SIMS, mode='max', k=3)
    assert scores[LUCKY] == 0.88 and scores[CONSISTENT] == 0.81
    assert _ranked(scores)[0] == LUCKY


def test_topk_decay_prefers_consistent_support():
    scores = aggregate_shop_similarities(SIMS, mode='topk_decay', k=3)
    assert _ranked(scores)[0] == CONSISTENT
    weights = [1.0, 0.5, 1 / 3]
    expected = sum(w * s for w, s in zip(weights, [0.81, 0.80, 0.79])) / sum(weights)
    assert abs(scores[CONSISTENT] - expected) < 1e-9


def test_topk_decay_single_strong_review_still_counts_but_thin_evidence_is_penalised():
    scores = aggregate_shop_similarities(
        {'satu_ulasan_saja': [0.9], 'tanpa_ulasan': []},
        mode='topk_decay',
        k=3,
    )
    assert 0 < scores['satu_ulasan_saja'] < 0.9  # slot kosong = 0
    assert scores['tanpa_ulasan'] == 0.0


def test_topk_decay_order_of_input_does_not_matter():
    a = aggregate_shop_similarities({'x': [0.6, 0.9, 0.7]}, mode='topk_decay', k=3)
    b = aggregate_shop_similarities({'x': [0.9, 0.7, 0.6]}, mode='topk_decay', k=3)
    assert a == b


def test_default_mode_is_topk_mean(monkeypatch):
    from retrieval.hybrid import dense_aggregate_mode

    monkeypatch.delenv('COFIND_DENSE_AGGREGATE', raising=False)
    assert dense_aggregate_mode() == 'topk_mean'
    monkeypatch.setenv('COFIND_DENSE_AGGREGATE', 'tidak_dikenal')
    assert dense_aggregate_mode() == 'topk_mean'
    monkeypatch.setenv('COFIND_DENSE_AGGREGATE', 'topk_decay')
    assert dense_aggregate_mode() == 'topk_decay'


def test_topk_mean_is_plain_average_of_top_k():
    scores = aggregate_shop_similarities(
        {'a': [0.80, 0.78, 0.76, 0.75, 0.74]}, mode='topk_mean', k=5
    )
    assert abs(scores['a'] - 0.766) < 1e-9


def test_topk_mean_ignores_reviews_beyond_k():
    scores = aggregate_shop_similarities(
        {'a': [0.9, 0.8, 0.7, 0.6, 0.5, 0.1, 0.1, 0.1]}, mode='topk_mean', k=5
    )
    assert abs(scores['a'] - 0.7) < 1e-9


def test_topk_mean_divides_by_available_reviews_when_fewer_than_k():
    # m = min(n, k): 3 ulasan dirata-rata atas 3, bukan 5.
    scores = aggregate_shop_similarities(
        {'tiga_ulasan': [0.82, 0.80, 0.79], 'satu_ulasan': [0.9], 'tanpa_ulasan': []},
        mode='topk_mean',
        k=5,
    )
    assert abs(scores['tiga_ulasan'] - 2.41 / 3) < 1e-9
    assert abs(scores['satu_ulasan'] - 0.9) < 1e-9
    assert scores['tanpa_ulasan'] == 0.0


def test_topk_mean_prefers_consistent_support_and_ignores_input_order():
    scores = aggregate_shop_similarities(SIMS, mode='topk_mean', k=3)
    assert _ranked(scores)[0] == CONSISTENT
    a = aggregate_shop_similarities({'x': [0.6, 0.9, 0.7]}, mode='topk_mean', k=3)
    b = aggregate_shop_similarities({'x': [0.9, 0.7, 0.6]}, mode='topk_mean', k=3)
    assert a == b


def test_topk_mean_equal_values_give_that_value():
    scores = aggregate_shop_similarities({'e': [0.72] * 5}, mode='topk_mean', k=5)
    assert abs(scores['e'] - 0.72) < 1e-9


def test_ann_per_place_k_uses_exact_per_shop_ranking():
    from retrieval import embedding_store as store

    cursor = MagicMock()
    cursor.fetchall.return_value = [(11, 'A', 0.2), (12, 'A', 0.3), (21, 'B', 0.25)]
    conn = MagicMock()
    conn.cursor.return_value = cursor
    with (
        # Mode vektor per ulasan; mode per kalimat diuji di test_dense_floor_and_chunks.py.
        patch.dict(os.environ, {'COFIND_DENSE_CHUNKS': 'false'}),
        patch.object(store, 'use_pgvector_store', return_value=True),
        patch.object(store, 'get_connection', return_value=conn),
    ):
        vec = np.zeros(store.PGVECTOR_DIM, dtype=np.float32)
        rows, tel = store.ann_search_reviews(vec, ['A', 'B'], limit=300, per_place_k=3)

    sql, params = cursor.execute.call_args[0]
    # Bukan HNSW + filter (bisa melewatkan toko), tetapi peringkat eksak per toko.
    assert 'ROW_NUMBER() OVER' in sql and 'PARTITION BY r.place_id' in sql
    assert params[2] == ['A', 'B'] and params[-1] == 3
    assert tel['per_place_k'] == 3 and tel['rows_returned'] == 3
    assert rows[0] == {'review_id': 11, 'place_id': 'A', 'similarity': 0.8}
