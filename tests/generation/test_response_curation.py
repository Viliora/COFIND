"""Response Curation: seleksi toko 1-3 berbasis bukti, tanpa reranker."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault('COFIND_SEMANTIC_GATE', 'false')

from generation.curation import (
    REASON_NO_NEED_EVIDENCE,
    REASON_NO_QUOTES,
    REASON_NO_SUMMARY,
    curate_entries,
    curate_entry,
    curation_pool_size,
    merge_summary_stats,
    run_batched_curation,
)

MAPPING = {
    'buka_24_jam': {'review_keywords': ['24 jam', 'nonstop']},
    'musholla': {'review_keywords': ['musholla', 'mushola']},
    'kerja': {'review_keywords': ['kerja', 'wfc', 'laptopan']},
}


def _entry(pid, quotes, summary='Ringkasan terverifikasi.', contexts=None, needs=None):
    entry = {
        'place_id': pid,
        'name': pid,
        'explanation': summary,
        'supporting_evidence': {
            'modal_display_quotes': [{'quote': q} for q in quotes],
            'faithfulness_contexts': list(contexts or []),
        },
    }
    if needs is not None:
        entry['need_coverage'] = {
            'needs': [{'label': label, 'verdict': verdict} for label, verdict in needs]
        }
    return entry


def _matcher(pills=('kerja',)):
    from retrieval.hybrid import compile_activity_matcher

    labels = {p: p for p in pills}
    return compile_activity_matcher(list(pills), pill_labels=labels, pill_mapping=MAPPING)


class CurateEntryTests(unittest.TestCase):
    def _run(self, entry, activity=(), attribute=(), hours=''):
        return curate_entry(
            entry,
            activity_pills=list(activity),
            attribute_pills=list(attribute),
            activity_matcher=_matcher(activity) if activity else None,
            pill_mapping=MAPPING,
            opening_hours=hours,
        )

    def test_activity_with_evidence_passes(self):
        ok, reason, _ = self._run(_entry('a', ['cocok buat wfc seharian']), activity=['kerja'])
        self.assertTrue(ok)
        self.assertIsNone(reason)

    def test_activity_without_evidence_is_dropped(self):
        ok, reason, _ = self._run(_entry('a', ['kopinya enak dan murah']), activity=['kerja'])
        self.assertFalse(ok)
        self.assertEqual(reason, REASON_NO_NEED_EVIDENCE)

    def test_attribute_from_context_and_negation(self):
        good = _entry('a', ['tempatnya luas dan nyaman'], contexts=['ada mushola yang bersih'])
        bad = _entry(
            'b', ['tempatnya luas dan nyaman'], contexts=['sayang tidak ada musholla di sini']
        )
        self.assertTrue(self._run(good, attribute=['musholla'])[0])
        self.assertEqual(self._run(bad, attribute=['musholla'])[1], REASON_NO_NEED_EVIDENCE)

    def test_24_jam_from_opening_hours(self):
        entry = _entry('a', ['kopinya enak banget di sini'])
        self.assertFalse(self._run(entry, attribute=['buka_24_jam'])[0])
        self.assertTrue(self._run(entry, attribute=['buka_24_jam'], hours='Senin: Buka 24 jam')[0])

    def test_activity_or_attribute_is_enough(self):
        entry = _entry('a', ['ada mushola nyaman dan bersih'])
        ok, _, detail = self._run(entry, activity=['kerja'], attribute=['musholla'])
        self.assertTrue(ok)
        self.assertEqual(detail['attribute_supported'], ['musholla'])
        self.assertFalse(detail['activity_supported'])

    def test_general_free_text_only_needs_quotes(self):
        self.assertTrue(self._run(_entry('a', ['kopinya enak banget']))[0])

    def test_free_text_need_absent_is_dropped(self):
        entry = _entry('a', ['kopinya enak'], needs=[('game kartu', 'tidak_dibahas')])
        ok, reason, _ = self._run(entry)
        self.assertFalse(ok)
        self.assertEqual(reason, REASON_NO_NEED_EVIDENCE)

    def test_free_text_need_complained_is_dropped(self):
        entry = _entry('a', ['berisik banget'], needs=[('tenang', 'dikeluhkan')])
        self.assertEqual(self._run(entry)[1], REASON_NO_NEED_EVIDENCE)

    def test_free_text_one_supported_need_is_enough(self):
        entry = _entry(
            'a',
            ['ada uno di kasir'],
            needs=[('game kartu', 'didukung'), ('musala', 'tidak_dibahas')],
        )
        ok, _, detail = self._run(entry)
        self.assertTrue(ok)
        self.assertEqual(detail['need_supported'], ['game kartu'])

    def test_free_text_mixed_need_passes(self):
        entry = _entry('a', ['kadang ramai'], needs=[('tenang', 'campuran')])
        self.assertTrue(self._run(entry)[0])

    def test_missing_summary_or_quotes(self):
        self.assertEqual(
            self._run(_entry('a', ['kopi enak banget'], summary=''))[1], REASON_NO_SUMMARY
        )
        self.assertEqual(self._run(_entry('a', []))[1], REASON_NO_QUOTES)


class CurateEntriesTests(unittest.TestCase):
    def test_keeps_order_and_reports_dropped(self):
        entries = [
            _entry('a', ['kopinya enak dan murah']),
            _entry('b', ['cocok buat wfc seharian']),
            _entry('c', ['laptopan di sini nyaman']),
        ]
        kept, dropped = curate_entries(
            entries,
            activity_pills=['kerja'],
            attribute_pills=[],
            activity_matcher=_matcher(),
            pill_mapping=MAPPING,
        )
        self.assertEqual([e['place_id'] for e in kept], ['b', 'c'])
        self.assertEqual(
            [(d['place_id'], d['reason']) for d in dropped], [('a', REASON_NO_NEED_EVIDENCE)]
        )

    def test_all_dropped_gives_empty(self):
        kept, dropped = curate_entries(
            [_entry('a', ['kopinya enak dan murah'])],
            activity_pills=['kerja'],
            attribute_pills=[],
            activity_matcher=_matcher(),
            pill_mapping=MAPPING,
        )
        self.assertEqual(kept, [])
        self.assertEqual(len(dropped), 1)


class BatchedCurationOrderTests(unittest.TestCase):
    def _run(self, candidates, entries_by_pid, max_rec=3):
        gen = run_batched_curation(
            candidates,
            max_rec=max_rec,
            prepare=lambda shop: None,
            summarize=lambda batch: ([entries_by_pid[s['place_id']] for s in batch], {}),
            activity_pills=[],
            attribute_pills=[],
            activity_matcher=None,
            pill_mapping=MAPPING,
        )
        while True:
            try:
                next(gen)
            except StopIteration as done:
                return done.value

    def test_absent_shops_replaced_and_more_supported_first(self):
        candidates = [{'place_id': p, 'score': s} for p, s in zip('abcde', (5, 4, 3, 2, 1))]
        entries = {
            'a': _entry('a', ['q'], needs=[('game kartu', 'tidak_dibahas')]),
            'b': _entry('b', ['q'], needs=[('game kartu', 'didukung')]),
            'c': _entry('c', ['q'], needs=[('game kartu', 'tidak_dibahas')]),
            'd': _entry('d', ['q'], needs=[('game kartu', 'didukung'), ('tenang', 'didukung')]),
            'e': _entry('e', ['q'], needs=[('game kartu', 'campuran')]),
        }
        out = self._run(candidates, entries)
        self.assertEqual([e['place_id'] for e in out['recommendations']], ['d', 'b', 'e'])
        self.assertTrue(out['telemetry']['reordered_by_need'])
        self.assertEqual(out['telemetry']['batches'], 2)

    def test_all_absent_gives_empty(self):
        candidates = [{'place_id': p, 'score': 1} for p in 'ab']
        entries = {p: _entry(p, ['q'], needs=[('game kartu', 'tidak_dibahas')]) for p in 'ab'}
        out = self._run(candidates, entries)
        self.assertEqual(out['recommendations'], [])
        self.assertFalse(out['telemetry']['reordered_by_need'])


class ConfigAndStatsTests(unittest.TestCase):
    def test_pool_size_env(self):
        with patch.dict(os.environ, {'COFIND_CURATION_POOL': '4'}):
            self.assertEqual(curation_pool_size(), 4)
        with patch.dict(os.environ, {'COFIND_CURATION_POOL': 'abc'}):
            self.assertEqual(curation_pool_size(), 5)
        with patch.dict(os.environ, {'COFIND_CURATION_POOL': '99'}):
            self.assertEqual(curation_pool_size(), 20)

    def test_merge_summary_stats(self):
        merged = merge_summary_stats(
            [
                {
                    'summary_llm_count': 3,
                    'summary_fallback_count': 0,
                    'claim_verification': {
                        'enabled': True,
                        'shops': 3,
                        'checked': 8,
                        'dropped': 2,
                        'ms': 10.0,
                        'per_shop': [{'place_id': 'a'}],
                    },
                },
                {
                    'summary_llm_count': 1,
                    'summary_fallback_count': 1,
                    'claim_verification': {
                        'enabled': True,
                        'shops': 1,
                        'checked': 2,
                        'dropped': 1,
                        'ms': 5.5,
                        'per_shop': [{'place_id': 'd'}],
                    },
                },
            ]
        )
        self.assertEqual((merged['summary_llm_count'], merged['summary_fallback_count']), (4, 1))
        cv = merged['claim_verification']
        self.assertEqual((cv['shops'], cv['checked'], cv['dropped'], cv['ms']), (4, 10, 3, 15.5))
        self.assertEqual([r['place_id'] for r in cv['per_shop']], ['a', 'd'])


class BatchedCurationTests(unittest.TestCase):
    """Toko urutan 4-5 menggantikan yang gugur; hasil 1-3 toko."""

    def _shop(self, pid, score):
        return {'place_id': pid, 'name': pid, 'score': score, 'profile': {}, 'evidence': {}}

    def _run(self, good, prepare=lambda shop: None, order=('a', 'b', 'c', 'd', 'e'), max_rec=3):
        from generation.curation import run_batched_curation

        calls = []

        def summarize(batch):
            calls.append([s['place_id'] for s in batch])
            entries = [
                _entry(
                    s['place_id'],
                    ['cocok buat wfc seharian' if s['place_id'] in good else 'kopi enak banget'],
                )
                for s in batch
            ]
            return entries, {'summary_llm_count': len(batch), 'summary_fallback_count': 0}

        scores = {p: 0.9 - i * 0.1 for i, p in enumerate(order)}
        gen = run_batched_curation(
            [self._shop(p, scores[p]) for p in reversed(order)],  # urutan input sengaja acak
            max_rec=max_rec,
            prepare=prepare,
            summarize=summarize,
            activity_pills=['kerja'],
            attribute_pills=[],
            activity_matcher=_matcher(),
            pill_mapping=MAPPING,
            pool_size=5,
        )
        events = []
        while True:
            try:
                events.append(next(gen))
            except StopIteration as done:
                return done.value, calls, events

    def test_backfill_from_next_candidates(self):
        outcome, calls, events = self._run(good={'a', 'd', 'e'})
        self.assertEqual(calls, [['a', 'b', 'c'], ['d', 'e']])
        self.assertEqual([e['place_id'] for e in outcome['recommendations']], ['a', 'd', 'e'])
        self.assertEqual(events, [('batch', 3), ('batch', 2)])
        self.assertEqual(outcome['telemetry']['batches'], 2)
        self.assertEqual({d['place_id'] for d in outcome['telemetry']['dropped']}, {'b', 'c'})

    def test_can_return_fewer_than_three(self):
        outcome, calls, _ = self._run(good={'b'})
        self.assertEqual([e['place_id'] for e in outcome['recommendations']], ['b'])
        self.assertEqual(calls, [['a', 'b', 'c'], ['d', 'e']])  # pool habis, tidak dipaksakan 3

    def test_nothing_passes(self):
        outcome, _calls, _ = self._run(good=set())
        self.assertEqual(outcome['recommendations'], [])
        self.assertEqual(outcome['telemetry']['kept'], 0)

    def test_precheck_drop_skips_llm_and_pulls_next(self):
        outcome, calls, _ = self._run(
            good={'a', 'b', 'c', 'd', 'e'},
            prepare=lambda shop: 'contradiction' if shop['place_id'] == 'a' else None,
        )
        self.assertEqual(calls, [['b', 'c', 'd']])  # 'a' tidak pernah diringkas
        self.assertEqual([e['place_id'] for e in outcome['recommendations']], ['b', 'c', 'd'])
        self.assertEqual(outcome['telemetry']['dropped'][0]['reason'], 'contradiction')


if __name__ == '__main__':
    unittest.main()
