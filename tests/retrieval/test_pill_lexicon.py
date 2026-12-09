"""Pill lexicon facade + FTS tsquery expansion."""

from __future__ import annotations

import json

import pytest

from retrieval.fts import build_fts_tsquery


def test_build_fts_tsquery_core_and_expansion():
    q = build_fts_tsquery(['wifi', 'kencang'], ['wfc', 'hotspot'])
    assert q == '(wifi & kencang) | (wfc | hotspot)'


def test_build_fts_tsquery_core_only():
    assert build_fts_tsquery(['nugas'], []) == '(nugas)'


def test_build_fts_tsquery_expansion_only():
    assert build_fts_tsquery([], ['wfa']) == '(wfa)'


@pytest.fixture
def expansion_file(tmp_path, monkeypatch):
    path = tmp_path / 'query_expansion.json'
    path.write_text(
        json.dumps(
            {
                'schema_version': 2,
                'global': {'stop_terms': []},
                'pills': {
                    'kerja': {
                        'expansion_groups': {
                            'standard': ['work from cafe'],
                            'typo': ['wfa', 'extra'],
                            'english': ['remote'],
                            'local': ['laptopan'],
                        },
                    },
                },
            }
        ),
        encoding='utf-8',
    )
    monkeypatch.setenv('COFIND_QUERY_EXPANSION_PATH', str(path))
    monkeypatch.setenv('COFIND_QUERY_EXPANSION', 'true')
    monkeypatch.setenv('COFIND_QUERY_EXPANSION_PER_PILL', '5')
    from query.expansion import reload_query_expansion_cache

    reload_query_expansion_cache()
    yield
    reload_query_expansion_cache()


def test_pill_expansion_ram_lookup(expansion_file):
    from query.expansion import lookup_pill_expansion_phrases, pill_expansion_phrases_ram

    assert lookup_pill_expansion_phrases('kerja') == (
        'work from cafe',
        'wfa',
        'extra',
        'remote',
        'laptopan',
    )
    ram = pill_expansion_phrases_ram()
    assert 'kerja' in ram and len(ram['kerja']) == 5


def test_per_pill_max_five_phrases(expansion_file):
    from query.expansion import pill_expansion_phrases

    assert pill_expansion_phrases('kerja') == [
        'work from cafe',
        'wfa',
        'extra',
        'remote',
        'laptopan',
    ]


def test_lookup_pill_retrieval(expansion_file, monkeypatch):
    monkeypatch.setenv('COFIND_SEMANTIC_GATE', 'false')
    from query.pill_lexicon import lookup_pill_retrieval
    from query.pills import PILL_LABELS, PILL_MAPPING

    lex = lookup_pill_retrieval(
        ['kerja'],
        pill_labels=PILL_LABELS,
        pill_mapping=PILL_MAPPING,
    )
    assert lex.dense_query_text
    assert 'kerja' in lex.dense_query_text.lower() or 'wfc' in lex.dense_query_text.lower()
    assert isinstance(lex.expansion_tokens, list)


def test_postgres_fts_passes_expansion(monkeypatch):
    monkeypatch.setenv('COFIND_BM25_UNIT', 'shop')
    monkeypatch.setenv('COFIND_BM25_BACKEND', 'postgres')
    seen = {}

    def fake_fts(place_ids, query_tokens, *, expansion_tokens=None):
        seen['core'] = list(query_tokens)
        seen['exp'] = list(expansion_tokens or [])
        return {'p1': 0.5}

    monkeypatch.setattr('retrieval.fts.score_shops_fts', fake_fts)
    from retrieval.hybrid import score_bm25_for_hybrid_retrieval

    profiles = [{'place_id': 'p1', 'reviews': [{'id': 1, 'text': 'wifi'}]}]
    scores, meta = score_bm25_for_hybrid_retrieval(
        profiles,
        ['wifi'],
        expansion_tokens=['hotspot'],
    )
    assert scores['p1'] == 0.5
    assert meta['bm25_backend'] == 'postgres'
    assert meta['bm25_query_expansion_terms'] == 1
    assert seen['exp'] == ['hotspot']
