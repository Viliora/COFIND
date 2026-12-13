"""Regresi: pencarian admin (Users, Reviews, Reports) harus menghasilkan SQL yang valid.

Bug lama: `''` di dalam string SQL hilang saat kutip diubah, sehingga terbentuk
`COALESCE(p.full_name, )` dan setiap pencarian berteks gagal 500. Tes ini menjalankan
ketiga endpoint dengan `?search=` memakai koneksi palsu yang merekam SQL (tanpa DB).
"""

from __future__ import annotations

import re
import unittest
from unittest.mock import patch

import app as app_module

_BROKEN_COALESCE = re.compile(r'COALESCE\([^()]*,\s*\)')
_ADMIN = {'id': 1, 'username': 'admin', 'is_admin': True}


class _RecordingCursor:
    def __init__(self, log):
        self._log = log

    def execute(self, sql, params=None):
        self._log.append(sql)
        return self

    def fetchone(self):
        return (0,)

    def fetchall(self):
        return []


class _RecordingConnection:
    def __init__(self, log):
        self._log = log

    def cursor(self):
        return _RecordingCursor(self._log)

    def commit(self):
        pass

    def close(self):
        pass


class AdminSearchSqlTests(unittest.TestCase):
    def setUp(self):
        self.sql_log: list[str] = []
        self.client = app_module.app.test_client()
        patchers = [
            patch('api.admin_routes.require_admin', return_value=(_ADMIN, None)),
            patch(
                'api.admin_routes.get_connection',
                side_effect=lambda: _RecordingConnection(self.sql_log),
            ),
        ]
        for p in patchers:
            p.start()
            self.addCleanup(p.stop)

    def _search(self, url, must_contain):
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))
        joined = '\n'.join(self.sql_log)
        self.assertIsNone(_BROKEN_COALESCE.search(joined), joined)
        for fragment in must_contain:
            self.assertIn(fragment, joined)

    def test_users_search(self):
        self._search(
            '/api/admin/users?search=andi',
            ["LOWER(COALESCE(p.full_name, '')) LIKE %s"],
        )

    def test_reviews_search(self):
        self._search(
            '/api/admin/reviews?search=wifi',
            [
                "LOWER(COALESCE(r.review_text, '')) LIKE %s",
                "LOWER(COALESCE(c.name, '')) LIKE %s",
            ],
        )

    def test_review_reports_search_and_status(self):
        self._search(
            '/api/admin/review-reports?search=spam&status=pending',
            [
                "LOWER(COALESCE(rr.report_reason, '')) LIKE %s",
                "LOWER(COALESCE(rr.status, 'pending')) = %s",
            ],
        )


if __name__ == '__main__':
    unittest.main()
