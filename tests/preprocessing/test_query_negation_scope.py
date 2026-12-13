"""Lingkup negasi pada kueri pengguna (gaya NegEx)."""

from __future__ import annotations

from preprocessing.normalize import (
    negation_scopes,
    normalize_for_sparse,
    query_words_with_negation,
    strip_negated_tokens,
)


def _negated_words(text: str) -> list:
    return [w for w, negated in query_words_with_negation(text) if negated]


def test_scope_skips_function_words_and_covers_noun_phrase():
    assert _negated_words('ga mau yang ada asap rokok') == ['mau', 'yang', 'ada', 'asap', 'rokok']


def test_scope_stops_at_comma_and_conjunction():
    assert _negated_words('jangan berisik, ada wifi') == ['berisik']
    assert _negated_words('tidak berisik dan ada colokan') == ['berisik']
    assert _negated_words('ga rame tapi wifi kencang') == ['rame']


def test_scope_stops_at_purpose_marker_after_content():
    assert _negated_words('ga berisik buat nugas') == ['berisik']
    # Penanda tujuan sebelum kata isi tetap dalam lingkup: "bukan buat nugas".
    assert _negated_words('bukan buat nugas') == ['buat', 'nugas']


def test_trigger_itself_is_not_marked():
    words = dict(query_words_with_negation('tidak berisik'))
    assert words == {'tidak': False, 'berisik': True}


def test_dialect_and_slang_negators_are_recognized():
    assert _negated_words('ndak bising') == ['bising']
    assert _negated_words('gak terlalu ramai') == ['terlalu', 'ramai']
    assert _negated_words('jgn yg mahal') == ['yang', 'mahal']


def test_strip_negated_tokens_drops_trigger_and_scope():
    tokens = normalize_for_sparse('wifi kencang tidak berisik').split()
    assert strip_negated_tokens(tokens) == ['wifi', 'kencang']
    assert strip_negated_tokens(['bebas', 'rokok']) == []


def test_lone_trigger_without_scope_is_kept():
    assert strip_negated_tokens(['parkir', 'bebas']) == ['parkir', 'bebas']
    assert negation_scopes(['parkir', 'bebas']) == [(1, ())]
