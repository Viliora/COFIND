"""Tes pembatas laju: login per IP, rekomendasi per pengguna, dan respons 429 berbentuk JSON.

Pembatas dimatikan di tes lain (tests/conftest.py); di sini dinyalakan dengan batas kecil.
Semua offline: login dan pipeline diganti stub.
"""

from __future__ import annotations

import unittest
from unittest.mock import patch

import app as app_module
from core.rate_limit import limiter, user_key

FAILED_LOGIN = {'success': False, 'error': 'Email atau password salah'}


def _pipeline_stub(*_args, **_kwargs):
    yield 'result', ({'status': 'success', 'recommendations': []}, 200)


class RateLimitTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        was_enabled = limiter.enabled
        limiter.enabled = True
        limiter.reset()

        def restore():
            limiter.enabled = was_enabled
            limiter.reset()

        self.addCleanup(restore)

    def _login(self, ip='1.1.1.1'):
        return self.client.post(
            '/api/auth/login',
            json={'email': 'a@b.c', 'password': 'x'},
            environ_overrides={'REMOTE_ADDR': ip},
        )

    def test_login_is_limited_per_ip_with_json_429(self):
        with (
            patch('api.auth_routes.login', return_value=FAILED_LOGIN),
            patch.dict('os.environ', {'COFIND_RATE_LIMIT_AUTH': '3/minute'}),
        ):
            codes = [self._login().status_code for _ in range(4)]
            self.assertEqual(codes, [401, 401, 401, 429])
            blocked = self._login()
            self.assertEqual(blocked.status_code, 429)
            body = blocked.get_json()
            self.assertEqual(body['status'], 'error')
            self.assertIn('Terlalu banyak permintaan', body['message'])
            self.assertGreaterEqual(int(blocked.headers['Retry-After']), 1)
            # IP lain tidak ikut terblokir.
            self.assertEqual(self._login(ip='2.2.2.2').status_code, 401)

    def test_signup_shares_the_auth_bucket(self):
        with (
            patch('api.auth_routes.login', return_value=FAILED_LOGIN),
            patch.dict('os.environ', {'COFIND_RATE_LIMIT_AUTH': '2/minute'}),
        ):
            self._login()
            self._login()
            res = self.client.post(
                '/api/auth/signup', json={}, environ_overrides={'REMOTE_ADDR': '1.1.1.1'}
            )
            self.assertEqual(res.status_code, 429)

    def test_recommend_is_limited_per_user_not_per_ip(self):
        def recommend(token):
            return self.client.post(
                '/api/recommend-by-preferences',
                json={'preferences': ['kerja']},
                headers={'Authorization': f'Bearer {token}'},
            )

        with (
            patch(
                'api.recommendation_routes.require_authenticated_user',
                return_value=({'id': 1}, None),
            ),
            patch('api.recommendation_routes.recommendation_pipeline_events', _pipeline_stub),
            patch.dict('os.environ', {'COFIND_RATE_LIMIT_RECOMMEND': '2/minute'}),
        ):
            self.assertEqual(recommend('token-a').status_code, 200)
            self.assertEqual(recommend('token-a').status_code, 200)
            self.assertEqual(recommend('token-a').status_code, 429)
            # Pengguna lain dari IP yang sama tetap boleh.
            self.assertEqual(recommend('token-b').status_code, 200)

    def test_disabled_limiter_never_blocks(self):
        limiter.enabled = False
        with (
            patch('api.auth_routes.login', return_value=FAILED_LOGIN),
            patch.dict('os.environ', {'COFIND_RATE_LIMIT_AUTH': '1/minute'}),
        ):
            codes = {self._login().status_code for _ in range(5)}
        self.assertEqual(codes, {401})

    def test_user_key_hashes_token_and_never_exposes_it(self):
        with app_module.app.test_request_context(headers={'Authorization': 'Bearer rahasia123'}):
            key = user_key()
        self.assertTrue(key.startswith('user:'))
        self.assertNotIn('rahasia123', key)
        with app_module.app.test_request_context(environ_overrides={'REMOTE_ADDR': '9.9.9.9'}):
            self.assertEqual(user_key(), 'ip:9.9.9.9')


if __name__ == '__main__':
    unittest.main()
