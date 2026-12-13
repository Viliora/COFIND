"""
Pembatas laju request (Flask-Limiter) untuk endpoint yang mahal atau rawan disalahgunakan.

- Login dan signup: dibatasi per IP (cegah tebak password dan pendaftaran massal).
- Rekomendasi: dibatasi per pengguna, karena tiap request memanggil Gemini dan mengeluarkan
  biaya. Kunci pengguna = hash token Bearer (tanpa query DB); tanpa token dipakai IP.

Env (format Flask-Limiter, mis. "5/minute;60/hour"):
  COFIND_RATE_LIMIT_ENABLED      true | false (default: true)
  COFIND_RATE_LIMIT_AUTH         default: 10/minute;50/hour
  COFIND_RATE_LIMIT_RECOMMEND    default: 5/minute;60/hour
  COFIND_RATE_LIMIT_STORAGE_URI  default: memory:// (hitungan per proses gunicorn). Isi dengan URL
                                 Redis bila hitungan harus dibagi antar-worker; ini memakai kuota Redis.
"""

from __future__ import annotations

import hashlib
import math
import os
import time

from flask import jsonify, request
from flask_limiter import Limiter, RateLimitExceeded
from flask_limiter.util import get_remote_address

from core.config import env_flag

DEFAULT_AUTH_LIMIT = '10/minute;50/hour'
DEFAULT_RECOMMEND_LIMIT = '5/minute;60/hour'


def auth_limit() -> str:
    return (os.getenv('COFIND_RATE_LIMIT_AUTH') or '').strip() or DEFAULT_AUTH_LIMIT


def recommend_limit() -> str:
    return (os.getenv('COFIND_RATE_LIMIT_RECOMMEND') or '').strip() or DEFAULT_RECOMMEND_LIMIT


def user_key() -> str:
    """Kunci per pengguna: hash token Bearer; tanpa token jatuh ke IP."""
    header = request.headers.get('Authorization', '')
    token = header[7:].strip() if header.lower().startswith('bearer ') else ''
    if token:
        return 'user:' + hashlib.sha256(token.encode('utf-8')).hexdigest()[:32]
    return 'ip:' + (get_remote_address() or 'unknown')


limiter = Limiter(
    key_func=lambda: 'ip:' + (get_remote_address() or 'unknown'),
    default_limits=[],
    storage_uri=(os.getenv('COFIND_RATE_LIMIT_STORAGE_URI') or '').strip() or 'memory://',
    # Redis mati tidak boleh menjatuhkan API: lanjut dengan hitungan di memori proses.
    swallow_errors=True,
    in_memory_fallback_enabled=True,
)


def _retry_after_seconds(err: RateLimitExceeded) -> int:
    try:
        reset_at = limiter.current_limit.reset_at
        return max(1, math.ceil(reset_at - time.time()))
    except Exception:
        return max(1, int(err.limit.limit.get_expiry()))


def init_rate_limiting(app) -> None:
    limiter.init_app(app)
    # Saklar dipasang setelah init_app supaya storage tetap siap bila dinyalakan ulang (tes).
    limiter.enabled = env_flag('COFIND_RATE_LIMIT_ENABLED', True)

    @app.errorhandler(RateLimitExceeded)
    def _too_many_requests(err):
        wait = _retry_after_seconds(err)
        response = jsonify(
            {
                'status': 'error',
                'message': f'Terlalu banyak permintaan. Coba lagi dalam {wait} detik.',
                'retry_after': wait,
            }
        )
        response.status_code = 429
        response.headers['Retry-After'] = str(wait)
        return response
