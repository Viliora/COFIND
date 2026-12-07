"""Aside Latest Reviews — urutan input_at & filter komunitas."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from features.reviews import (
    _cofind_community_review_source_sql,
    _review_input_timestamp_sql,
    get_latest_reviews,
)


class GetLatestReviewsTests(unittest.TestCase):
    def test_sql_helpers(self):
        self.assertIn('cofind', _cofind_community_review_source_sql('r'))
        self.assertIn('ingested_at', _review_input_timestamp_sql('r'))

    @patch('features.reviews.get_db_connection')
    def test_orders_by_input_timestamp(self, mock_conn_fn):
        cursor = MagicMock()
        conn = MagicMock()
        conn.cursor.return_value = cursor
        mock_conn_fn.return_value = conn

        cursor.description = [
            ('id',),
            ('place_id',),
            ('input_at',),
            ('username',),
            ('shop_name',),
            ('address',),
        ]
        cursor.execute.return_value.fetchall.return_value = [
            (2, 'ChIJb', '2026-11-23T10:00:00+00:00', 'alice', 'Kopi A', 'Jl. A'),
            (1, 'ChIJa', '2026-11-22T10:00:00+00:00', 'bob', 'Kopi B', 'Jl. B'),
        ]

        result = get_latest_reviews(10)
        self.assertTrue(result['success'])
        items = result['items']
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]['id'], 2)
        self.assertEqual(items[0]['username'], 'alice')
        self.assertEqual(items[0]['created_at'], '2026-11-23T10:00:00+00:00')

        sql = cursor.execute.call_args[0][0]
        self.assertIn('ingested_at', sql)
        self.assertIn('NULLS LAST', sql)
        self.assertIn(_cofind_community_review_source_sql('r'), sql)


if __name__ == '__main__':
    unittest.main()
