"""Teks bebas -> kata kunci, dense query, dan kebutuhan pengguna (tanpa LLM/jaringan)."""

from __future__ import annotations

import recommendation.pipeline as pipeline
from query.edge_cases import merge_query_classification

IMPOSSIBLE_INTENT = {
    'keywords': ['kopi terbang'],
    'keyword_expansions': [],
    'dense_query': 'kopi yang bisa terbang',
    'needs': [{'label': 'kopi bisa terbang', 'query': 'kopi yang bisa terbang'}],
    'telemetry': {'backend': 'llm'},
}


def _terms(handling):
    return pipeline._free_text_search_terms(
        'cari kopi yang bisa terbang', dict(IMPOSSIBLE_INTENT), {}, handling
    )


def test_false_presupposition_needs_follow_relaxed_keywords():
    handling = merge_query_classification(
        'cari kopi yang bisa terbang',
        llm_query_class='false_presupposition',
        llm_classification_trusted=True,
        impossible_detail='kopi yang bisa terbang',
        alternative_keywords=['kopi unik', 'estetik', 'roastery', 'hangout'],
    )
    query = _terms(handling)
    assert query.keywords == ['kopi unik', 'estetik', 'roastery', 'hangout']
    assert [n['label'] for n in query.user_needs] == ['kopi unik', 'estetik', 'roastery']


def test_false_presupposition_without_alternatives_keeps_llm_needs():
    handling = merge_query_classification(
        'cari kopi yang bisa terbang',
        llm_query_class='false_presupposition',
        llm_classification_trusted=True,
    )
    query = _terms(handling)
    assert [n['label'] for n in query.user_needs] == ['kopi bisa terbang']
