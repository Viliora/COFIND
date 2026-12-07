"""Orchestrator kueri non-harfiah (vibe, persona, hiperbola, dialek)."""

from __future__ import annotations

from query_orchestrator import (
    interpret_nonliteral_query,
    merge_intent_with_interpretation,
    orchestrate_free_text_search,
    quality_by_place_for_orchestration,
)


def test_vibe_maps_away_literal_distress_tokens():
    interp = interpret_nonliteral_query('kafe cari inspirasi pas buntu')
    assert 'vibe_subjective' in interp.patterns
    assert 'buntu' in interp.suppress_literal_tokens
    merged = merge_intent_with_interpretation(
        {
            'keywords': ['buntu', 'inspirasi', 'kafe'],
            'keyword_expansions': [],
            'dense_query': 'kafe cari inspirasi pas buntu',
        },
        interp,
    )
    assert 'buntu' not in [k.lower() for k in merged['keywords']]
    assert any(k in merged['keywords'] for k in ('tenang', 'cozy', 'nyaman'))


def test_persona_gen_z_nugas_maps_facilities():
    orch = orchestrate_free_text_search(
        'tempat nugas gen-z colokan',
        {
            'keywords': ['tempat', 'nugas'],
            'keyword_expansions': [],
            'dense_query': 'tempat nugas gen-z',
            'telemetry': {'backend': 'llm'},
        },
    )
    assert 'persona_activity' in orch.patterns
    kw = [k.lower() for k in orch.keywords]
    assert 'wifi' in kw or 'colokan' in kw or 'kerja' in kw
    assert 'wifi_kencang' in (orch.attribute_pill_hints or [])


def test_hyperbole_kopi_susu_sets_min_rating():
    orch = orchestrate_free_text_search(
        'kopi susu nendang parah',
        {
            'keywords': ['kopi', 'susu', 'nendang'],
            'keyword_expansions': [],
            'dense_query': 'kopi susu nendang parah',
            'telemetry': {},
        },
    )
    assert 'hyperbole_quality' in orch.patterns
    assert orch.min_google_rating == 4.5
    assert 'kopi susu' in [k.lower() for k in orch.keywords]


def test_orchestrator_without_llm_intent():
    orch = orchestrate_free_text_search(
        'tempat ngopi gak bikin pusing',
        None,
    )
    assert orch.keywords
    assert 'vibe_subjective' in orch.patterns


def test_quality_map_prefers_high_rating_when_hyperbole():
    orch = orchestrate_free_text_search('pastry lumer parah', None)
    profiles = [
        {'place_id': 'hi', 'google_rating': 4.8},
        {'place_id': 'lo', 'google_rating': 3.9},
    ]
    qmap = quality_by_place_for_orchestration(profiles, orch)
    assert qmap.get('hi', 0) > qmap.get('lo', 0)
