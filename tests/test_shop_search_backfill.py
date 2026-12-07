"""Unit test backfill_shop_review_tsv (tanpa DB live)."""

from __future__ import annotations

import unittest
from unittest.mock import patch


class TestShopSearchBackfill(unittest.TestCase):
    def setUp(self):
        # Tanpa ini test menyentuh lapisan DB dan diam-diam butuh DATABASE_URL.
        patcher = patch('shop_search_store.load_coffee_shop_profile', return_value={})
        patcher.start()
        self.addCleanup(patcher.stop)

    @patch('shop_search_store.refresh_shop_search_document', return_value=True)
    @patch('shop_search_store.get_reviews_for_shop')
    @patch('shop_search_store.ensure_coffee_shop_search_columns', return_value=True)
    def test_backfill_counts_ok(self, _ensure, mock_reviews, mock_refresh):
        mock_reviews.return_value = {
            'reviews': [{'text': 'wifi kencang colokan banyak'}],
        }
        from shop_search_store import backfill_shop_review_tsv

        summary = backfill_shop_review_tsv(['p1', 'p2'], dry_run=False)
        self.assertEqual(summary['total'], 2)
        self.assertEqual(summary['ok'], 2)
        self.assertEqual(summary['failed'], 0)
        self.assertEqual(mock_refresh.call_count, 2)

    @patch('shop_search_store.get_reviews_for_shop')
    @patch('shop_search_store.ensure_coffee_shop_search_columns', return_value=True)
    def test_dry_run_skips_refresh(self, _ensure, mock_reviews):
        mock_reviews.return_value = {'reviews': [{'text': 'tenang buat nugas'}]}
        from shop_search_store import backfill_shop_review_tsv

        with patch('shop_search_store.refresh_shop_search_document') as mock_refresh:
            summary = backfill_shop_review_tsv(['p1'], dry_run=True)
            mock_refresh.assert_not_called()
        self.assertTrue(summary['dry_run'])
        self.assertEqual(summary['ok'], 1)

    @patch('shop_search_store.refresh_shop_search_document', return_value=False)
    @patch('shop_search_store.get_reviews_for_shop')
    @patch('shop_search_store.ensure_coffee_shop_search_columns', return_value=True)
    def test_backfill_tracks_failed_place_id(self, _ensure, mock_reviews, _refresh):
        mock_reviews.return_value = {'reviews': [{'text': 'ada musholla bersih'}]}
        from shop_search_store import backfill_shop_review_tsv

        summary = backfill_shop_review_tsv(['missing_shop'], dry_run=False)
        self.assertEqual(summary['failed'], 1)
        self.assertIn('missing_shop', summary['failed_place_ids'])

    @patch('shop_search_store.get_reviews_for_shop')
    @patch('shop_search_store.ensure_coffee_shop_search_columns', return_value=True)
    def test_empty_reviews_skipped_empty_count(self, _ensure, mock_reviews):
        mock_reviews.return_value = {'reviews': []}
        from shop_search_store import backfill_shop_review_tsv

        with patch('shop_search_store.refresh_shop_search_document', return_value=True):
            summary = backfill_shop_review_tsv(['p_empty'], dry_run=False)
        self.assertEqual(summary['skipped_empty'], 1)


if __name__ == '__main__':
    unittest.main()
