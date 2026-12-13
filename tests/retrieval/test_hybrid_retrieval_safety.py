"""Jaring pengaman Fase 2: RRF, rrf_norm, activity gate — offline, tanpa DB/LLM."""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault('COFIND_SEMANTIC_GATE', 'false')
os.environ['COFIND_RRF_K'] = '60'
os.environ['COFIND_RRF_POOL_SIZE'] = '50'
os.environ['COFIND_BM25_UNIT'] = 'shop'

from retrieval.hybrid import (  # noqa: E402
    _hybrid_retrieve_rrf_core,
    _lane_ranks,
    _tie_aware_ranks,
    activity_signal_tokens,
    blend_rrf_norm_with_quality,
    compile_activity_matcher,
    empty_activity_matcher,
    reciprocal_rank_fusion,
    retrieve_top_k,
    retrieve_top_k_by_text,
    shop_has_activity_signal,
)

MINI_PILL_LABELS = {
    'kerja': 'Kerja/WFC',
    'wifi_kencang': 'Wifi kencang',
    'parkir_luas': 'Parkir luas',
    'musholla': 'Ada musholla',
}

MINI_PILL_MAPPING = {
    'kerja': {
        'definition': 'Work from cafe dengan laptop.',
        'review_keywords': ['kerja', 'wfc', 'laptop', 'ngoding'],
        'facility_fields': {
            'popular_for': ['good_for_working_on_laptop'],
            'amenities': ['wifi'],
        },
    },
    'wifi_kencang': {
        'review_keywords': ['wifi kencang', 'internet stabil'],
        'facility_fields': {'amenities': ['wifi']},
    },
    'parkir_luas': {
        'review_keywords': ['parkir luas', 'parkir mudah'],
        'facility_fields': {'parking': ['lots_of_parking']},
    },
    'musholla': {
        'review_keywords': ['musholla', 'tempat sholat'],
        'facility_fields': {'amenities': ['musholla']},
    },
}


def make_profile(place_id: str, name: str, review_texts: list[str]) -> dict:
    return {
        'place_id': place_id,
        'name': name,
        'reviews': [{'text': t, 'rating': 5} for t in review_texts],
    }


class TestReciprocalRankFusion(unittest.TestCase):
    def test_single_list_rank_one_score(self):
        fused = reciprocal_rank_fusion([['shop-a']], k=60)
        self.assertAlmostEqual(fused['shop-a'], 1.0 / 61.0)

    def test_dual_list_overlap_orders_by_score(self):
        bm25_ranked = ['shop-a', 'shop-b', 'shop-c']
        dense_ranked = ['shop-b', 'shop-d', 'shop-a']
        fused = reciprocal_rank_fusion([bm25_ranked, dense_ranked], k=60)

        self.assertEqual(
            list(fused.keys()),
            sorted(fused, key=fused.get, reverse=True),
        )
        self.assertGreater(fused['shop-b'], fused['shop-a'])
        self.assertGreater(fused['shop-b'], fused['shop-c'])
        self.assertGreater(fused['shop-b'], fused['shop-d'])
        self.assertGreater(fused['shop-a'], fused['shop-c'])
        self.assertGreater(fused['shop-a'], fused['shop-d'])

    def test_empty_doc_id_skipped(self):
        fused = reciprocal_rank_fusion([['shop-a', '', '  ']], k=60)
        self.assertEqual(list(fused.keys()), ['shop-a'])

    def test_smaller_k_increases_top_rank_contribution(self):
        top_k1 = reciprocal_rank_fusion([['shop-a']], k=1)['shop-a']
        top_k60 = reciprocal_rank_fusion([['shop-a']], k=60)['shop-a']
        self.assertGreater(top_k1, top_k60)

    def test_mapping_lane_uses_given_fractional_rank(self):
        fused = reciprocal_rank_fusion([{'shop-a': 1.5, 'shop-b': 1.5}], k=60)
        self.assertAlmostEqual(fused['shop-a'], 1.0 / 61.5)
        self.assertAlmostEqual(fused['shop-a'], fused['shop-b'])


class TestLaneRanks(unittest.TestCase):
    def test_filters_near_zero_scores(self):
        profiles = {'a': {}, 'b': {}}
        raw = {'a': 1.0, 'b': 1e-12}
        ranks = _lane_ranks(raw, profiles, pool_size=10)
        self.assertEqual(ranks, {'a': 1.0})

    def test_respects_pool_size(self):
        profiles = {f'p{i}': {} for i in range(5)}
        raw = {f'p{i}': float(5 - i) for i in range(5)}
        ranks = _lane_ranks(raw, profiles, pool_size=2)
        self.assertEqual(ranks, {'p0': 1.0, 'p1': 2.0})

    def test_tied_scores_share_average_rank(self):
        profiles = {'a': {}, 'b': {}, 'c': {}, 'd': {}}
        raw = {'a': 0.1, 'b': 0.1, 'c': 0.1, 'd': 0.05}
        ranks = _lane_ranks(raw, profiles, pool_size=10)
        self.assertEqual(ranks, {'a': 2.0, 'b': 2.0, 'c': 2.0, 'd': 4.0})

    def test_tie_group_crossing_pool_boundary_is_kept_whole(self):
        profiles = {'a': {}, 'b': {}, 'c': {}, 'd': {}}
        raw = {'a': 0.3, 'b': 0.2, 'c': 0.2, 'd': 0.1}
        ranks = _lane_ranks(raw, profiles, pool_size=2)
        self.assertEqual(ranks, {'a': 1.0, 'b': 2.5, 'c': 2.5})

    def test_fusion_ignores_profile_order_for_tied_lane(self):
        sparse = {'a': 0.1, 'b': 0.1, 'c': 0.1}
        dense = {'a': 0.70, 'b': 0.80, 'c': 0.75}

        def fused(order):
            profiles = {pid: {} for pid in order}
            lanes = [_lane_ranks(sparse, profiles, 50), _lane_ranks(dense, profiles, 50)]
            return reciprocal_rank_fusion(lanes, k=60)

        self.assertEqual(fused(['a', 'b', 'c']), fused(['c', 'b', 'a']))
        self.assertEqual(list(fused(['a', 'b', 'c'])), ['b', 'c', 'a'])

    def test_tuple_keys_tie_only_when_all_parts_equal(self):
        keys = {'a': (1.0, 5), 'b': (1.0, 3), 'c': (1.0, 3), 'd': (0.5, 9)}
        ordered = sorted(keys, key=keys.get, reverse=True)
        ranks = _tie_aware_ranks(ordered, keys.get, pool_size=10)
        self.assertEqual(ranks, {'a': 1.0, 'b': 2.5, 'c': 2.5, 'd': 4.0})

    def test_order_mode_keeps_legacy_positions(self):
        profiles = {'a': {}, 'b': {}, 'c': {}}
        raw = {'a': 0.1, 'b': 0.1, 'c': 0.1}
        with patch.dict(os.environ, {'COFIND_RRF_TIES': 'order'}):
            ranks = _lane_ranks(raw, profiles, pool_size=10)
        self.assertEqual(ranks, {'a': 1.0, 'b': 2.0, 'c': 3.0})


class TestRrfNormAndQualityBlend(unittest.TestCase):
    def test_rrf_norm_divides_by_max(self):
        scores = {'a': 0.02, 'b': 0.04}
        max_rrf = max(scores.values())
        rrf_norm_a, total_a, _ = blend_rrf_norm_with_quality(0.02, max_rrf)
        rrf_norm_b, total_b, _ = blend_rrf_norm_with_quality(0.04, max_rrf)
        self.assertAlmostEqual(total_a, rrf_norm_a)
        self.assertAlmostEqual(rrf_norm_a, 0.5)
        self.assertAlmostEqual(total_b, rrf_norm_b)
        self.assertAlmostEqual(rrf_norm_b, 1.0)

    def test_zero_max_rrf_yields_zero_norm(self):
        rrf_norm, total, _ = blend_rrf_norm_with_quality(0.0, 0.0)
        self.assertAlmostEqual(rrf_norm, 0.0)
        self.assertAlmostEqual(total, 0.0)

    def test_quality_none_uses_rrf_norm_only(self):
        rrf_norm, total, quality_s = blend_rrf_norm_with_quality(0.03, 0.06, None)
        self.assertIsNone(quality_s)
        self.assertAlmostEqual(total, rrf_norm)
        self.assertAlmostEqual(total, 0.5)
        _, total_q, _ = blend_rrf_norm_with_quality(
            0.03,
            0.06,
            0.8,
            quality_weight=0.1,
        )
        self.assertAlmostEqual(total_q, 0.9 * 0.5 + 0.1 * 0.8)


class TestHybridRetrieveRrfCoreMocked(unittest.TestCase):
    def _run_core(
        self,
        profiles,
        *,
        activity_pills=None,
        bm25_tokens=None,
    ):
        activity_pills = list(activity_pills or [])
        matcher = (
            compile_activity_matcher(
                activity_pills,
                pill_labels=MINI_PILL_LABELS,
                pill_mapping=MINI_PILL_MAPPING,
            )
            if activity_pills
            else empty_activity_matcher()
        )
        act_tokens = list(matcher.get('bm25_tokens') or [])
        telemetry: dict = {}
        return _hybrid_retrieve_rrf_core(
            profiles,
            bm25_tokens=bm25_tokens or ['kerja'],
            dense_query_text='kerja laptop wifi',
            quality_by_place={'shop-a': 0.8, 'shop-b': 0.2},
            top_k=5,
            query_tokens_out=['kerja'],
            query_text_out='kerja',
            activity_tokens_out=act_tokens,
            attribute_tokens_out=[],
            activity_query_text_out='kerja laptop',
            activity_matcher_out=matcher,
            telemetry=telemetry,
            activity_pills=activity_pills,
            activity_tokens_for_gate=act_tokens,
            activity_phrase_list=list(matcher.get('phrases') or []),
            activity_matcher=matcher if activity_pills else None,
        ), telemetry

    @patch('retrieval.hybrid.score_shops_dense')
    @patch('retrieval.fts.postgres_fts_enabled', return_value=False)
    @patch('retrieval.hybrid.score_shops_bm25_review_level')
    def test_score_detail_rrf_norm_in_unit_interval(self, mock_bm25_score, _mock_fts, mock_dense):
        mock_bm25_score.return_value = ({'shop-a': 2.0, 'shop-b': 1.0}, {})
        mock_dense.return_value = (
            {'shop-a': 0.9, 'shop-b': 0.95},
            {'pool': 'mock'},
        )
        profiles = [
            make_profile('shop-a', 'A', ['wifi bagus buat kerja laptop']),
            make_profile('shop-b', 'B', ['suasana tenang']),
        ]
        result, _ = self._run_core(profiles)
        # Lajur BM25 benar-benar dipalsukan (temuan T14: dulu patch mengenai fungsi yang tak dipanggil).
        mock_bm25_score.assert_called_once()
        mock_dense.assert_called_once()
        for item in result['candidates']:
            detail = item['score_detail']
            self.assertGreater(detail['rrf_score'], 0)
            self.assertGreaterEqual(detail['rrf_norm'], 0.0)
            self.assertLessEqual(detail['rrf_norm'], 1.0)

    @patch('retrieval.hybrid.score_shops_dense')
    @patch('retrieval.fts.postgres_fts_enabled', return_value=False)
    @patch('retrieval.hybrid.score_shops_bm25_review_level')
    def test_activity_list_boosts_without_dropping(self, mock_bm25_score, _mock_fts, mock_dense):
        mock_bm25_score.return_value = ({'shop-a': 1.0, 'shop-b': 3.0}, {})
        mock_dense.return_value = (
            {'shop-a': 0.5, 'shop-b': 0.2},
            {'pool': 'mock'},
        )
        profiles = [
            make_profile('shop-a', 'With signal', ['tempat favorit buat WFC dan laptop']),
            make_profile('shop-b', 'No signal', ['kopi enak tapi mahal']),
        ]
        telemetry: dict = {}
        matcher = compile_activity_matcher(
            ['kerja'],
            pill_labels=MINI_PILL_LABELS,
            pill_mapping=MINI_PILL_MAPPING,
        )
        act_tokens = list(matcher.get('bm25_tokens') or [])
        result = _hybrid_retrieve_rrf_core(
            profiles,
            bm25_tokens=['kerja'],
            dense_query_text='kerja laptop wifi',
            top_k=5,
            query_tokens_out=['kerja'],
            query_text_out='kerja',
            activity_tokens_out=act_tokens,
            attribute_tokens_out=[],
            activity_query_text_out='kerja laptop',
            activity_matcher_out=matcher,
            telemetry=telemetry,
            activity_pills=['kerja'],
            activity_tokens_for_gate=act_tokens,
            activity_phrase_list=list(matcher.get('phrases') or []),
            activity_matcher=matcher,
        )
        ids = [c['place_id'] for c in result['candidates']]
        # Tidak ada toko yang dibuang; toko dengan bukti aktivitas naik peringkat.
        self.assertEqual(set(ids), {'shop-a', 'shop-b'})
        self.assertEqual(ids[0], 'shop-a')
        self.assertEqual(int(telemetry.get('activity_lex_matched') or 0), 1)
        self.assertTrue(telemetry.get('activity_rrf'))

    @patch('retrieval.hybrid.score_shops_dense')
    @patch('retrieval.fts.postgres_fts_enabled', return_value=False)
    @patch('retrieval.hybrid.score_shops_bm25_review_level')
    def test_free_text_path_allows_shop_without_activity_signal(
        self, mock_bm25_score, _mock_fts, mock_dense
    ):
        mock_bm25_score.return_value = ({'shop-b': 2.0}, {})
        mock_dense.return_value = ({'shop-b': 0.8}, {'pool': 'mock'})
        profiles = [make_profile('shop-b', 'No activity', ['kopi enak'])]
        result = retrieve_top_k_by_text(
            profiles,
            query_tokens=['kopi'],
            dense_query_text='kopi enak',
            top_k=3,
        )
        self.assertEqual(len(result['candidates']), 1)
        self.assertEqual(result['candidates'][0]['place_id'], 'shop-b')

    @patch('retrieval.hybrid.score_shops_dense')
    @patch('retrieval.fts.postgres_fts_enabled', return_value=False)
    @patch('retrieval.hybrid.score_shops_bm25_review_level')
    def test_candidates_sorted_by_descending_score(self, mock_bm25_score, _mock_fts, mock_dense):
        mock_bm25_score.return_value = (
            {
                'shop-a': 1.0,
                'shop-b': 3.0,
                'shop-c': 2.0,
            },
            {},
        )
        mock_dense.return_value = (
            {'shop-a': 0.2, 'shop-b': 0.3, 'shop-c': 0.9},
            {'pool': 'mock'},
        )
        profiles = [
            make_profile('shop-a', 'A', ['kerja']),
            make_profile('shop-b', 'B', ['kerja']),
            make_profile('shop-c', 'C', ['kerja']),
        ]
        result, _ = self._run_core(profiles)
        scores = [c['score'] for c in result['candidates']]
        self.assertEqual(scores, sorted(scores, reverse=True))


class TestActivityGate(unittest.TestCase):
    def setUp(self):
        self.kerja_matcher = compile_activity_matcher(
            ['kerja'],
            pill_labels=MINI_PILL_LABELS,
            pill_mapping=MINI_PILL_MAPPING,
        )

    def test_rejection_clause_not_activity_signal(self):
        reviews = [{'text': 'Tidak cocok untuk kerja di sini, terlalu berisik.'}]
        self.assertFalse(
            shop_has_activity_signal(
                reviews,
                self.kerja_matcher.get('bm25_tokens') or [],
                activity_matcher=self.kerja_matcher,
            )
        )

    def test_kerja_wifi_lancar_has_signal(self):
        reviews = [{'text': 'wifi lancar buat kerja dan ngoding'}]
        self.assertTrue(
            shop_has_activity_signal(
                reviews,
                self.kerja_matcher.get('bm25_tokens') or [],
                activity_matcher=self.kerja_matcher,
            )
        )


class TestRetrieveTopKEntrypointsMocked(unittest.TestCase):
    @patch('retrieval.hybrid.score_shops_dense')
    @patch('retrieval.fts.postgres_fts_enabled', return_value=False)
    @patch('retrieval.hybrid.score_shops_bm25_review_level')
    def test_retrieve_top_k_enables_activity_rrf(self, mock_bm25_score, _mock_fts, mock_dense):
        mock_bm25_score.return_value = ({'shop-a': 1.0}, {})
        mock_dense.return_value = ({'shop-a': 0.5}, {'pool': 'mock'})
        profiles = [make_profile('shop-a', 'A', ['wifi lancar buat kerja'])]
        result = retrieve_top_k(
            profiles,
            ['kerja'],
            pill_labels=MINI_PILL_LABELS,
            pill_mapping=MINI_PILL_MAPPING,
            top_k=3,
            activity_pills=['kerja'],
            attribute_pills=[],
        )
        self.assertTrue(result['telemetry'].get('activity_rrf'))
        self.assertGreaterEqual(int(result['telemetry'].get('activity_lex_matched') or 0), 1)
        self.assertTrue(result['telemetry'].get('pill_retrieval_unified'))

    @patch('retrieval.hybrid.score_shops_dense')
    @patch('retrieval.fts.postgres_fts_enabled', return_value=False)
    @patch('retrieval.hybrid.score_shops_bm25_review_level')
    def test_retrieve_top_k_by_text_has_no_metadata_gate(
        self, mock_bm25_score, _mock_fts, mock_dense
    ):
        mock_bm25_score.return_value = ({'shop-a': 1.0}, {})
        mock_dense.return_value = ({'shop-a': 0.5}, {'pool': 'mock'})
        profiles = [make_profile('shop-a', 'A', ['kopi enak'])]
        result = retrieve_top_k_by_text(
            profiles,
            query_tokens=['kopi'],
            dense_query_text='kopi enak',
            top_k=3,
        )
        self.assertNotIn('metadata_gate', result['candidates'][0])


if __name__ == '__main__':
    unittest.main()
