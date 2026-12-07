"""Modul rekomendasi bisa diimpor tanpa wiring dan simbol inti pipeline tersedia."""

from __future__ import annotations

import os
import unittest


class RecommendationImportTests(unittest.TestCase):
    def test_pipeline_progress_map(self):
        import recommendation.pipeline as pipeline

        prog = pipeline._recommendation_progress('start')
        self.assertEqual(prog[0], 'progress')
        self.assertIn('percent', prog[1])

    def test_pill_scoring_path_no_name_error(self):
        """Jalur Fase 2 pill memanggil _score_shop_by_user_reviews (regresi NameError)."""
        os.environ.setdefault('COFIND_SEMANTIC_GATE', 'false')
        from recommendation.stats import _score_shop_by_user_reviews

        profile = {
            'place_id': 'test-shop',
            'reviews': [
                {'text': 'Tempat instagrammable dan AC dingin, toilet bersih.', 'rating': 5},
            ],
            'community_signals': {'rating_counts': {'love': 2, 'like': 1}},
        }
        pills = ['photogenic', 'ruangan_dingin', 'toilet_bersih']
        detail = _score_shop_by_user_reviews(profile, pills, search_keywords=['photogenic'])
        self.assertIn('per_pill_stats', detail)
        self.assertTrue(detail['per_pill_stats'].get('photogenic'))


if __name__ == '__main__':
    unittest.main()
