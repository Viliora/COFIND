"""Set gold need coverage: skema file anotasi dan fungsi metrik evaluator (tanpa jaringan)."""

from __future__ import annotations

import json
import os

from scripts.eval.need_coverage_eval import (
    LABELS,
    classification_report,
    entry_at_threshold,
    verdict_from_hits,
)

GOLD = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'eval', 'need_gold.json')


def _gold():
    with open(GOLD, encoding='utf-8') as handle:
        return json.load(handle)


def test_gold_schema_is_complete_and_consistent():
    gold = _gold()
    assert set(gold['verdicts']) == set(LABELS)
    qids = [q['qid'] for q in gold['queries']]
    assert len(qids) == len(set(qids)) and 10 <= len(qids) <= 15
    for query in gold['queries']:
        need_ids = [n['id'] for n in query['needs']]
        assert len(need_ids) == len(set(need_ids)) and need_ids
        for need in query['needs']:
            assert need['label'] and need['query'] and isinstance(need['terms'], list)
        assert len(query['shops']) == 3
        assert {s['selected_by'] for s in query['shops']} == {
            'semantic_top',
            'lexical_top',
            'random',
        }
        for shop in query['shops']:
            assert sorted(j['need_id'] for j in shop['judgments']) == sorted(need_ids)
            for judgment in shop['judgments']:
                assert judgment['gold_verdict'] in LABELS
                assert judgment['status'] in ('draft_claude', 'verified')
                if judgment['gold_verdict'] == 'tidak_dibahas':
                    assert judgment['gold_review_ids'] == []
                else:
                    assert judgment['gold_review_ids'], (query['qid'], shop['name'], judgment)


def test_classification_report_metrics():
    pairs = [
        ('didukung', 'didukung'),
        ('didukung', 'tidak_dibahas'),  # absence error
        ('tidak_dibahas', 'didukung'),  # hallucinated support
        ('tidak_dibahas', 'tidak_dibahas'),
        ('campuran', 'didukung'),
    ]
    rep = classification_report(pairs)
    assert rep['n'] == 5 and rep['accuracy'] == 0.4
    assert rep['absence_error_n'] == 1 and rep['absence_error'] == round(1 / 3, 3)
    assert rep['hallucinated_support_n'] == 1 and rep['hallucinated_support'] == 0.5
    assert rep['confusion']['campuran']['didukung'] == 1
    assert rep['per_class']['didukung']['precision'] == round(1 / 3, 3)
    assert rep['per_class']['dikeluhkan']['support'] == 0


def test_verdict_and_entry_recomputed_per_threshold():
    hits = [
        {
            'review_id': 1,
            'clause': 'musholanya bersih',
            'sim': 0.91,
            'source': 'semantic',
            'polarity': 'positive',
        },
        {
            'review_id': 2,
            'clause': 'tempatnya nyaman',
            'sim': 0.86,
            'source': 'semantic',
            'polarity': 'positive',
        },
        {
            'review_id': 3,
            'clause': 'mushola sempit',
            'sim': None,
            'source': 'lexical',
            'polarity': 'negative',
        },
    ]
    assert verdict_from_hits(hits, threshold=0.95) == 'dikeluhkan'
    assert verdict_from_hits(hits, threshold=0.90) == 'campuran'
    assert verdict_from_hits(hits, threshold=None, use_semantic=False) == 'dikeluhkan'
    assert verdict_from_hits(hits, threshold=0.80, use_lexical=False) == 'didukung'
    entry = {'all_hits': hits, 'candidates': [dict(h, id=f'c{i}') for i, h in enumerate(hits)]}
    narrowed = entry_at_threshold(entry, 0.90)
    assert narrowed['n_reviews'] == 2 and narrowed['best_sim'] == 0.91
    assert [c['review_id'] for c in narrowed['candidates']] == [1, 3]
