"""Konteks kutipan satu toko untuk Response Curation dan export RAGAS."""

from __future__ import annotations

import sys
from pathlib import Path

from generation.faithfulness_context import faithfulness_context_quotes


def test_summary_context_first_and_dedup():
    evidence = {
        'summary_context_quotes': [{'quote': 'B'}, {'quote': 'A'}],
        'modal_display_quotes': [{'quote': 'A'}, {'quote': 'C'}],
        'review_quotes': [{'text': 'D'}],
    }
    assert faithfulness_context_quotes(evidence) == ['B', 'A', 'C', 'D']
    assert faithfulness_context_quotes(evidence, limit=2) == ['B', 'A']


def test_long_quote_is_truncated():
    evidence = {'summary_context_quotes': [{'quote': 'x' * 400}], 'modal_display_quotes': ['C']}
    assert faithfulness_context_quotes(evidence) == ['x' * 280, 'C']


def test_need_clauses_come_first_and_do_not_use_the_limit():
    evidence = {
        'need_evidence': [{'candidates': [{'clause': 'sofanya empuk'}, {'clause': 'AC dingin'}]}],
        'summary_context_quotes': ['wifi lancar', 'parkir luas'],
    }
    assert faithfulness_context_quotes(evidence, limit=1) == [
        'sofanya empuk',
        'AC dingin',
        'wifi lancar',
    ]


def test_export_uses_same_quotes_with_shop_prefix():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'eval'))
    from export_ragas_dataset import _build_response, _collect_contexts

    evidence = {
        'summary_context_quotes': [{'quote': 'mushola nyaman'}],
        'modal_display_quotes': [{'quote': 'mushollanya bersih'}],
    }
    assert _collect_contexts(evidence, 'Upz') == [
        '[Upz] mushola nyaman',
        '[Upz] mushollanya bersih',
    ]
    rec = {
        'name': 'Upz',
        'llm_fit': {'reason': 'teks CE'},
        'explanation': 'Musholla nyaman.',
        'supporting_evidence': evidence,
    }
    assert 'teks CE' not in _build_response(rec)
