"""Normalisasi dialek Melayu Pontianak (Wikipedia → preprocessing.normalize)."""

from __future__ import annotations

from preprocessing.normalize import (
    normalize_text_with_slang,
    pontianak_dialect_hits,
    tokenize_normalized,
)


def test_pontianak_tokens_map_to_indonesian():
    assert 'apa' in normalize_text_with_slang('ape can ngape')
    assert normalize_text_with_slang('tadak nyantai jak') == 'tidak santai saja'
    assert 'keren' in normalize_text_with_slang('tempat ni balak banget')


def test_pontianak_multiword_phrases():
    norm = normalize_text_with_slang('tak can lah cam ginek')
    assert 'tidak bagus' in norm


def test_pontianak_dialect_hits():
    assert pontianak_dialect_hits('wifi colokan') == 0
    assert pontianak_dialect_hits('ape jak tadak') >= 2


def test_free_text_fallback_tokenizes_pontianak():
    tokens = tokenize_normalized('nak WFC tadak colokan')
    assert 'mau' in tokens
    assert 'tidak' in tokens
    assert 'work' in tokens and 'from' in tokens and 'cafe' in tokens
