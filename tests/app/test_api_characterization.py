"""Tes karakterisasi API (jaring pengaman refactor Fase 2).

Mengunci permukaan HTTP sebelum `api/` dipecah atau dipindah paket:
- daftar (URL, method) yang terdaftar di Flask tidak boleh berubah;
- endpoint admin menolak permintaan tanpa token (401) sebelum menyentuh DB;
- endpoint rekomendasi meneruskan hasil pipeline apa adanya (JSON dan SSE).

Semua tes offline: autentikasi dan pipeline diganti stub.
"""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

import app as app_module

EXPECTED_ROUTES = {
    ('/', 'GET'),
    ('/api/admin/cache-health', 'GET'),
    ('/api/admin/dashboard', 'GET'),
    ('/api/admin/embedding-stats', 'GET'),
    ('/api/admin/facilities/<place_id>', 'GET'),
    ('/api/admin/facilities/<place_id>', 'PUT'),
    ('/api/admin/review-reports', 'GET'),
    ('/api/admin/review-reports/<int:report_id>', 'PUT'),
    ('/api/admin/reviews', 'GET'),
    ('/api/admin/reviews/<int:review_id>', 'DELETE'),
    ('/api/admin/settings', 'GET'),
    ('/api/admin/shops', 'GET'),
    ('/api/admin/shops', 'POST'),
    ('/api/admin/shops/<place_id>', 'DELETE'),
    ('/api/admin/shops/<place_id>', 'PUT'),
    ('/api/admin/shops/<place_id>/pros-cons/refresh', 'POST'),
    ('/api/admin/users', 'GET'),
    ('/api/admin/users', 'POST'),
    ('/api/admin/users/<int:user_id>', 'DELETE'),
    ('/api/admin/users/<int:user_id>', 'PUT'),
    ('/api/auth/login', 'POST'),
    ('/api/auth/logout', 'POST'),
    ('/api/auth/signup', 'POST'),
    ('/api/auth/update-password', 'PUT'),
    ('/api/auth/update-profile', 'PUT'),
    ('/api/auth/user', 'GET'),
    ('/api/auth/verify', 'POST'),
    ('/api/coffeeshops', 'GET'),
    ('/api/coffeeshops/<int:shop_id>', 'GET'),
    ('/api/coffeeshops/<place_id>/favorite-count', 'GET'),
    ('/api/coffeeshops/<place_id>/favorite-status', 'GET'),
    ('/api/coffeeshops/<place_id>/pros-cons', 'GET'),
    ('/api/coffeeshops/<place_id>/pros-cons/<int:point_id>/vote', 'POST'),
    ('/api/coffeeshops/<place_id>/reviews', 'GET'),
    ('/api/coffeeshops/<place_id>/reviews/rating-summary', 'GET'),
    ('/api/coffeeshops/<place_id>/users/<int:user_id>/vote', 'GET'),
    ('/api/coffeeshops/<place_id>/votes', 'POST'),
    ('/api/coffeeshops/<place_id>/votes/me', 'GET'),
    ('/api/coffeeshops/<place_id>/votes/summary', 'GET'),
    ('/api/coffeeshops/<place_id>/want-to-visit-status', 'GET'),
    ('/api/coffeeshops/catalog-stats', 'GET'),
    ('/api/coffeeshops/place/<place_id>', 'GET'),
    ('/api/coffeeshops/search', 'GET'),
    ('/api/events', 'POST'),
    ('/api/favorites', 'POST'),
    ('/api/favorites/<place_id>', 'DELETE'),
    ('/api/llm/status', 'GET'),
    ('/api/recommend-by-preferences', 'POST'),
    ('/api/recommend-by-preferences/feedback', 'GET'),
    ('/api/recommend-by-preferences/feedback', 'POST'),
    ('/api/recommend-by-preferences/feedback/summary', 'GET'),
    ('/api/recommend-by-preferences/stream', 'POST'),
    ('/api/reviews', 'GET'),
    ('/api/reviews', 'POST'),
    ('/api/reviews/<int:review_id>', 'DELETE'),
    ('/api/reviews/<int:review_id>', 'GET'),
    ('/api/reviews/<int:review_id>', 'PUT'),
    ('/api/reviews/<int:review_id>/like', 'POST'),
    ('/api/reviews/<int:review_id>/report', 'POST'),
    ('/api/reviews/latest', 'GET'),
    ('/api/test', 'GET'),
    ('/api/users/<int:user_id>/favorites', 'GET'),
    ('/api/users/<int:user_id>/profile', 'GET'),
    ('/api/users/<int:user_id>/reviews', 'GET'),
    ('/api/users/<int:user_id>/want-to-visit', 'GET'),
    ('/api/want-to-visit', 'POST'),
    ('/api/want-to-visit/<place_id>', 'DELETE'),
    ('/health', 'GET'),
    ('/health/deep', 'GET'),
}

_USER = {'id': 7, 'is_admin': False}


def _fake_pipeline(prefs, auth_user, query_text=''):
    yield ('progress', {'stage': 'start', 'percent': 0})
    yield (
        'result',
        (
            {
                'status': 'success',
                'echo': {'prefs': prefs, 'query_text': query_text, 'user_id': auth_user.get('id')},
                'recommendations': [],
            },
            200,
        ),
    )


class RouteSurfaceTests(unittest.TestCase):
    def test_registered_routes_unchanged(self):
        actual = {
            (rule.rule, method)
            for rule in app_module.app.url_map.iter_rules()
            for method in rule.methods - {'HEAD', 'OPTIONS'}
            if rule.rule != '/static/<path:filename>'
        }
        self.assertEqual(actual, EXPECTED_ROUTES)

    def test_admin_routes_require_token(self):
        client = app_module.app.test_client()
        admin_routes = sorted(
            (rule, method) for rule, method in EXPECTED_ROUTES if rule.startswith('/api/admin/')
        )
        self.assertTrue(admin_routes)
        for rule, method in admin_routes:
            url = (
                rule.replace('<int:user_id>', '1')
                .replace('<int:report_id>', '1')
                .replace('<int:review_id>', '1')
                .replace('<place_id>', 'X')
            )
            with self.subTest(method=method, url=url):
                resp = client.open(url, method=method, json={})
                self.assertEqual(resp.status_code, 401)


class RecommendationRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()

    def test_requires_login(self):
        resp = self.client.post('/api/recommend-by-preferences', json={'preferences': ['kerja']})
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.get_json()['status'], 'error')

    @patch('api.recommendation_routes.recommendation_pipeline_events', side_effect=_fake_pipeline)
    @patch('api.recommendation_routes.require_authenticated_user', return_value=(_USER, None))
    def test_json_route_returns_pipeline_result(self, _auth, _pipeline):
        resp = self.client.post(
            '/api/recommend-by-preferences',
            json={'preferences': ['kerja'], 'attributes': ['wifi_kencang']},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(
            body['echo'],
            {
                'prefs': ['kerja', 'wifi_kencang'],
                'query_text': '',
                'user_id': 7,
            },
        )

    @patch('api.recommendation_routes.recommendation_pipeline_events', side_effect=_fake_pipeline)
    @patch('api.recommendation_routes.require_authenticated_user', return_value=(_USER, None))
    def test_stream_route_emits_progress_then_result(self, _auth, _pipeline):
        resp = self.client.post(
            '/api/recommend-by-preferences/stream',
            json={'query_text': 'cafe buat wfc'},
        )
        self.assertEqual(resp.mimetype, 'text/event-stream')
        text = resp.get_data(as_text=True)
        self.assertTrue(text.startswith(': cofind-stream\n\n'))
        events = [block for block in text.split('\n\n') if block.startswith('event:')]
        self.assertEqual([e.split('\n')[0] for e in events], ['event: progress', 'event: result'])
        result = json.loads(events[1].split('data: ', 1)[1])
        self.assertEqual(result['status_code'], 200)
        self.assertEqual(result['body']['echo']['query_text'], 'cafe buat wfc')

    @patch('api.recommendation_routes.require_authenticated_user', return_value=(_USER, None))
    def test_stream_route_reports_pipeline_crash(self, _auth):
        def _boom(*_args, **_kwargs):
            raise RuntimeError('meledak')
            yield  # pragma: no cover

        with patch('api.recommendation_routes.recommendation_pipeline_events', side_effect=_boom):
            text = self.client.post(
                '/api/recommend-by-preferences/stream',
                json={'preferences': ['kerja']},
            ).get_data(as_text=True)
        result = json.loads(text.split('event: result\ndata: ', 1)[1].split('\n\n')[0])
        self.assertEqual(result['status_code'], 500)
        self.assertEqual(result['body']['message'], 'meledak')


if __name__ == '__main__':
    unittest.main()
