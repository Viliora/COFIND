"""Lajur atribut RRF, perluasan kutipan pendek, dan cache embedding ulasan."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault('COFIND_SEMANTIC_GATE', 'false')

from retrieval.hybrid import (
    _phrase_regex,
    attribute_evidence_scores,
    attribute_phrases,
    review_supports_attribute,
)

MAPPING = {
    'buka_24_jam': {'review_keywords': ['24 jam', '24 hours', 'nonstop']},
    'live_music': {'review_keywords': ['live music', 'akustik', 'band']},
    'musholla': {'review_keywords': ['musholla', 'mushola', 'sholat']},
}


def _profile(pid, texts, hours=''):
    return {
        'place_id': pid,
        'name': pid,
        'opening_hours_display': hours,
        'reviews': [{'id': i, 'text': t} for i, t in enumerate(texts)],
    }


class AttributePhraseTests(unittest.TestCase):
    def test_phrases_drop_pill_key_and_dedupe(self):
        with patch(
            'query.expansion.pill_expansion_phrases', return_value=['24 jam', 'open 24 hours']
        ):
            phrases = attribute_phrases('buka_24_jam', MAPPING)
        self.assertEqual(phrases, ['24 jam', '24 hours', 'nonstop', 'open 24 hours'])

    def test_word_boundary_and_negation(self):
        pattern = _phrase_regex(['ac', 'musholla'])
        self.assertTrue(review_supports_attribute('Ruangannya pakai AC dingin', pattern))
        self.assertFalse(
            review_supports_attribute('acnya kurang terasa', pattern)
        )  # 'acnya' bukan 'ac'
        self.assertFalse(review_supports_attribute('sayang tidak ada musholla di sini', pattern))
        self.assertTrue(
            review_supports_attribute('tidak ramai, musholla bersih', _phrase_regex(['musholla']))
        )


class AttributePillsInTextTests(unittest.TestCase):
    def test_detects_facilities_and_respects_negation(self):
        from retrieval.hybrid import attribute_pills_in_text

        mapping = dict(MAPPING, ramah_anak={'review_keywords': ['anak', 'kids']})
        with patch('query.expansion.pill_expansion_phrases', return_value=[]):
            found = attribute_pills_in_text(
                ['ada mushola, buka 24 jam, tidak banyak anak kecil'],
                mapping,
                ['buka_24_jam', 'live_music', 'musholla', 'ramah_anak'],
            )
        self.assertEqual(found, ['buka_24_jam', 'musholla'])


class AttributeScoreTests(unittest.TestCase):
    def setUp(self):
        self.profiles = {
            'jam-review': _profile(
                'jam-review', ['buka 24 jam enak', 'nonstop sampai pagi', 'kopi enak']
            ),
            'jam-profile': _profile('jam-profile', ['kopi enak'], hours='Senin: Buka 24 jam'),
            'music': _profile('music', ['ada live music tiap malam']),
            'none': _profile('none', ['kopinya enak', 'tidak ada live music']),
        }

    def test_scores_reviews_and_opening_hours(self):
        with patch('query.expansion.pill_expansion_phrases', return_value=[]):
            scores, hits = attribute_evidence_scores(
                self.profiles,
                ['buka_24_jam', 'live_music'],
                MAPPING,
            )
        self.assertNotIn('none', scores)  # negasi bukan bukti
        self.assertAlmostEqual(scores['jam-profile'], 1.0)  # jam buka 24 jam = cakupan penuh
        self.assertAlmostEqual(scores['jam-review'], round(2 / 3, 4))
        self.assertAlmostEqual(scores['music'], round(1 / 3, 4))
        self.assertEqual(hits['jam-review'], 2)

    def test_lane_promotes_shop_with_attribute_evidence(self):
        from retrieval.hybrid import _hybrid_retrieve_rrf_core

        profiles = list(self.profiles.values())
        common = dict(
            bm25_tokens=['kopi'],
            dense_query_text='',
            quality_by_place={},
            top_k=4,
            dense_query_tokens=[],
            dense_primary_tokens=[],
            activity_matcher=None,
            query_tokens_out=[],
            query_text_out='',
            activity_tokens_out=[],
            attribute_tokens_out=[],
            activity_query_text_out='',
            activity_matcher_out={},
            pill_mapping=MAPPING,
            retrieval_mode='sparse',
        )
        bm25 = {'none': 3.0, 'music': 2.0, 'jam-review': 1.0, 'jam-profile': 0.5}
        with (
            patch('retrieval.hybrid.score_bm25_for_hybrid_retrieval', return_value=(bm25, {})),
            patch('query.expansion.pill_expansion_phrases', return_value=[]),
        ):
            without = _hybrid_retrieve_rrf_core(
                profiles, telemetry={}, attribute_pills=[], **common
            )
            with_attr = _hybrid_retrieve_rrf_core(
                profiles,
                telemetry={},
                attribute_pills=['buka_24_jam'],
                **common,
            )
        self.assertEqual(without['candidates'][0]['place_id'], 'none')
        ids = [c['place_id'] for c in with_attr['candidates']]
        self.assertLess(ids.index('jam-review'), ids.index('none'))
        self.assertEqual(with_attr['telemetry']['attribute_lane_matched'], 2)


class ShortQuoteTests(unittest.TestCase):
    def test_short_clause_expands_to_source_sentence(self):
        from recommendation.quote_snippet import expand_short_snippet

        full = 'Tempatnya luas. Mau kerja juga bisa disini karena colokan banyak. Kopi enak'
        self.assertEqual(
            expand_short_snippet(full, 'Mau kerja'),
            'Mau kerja juga bisa disini karena colokan banyak',
        )
        self.assertEqual(
            expand_short_snippet('utk kerja', 'utk kerja'), 'utk kerja'
        )  # tetap pendek

    def test_quote_too_short(self):
        from recommendation.helpers import _quote_too_short

        self.assertTrue(_quote_too_short('utk kerja'))
        self.assertTrue(_quote_too_short('meeting room'))
        self.assertFalse(_quote_too_short('cocok buat nugas atau wfh'))

    def test_normalize_drops_short_but_never_empties_list(self):
        from recommendation.quote_snippet import normalize_evidence_quotes_for_modal

        ev = normalize_evidence_quotes_for_modal(
            {
                'modal_display_quotes': [
                    {'quote': 'utk kerja'},
                    {'quote': 'tempatnya nyaman buat kerja lama'},
                ],
                'review_quotes': [{'quote': 'meeting room'}],
            }
        )
        self.assertEqual(
            [r['quote'] for r in ev['modal_display_quotes']], ['tempatnya nyaman buat kerja lama']
        )
        self.assertEqual([r['quote'] for r in ev['review_quotes']], ['meeting room'])


class EmbeddingMemoTests(unittest.TestCase):
    def setUp(self):
        from retrieval import embedding_store as store

        self.store = store
        store.clear_embedding_memo()

    def tearDown(self):
        self.store.clear_embedding_memo()

    def test_second_fetch_hits_memo_and_remembers_missing(self):
        import numpy as np

        calls = []

        def fake_query(ids):
            calls.append(list(ids))
            return {1: (np.zeros(3, dtype=np.float32), 'h1', 'm')}

        with (
            patch.object(self.store, 'use_pgvector_store', return_value=True),
            patch.object(self.store, '_query_embeddings', side_effect=fake_query),
        ):
            self.store.prefetch_embeddings([1, 2])
            out = self.store.fetch_embeddings([1, 2])
        self.assertEqual(calls, [[1, 2]])  # satu query untuk semua; 2 dicatat tidak ada
        self.assertEqual(list(out), [1])

    def test_forget_after_upsert(self):
        import numpy as np

        with (
            patch.object(self.store, 'use_pgvector_store', return_value=True),
            patch.object(
                self.store,
                '_query_embeddings',
                return_value={5: (np.zeros(3, dtype=np.float32), 'h', 'm')},
            ),
        ):
            self.store.fetch_embeddings([5])
        self.store._forget_embedding(5)
        self.assertNotIn(5, self.store._EMBEDDING_MEMO)


if __name__ == '__main__':
    unittest.main()
