"""Parsing respons ringkasan Step 5: format kalimat bersitasi, need + paragraf, dan format lama."""

from __future__ import annotations

from recommendation.wiring import ensure_recommendation_wiring

ensure_recommendation_wiring()

import recommendation.helpers as h  # noqa: E402


def test_need_json_keeps_needs_array_and_paragraph():
    raw = (
        '{"needs":[{"id":"n1","verdict":"didukung","evidence":["c1"]},'
        '{"id":"n2","verdict":"tidak_dibahas","evidence":[]}],'
        '"paragraph":"Upz pas buat kerja. Musala tersedia"}'
    )
    paragraph, needs, _sentences = h._coerce_step5_response(raw, {'name': 'Upz'})
    assert paragraph == 'Upz pas buat kerja. Musala tersedia.'
    assert [n['id'] for n in needs] == ['n1', 'n2']


def test_code_fenced_json_is_parsed():
    raw = '```json\n{"needs":[{"id":"n1","verdict":"campuran"}],"paragraph":"Satu. Dua."}\n```'
    paragraph, needs, _sentences = h._coerce_step5_response(raw, {'name': 'X'})
    assert paragraph == 'Satu. Dua.'
    assert needs[0]['verdict'] == 'campuran'


def test_legacy_opening_is_joined_not_dropped():
    raw = (
        '{"opening":"Kalau cari tempat kerja, X pas karena colokannya banyak.",'
        '"summary":"Suasananya juga tenang. Musala tersedia."}'
    )
    paragraph, needs, _sentences = h._coerce_step5_response(raw, {'name': 'X'})
    assert paragraph.startswith('Kalau cari tempat kerja, X pas')
    assert paragraph.endswith('Musala tersedia.')
    assert needs == []


def test_cited_sentences_format_joins_text_and_keeps_citations():
    raw = (
        '{"needs":[{"id":"n1","verdict":"didukung","evidence":["c1"]}],'
        '"sentences":[{"text":"Upz cocok buat kerja karena mushollanya bersih","evidence":["c1"],"need":["n1"]},'
        '{"text":"Belum ada ulasan soal parkir.","evidence":[],"need":["n2"]}]}'
    )
    paragraph, needs, sentences = h._coerce_step5_response(raw, {'name': 'Upz'})
    assert (
        paragraph == 'Upz cocok buat kerja karena mushollanya bersih. Belum ada ulasan soal parkir.'
    )
    assert needs[0]['id'] == 'n1'
    assert [s['evidence'] for s in sentences] == [['c1'], []]
