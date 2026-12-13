"""Hapus ulasan: indeks BM25 toko disegarkan, laporan ditutup (bukan dihapus), pros/cons
dibuat ulang saat jumlah ulasan turun. Semua tes memakai koneksi palsu (tanpa DB).
"""

from __future__ import annotations

import unittest
from datetime import datetime
from unittest.mock import patch

import app as app_module
from features.pros_cons import _should_refresh

_ADMIN = {'id': 1, 'username': 'admin', 'is_admin': True}


class _ScriptedCursor:
    """Cursor palsu: mencatat SQL; hasil fetch dipilih dari potongan teks SQL."""

    def __init__(self, log, results):
        self._log = log
        self._results = results
        self._last_sql = ''

    def execute(self, sql, params=None):
        self._last_sql = ' '.join(str(sql).split())
        self._log.append((self._last_sql, list(params or [])))
        return self

    def _match(self):
        for needle, rows in self._results.items():
            if needle in self._last_sql:
                return rows
        return []

    def fetchone(self):
        rows = self._match()
        return rows[0] if rows else None

    def fetchall(self):
        return list(self._match())


class _ScriptedConnection:
    def __init__(self, log, results):
        self._log = log
        self._results = results

    def cursor(self):
        return _ScriptedCursor(self._log, self._results)

    def commit(self):
        self._log.append(('COMMIT', []))

    def close(self):
        pass


class AdminReviewDeletionTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        self.sql_log: list[tuple[str, list]] = []
        self.results: dict[str, list] = {}
        for p in (
            patch('api.admin_routes.require_admin', return_value=(_ADMIN, None)),
            patch(
                'api.admin_routes.get_connection',
                side_effect=lambda: _ScriptedConnection(self.sql_log, self.results),
            ),
            patch('api.admin_routes.ensure_review_report_snapshot_columns', return_value=True),
        ):
            p.start()
            self.addCleanup(p.stop)
        refresh = patch('api.admin_routes.refresh_shop_search_documents_safely')
        self.refresh = refresh.start()
        self.addCleanup(refresh.stop)

    def _statements(self):
        return [sql for sql, _ in self.sql_log]

    def test_delete_review_closes_reports_and_refreshes_fts(self):
        self.results['SELECT place_id FROM reviews WHERE id'] = [('p1',)]

        resp = self.client.delete('/api/admin/reviews/42')

        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))
        statements = self._statements()
        self.assertFalse(any(s.startswith('DELETE FROM review_reports') for s in statements))
        snapshot_idx = next(i for i, s in enumerate(statements) if 'review_text_snapshot' in s)
        close_idx = next(i for i, s in enumerate(statements) if "SET status = 'resolved'" in s)
        delete_idx = statements.index('DELETE FROM reviews WHERE id = %s')
        self.assertLess(snapshot_idx, delete_idx)
        self.assertLess(close_idx, delete_idx)
        close_params = self.sql_log[close_idx][1]
        self.assertEqual(close_params[1:], ['Review dihapus admin.', 42])
        self.refresh.assert_called_once_with(['p1'])

    def test_delete_user_closes_reports_on_their_reviews_and_refreshes_each_shop(self):
        self.results['SELECT id FROM users WHERE id'] = [(5,)]
        self.results['SELECT id, place_id FROM reviews WHERE user_id'] = [
            (11, 'p2'),
            (12, 'p1'),
            (13, 'p1'),
        ]

        resp = self.client.delete('/api/admin/users/5')

        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))
        statements = self._statements()
        close_idx = next(i for i, s in enumerate(statements) if "SET status = 'resolved'" in s)
        delete_reviews_idx = statements.index('DELETE FROM reviews WHERE user_id = %s')
        self.assertLess(close_idx, delete_reviews_idx)
        self.assertEqual(self.sql_log[close_idx][1][1:], ['Akun penulis dihapus.', 11, 12, 13])
        self.refresh.assert_called_once_with(['p1', 'p2'])


class UserReviewDeletionTests(unittest.TestCase):
    @patch('retrieval.search_store.refresh_shop_search_documents_safely')
    @patch(
        'api.review_routes.delete_review',
        return_value={'success': True, 'message': 'Review deleted', 'place_id': 'p9'},
    )
    @patch('api.review_routes.require_authenticated_user', return_value=({'id': 7}, None))
    def test_own_review_delete_refreshes_fts(self, _auth, _delete, refresh):
        resp = app_module.app.test_client().delete('/api/reviews/3', json={})

        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))
        refresh.assert_called_once_with(['p9'])


class ProsConsRefreshRuleTests(unittest.TestCase):
    def _meta(self, count):
        return {
            'last_generated_at': datetime.utcnow().isoformat(),
            'review_count_at_last_generation': count,
        }

    def test_fewer_reviews_than_last_generation_triggers_refresh(self):
        self.assertTrue(_should_refresh(self._meta(10), 9))

    def test_unchanged_recent_generation_does_not_refresh(self):
        self.assertFalse(_should_refresh(self._meta(10), 10))
        self.assertFalse(_should_refresh(self._meta(10), 12))


if __name__ == '__main__':
    unittest.main()
