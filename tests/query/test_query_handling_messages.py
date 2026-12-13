"""Pesan untuk pengguna saat kueri di luar topik, ranking negatif, atau tidak realistis."""

from __future__ import annotations

import pytest

from query.edge_cases import (
    QUERY_CLASS_FALSE_PRESUP,
    QUERY_CLASS_NEGATIVE,
    QUERY_CLASS_OFF_DOMAIN,
    merge_query_classification,
)

_JARGON = ('presuposis', 'abstention', 'relaksasi', 'grounded', 'in-domain', 'query')


def _message(raw: str, query_class: str, **kwargs) -> str:
    handling = merge_query_classification(
        raw,
        llm_query_class=query_class,
        llm_classification_trusted=True,
        **kwargs,
    )
    return str(handling['response_message'])


@pytest.mark.parametrize(
    'raw,query_class',
    [
        ('resep nasi goreng', QUERY_CLASS_OFF_DOMAIN),
        ('kafe paling jelek di pontianak', QUERY_CLASS_NEGATIVE),
        ('cari kopi yang bisa terbang', QUERY_CLASS_FALSE_PRESUP),
    ],
)
def test_message_quotes_user_input_without_jargon(raw, query_class):
    message = _message(raw, query_class)
    assert raw in message
    assert not any(term in message.lower() for term in _JARGON)


def test_false_presupposition_uses_short_llm_phrase_and_alternatives():
    message = _message(
        'cari kopi yang bisa terbang',
        QUERY_CLASS_FALSE_PRESUP,
        impossible_detail='kopi yang bisa terbang',
        alternative_keywords=['kopi unik', 'kafe unik'],
    )
    assert '«kopi yang bisa terbang»' in message
    assert 'kopi unik, kafe unik' in message


def test_false_presupposition_replaces_explanatory_sentence_with_query():
    message = _message(
        'kafe gratis semua menu',
        QUERY_CLASS_FALSE_PRESUP,
        impossible_detail='Kafe komersial tidak menyediakan seluruh menu secara gratis.',
    )
    assert '«kafe gratis semua menu»' in message


def test_long_query_is_shortened_in_quote():
    raw = 'kafe ' + 'sangat ' * 20 + 'unik'
    message = _message(raw, QUERY_CLASS_OFF_DOMAIN)
    assert '…»' in message
    assert len(message) < len(raw) + 260
