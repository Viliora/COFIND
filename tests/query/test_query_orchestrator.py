"""Orchestrator kueri non-harfiah (vibe, persona, hiperbola, dialek)."""

from __future__ import annotations

from query.orchestrator import (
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
    # LLM sukses: kata kunci inti = ucapan user; fasilitas hasil inferensi jadi ekspansi (OR).
    assert [k.lower() for k in orch.keywords] == ['tempat', 'nugas']
    exp = [k.lower() for k in orch.keyword_expansions]
    assert 'wifi' in exp and 'colokan' in exp
    assert 'wifi_kencang' in (orch.attribute_pill_hints or [])


def test_persona_keywords_lead_when_llm_failed():
    orch = orchestrate_free_text_search(
        'tempat nugas gen-z colokan',
        {
            'keywords': ['tempat', 'nugas'],
            'keyword_expansions': [],
            'dense_query': 'tempat nugas gen-z',
            'telemetry': {'backend': 'fallback'},
        },
    )
    kw = [k.lower() for k in orch.keywords]
    assert kw[:3] == ['wifi', 'colokan', 'kerja']


def test_negated_trigger_does_not_fire_persona():
    interp = interpret_nonliteral_query('ga mau yang ada asap rokok, tapi ada wifi')
    assert 'persona_activity' not in interp.patterns
    assert 'smoking_area' not in interp.attribute_pill_hints


def test_affirmed_trigger_still_fires_persona():
    interp = interpret_nonliteral_query('kafe buat perokok yang ber ac')
    assert 'persona_activity' in interp.patterns
    assert 'smoking_area' in interp.attribute_pill_hints


def test_negation_inside_trigger_phrase_still_matches():
    interp = interpret_nonliteral_query('tempat ngopi ga bikin pusing')
    assert 'vibe_subjective' in interp.patterns


def test_negation_scope_ends_at_purpose_marker():
    interp = interpret_nonliteral_query('kafe yang ga berisik buat nugas')
    assert 'persona_activity' in interp.patterns


def test_triggers_are_normalized_like_the_query():
    # "banget" dinormalisasi ke "sangat"; pemicu "enak banget" harus ikut dinormalisasi.
    interp = interpret_nonliteral_query('es kopi susu enak banget')
    assert 'hyperbole_quality' in interp.patterns


def test_dialect_fallback_dense_not_prepended_to_llm_paraphrase():
    orch = orchestrate_free_text_search(
        'kedai kopi nyaman, ndak bising, ade colokan',
        {
            'keywords': ['nyaman', 'colokan'],
            'keyword_expansions': [],
            'dense_query': 'kedai kopi nyaman suasana tenang dan ada colokan',
            'telemetry': {'backend': 'llm'},
        },
    )
    assert 'hyperlocal_dialect' in orch.patterns
    assert orch.dense_query == 'kedai kopi nyaman suasana tenang dan ada colokan'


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
