"""Query Intent Classifier: kueri → strategi penelusuran (sparse / dense / hybrid)."""

import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from query_intent_classifier import (  # noqa: E402
    MODE_DENSE,
    MODE_HYBRID,
    MODE_SPARSE,
    classify_retrieval_strategy,
    intent_min_candidates,
    normalize_mode,
)

PROFILES = [
    {'name': 'Upz Coffee Space', 'address': 'Jl. Komp. Perdana Square, Parit Tokaya, Kec. Pontianak Sel., Kota Pontianak'},
    {'name': 'Anomali Coffee & Kitchen - Pontianak', 'address': 'Jl. Mujahidin No.4, Akcaya, Kec. Pontianak Sel.'},
    {'name': 'Tropic di Suprapto', 'address': 'Jl. Aris Margono No.11, Benua Melayu Darat, Kec. Pontianak Sel.'},
]


def _mode(query, **kw):
    kw.setdefault('profiles', PROFILES)
    return classify_retrieval_strategy(query_text=query, **kw)


class FreeTextRoutingTests(unittest.TestCase):
    def test_exact_facility_goes_sparse(self):
        for q in (
            'kafe ada musholla dan parkir luas',
            'kopi buka 24 jam',
            'ada colokan dan wifi kencang',
        ):
            with self.subTest(q=q):
                result = _mode(q)
                self.assertEqual(result.mode, MODE_SPARSE)
                self.assertEqual(result.reason, 'exact_attribute')

    def test_exact_place_goes_sparse(self):
        self.assertEqual(_mode('anomali').mode, MODE_SPARSE)
        self.assertEqual(_mode('kopi di perdana').reason, 'exact_place')

    def test_real_place_with_vibe_goes_hybrid(self):
        for q in ('kafe tenang di jalan mujahidin', 'suasana upz buat nugas'):
            with self.subTest(q=q):
                result = _mode(q)
                self.assertEqual(result.mode, MODE_HYBRID)
                self.assertEqual(result.reason, 'real_place_with_vibe')

    def test_attribute_with_vibe_goes_hybrid(self):
        result = _mode('coffee shop yang nyaman untuk belajar ada musala dan ruangan dingin')
        self.assertEqual(result.mode, MODE_HYBRID)
        self.assertEqual(result.reason, 'attribute_with_vibe')

    def test_vibe_only_goes_hybrid(self):
        self.assertEqual(_mode('tempat adem buat healing').mode, MODE_HYBRID)
        self.assertEqual(_mode('cafe estetik buat foto').mode, MODE_HYBRID)

    def test_no_lexical_anchor_goes_dense(self):
        result = _mode('tempat buat lupain mantan', sparse_tokens=[])
        self.assertEqual(result.mode, MODE_DENSE)

    def test_orchestrator_vibe_pattern_counts_as_vibe(self):
        result = _mode('kopi buka 24 jam', orchestration_patterns=['vibe_subjective'])
        self.assertEqual(result.mode, MODE_HYBRID)

    def test_unclear_query_defaults_to_hybrid(self):
        result = _mode('rekomendasi kopi', sparse_tokens=['kopi'])
        self.assertEqual(result.mode, MODE_HYBRID)
        self.assertEqual(result.reason, 'ambiguous_default')


class PillRoutingTests(unittest.TestCase):
    def test_facility_pills_only_go_sparse(self):
        result = classify_retrieval_strategy(attribute_pills=['musholla', 'parkir_luas'])
        self.assertEqual(result.mode, MODE_SPARSE)

    def test_activity_pill_goes_hybrid(self):
        result = classify_retrieval_strategy(activity_pills=['gaming'])
        self.assertEqual(result.mode, MODE_HYBRID)

    def test_ambience_pill_goes_hybrid(self):
        result = classify_retrieval_strategy(attribute_pills=['suasana_tenang', 'wifi_kencang'])
        self.assertEqual(result.mode, MODE_HYBRID)

    def test_flat_pill_list_is_split(self):
        self.assertEqual(classify_retrieval_strategy(pills=['musholla']).mode, MODE_SPARSE)
        self.assertEqual(classify_retrieval_strategy(pills=['kerja', 'wifi_kencang']).mode, MODE_HYBRID)


class ConfigTests(unittest.TestCase):
    @patch.dict(os.environ, {'COFIND_QUERY_INTENT_ROUTING': 'false'})
    def test_routing_disabled_always_hybrid(self):
        result = classify_retrieval_strategy(attribute_pills=['musholla'])
        self.assertEqual(result.mode, MODE_HYBRID)
        self.assertEqual(result.reason, 'routing_disabled')

    def test_normalize_mode_aliases(self):
        self.assertEqual(normalize_mode('bm25'), MODE_SPARSE)
        self.assertEqual(normalize_mode('dense_only'), MODE_DENSE)
        self.assertEqual(normalize_mode(None), MODE_HYBRID)
        self.assertEqual(normalize_mode('ngawur'), MODE_HYBRID)

    @patch.dict(os.environ, {'COFIND_INTENT_MIN_CANDIDATES': '5'})
    def test_min_candidates_capped_by_limit(self):
        self.assertEqual(intent_min_candidates(), 5)
        self.assertEqual(intent_min_candidates(3), 3)


if __name__ == '__main__':
    unittest.main()
