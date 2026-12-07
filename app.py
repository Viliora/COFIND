from dotenv import load_dotenv

# Wajib sebelum import llm_backend: variabel HF_* dibaca saat modul dimuat.
load_dotenv()

import importlib
import os

from flask import Flask, jsonify, request
from flask_cors import CORS

try:
    repair_json = importlib.import_module('json_repair').repair_json
except Exception:
    repair_json = None

from api import register_blueprints
from core.log import configure_logging, get_logger
from core.telemetry import (
    full_pipeline_config,
)
from generation.evidence_verifier import (
    verifier_config as evidence_verifier_config,
)
from generation.llm import (
    GEMINI_MODEL,
    GEMINI_SUMMARY_MAX_TOKENS,
    HF_MODEL,
    LLM_BACKEND,
    llm_is_available,
)
from recommendation_feedback_utils import (
    ensure_recommendation_feedback_table,
)
from retrieval.dense import (
    gate_config as semantic_gate_config,
)
from retrieval.dense import (
    model_available as semantic_model_available,
)
from retrieval.dense import (
    semantic_gate_enabled,
)

configure_logging()
LOG_STARTUP = get_logger('startup')
LOG_API = get_logger('api')
LOG_RECOMMEND = get_logger('recommend')
LOG_METRIC = get_logger('metric')
LOG_CACHE = get_logger('cache')

# Initialize Flask app
app = Flask(__name__)

# Endpoint per area (coffee shop, auth, review, favorit, vote, want-to-visit, admin)
# didefinisikan sebagai blueprint di paket api/. Endpoint rekomendasi & analisis
# review tetap di modul ini karena melekat pada pipeline LLM di bawah.
register_blueprints(app)

# Database: lihat core/db.py (Supabase Postgres via DATABASE_URL / SUPABASE_DB_URL)
# Urutan akhir = skor RRF + Response Curation (lihat generation/curation.py); tanpa reranker.
COFIND_RERANK_BACKEND = 'rrf'
COFIND_DEV_LLM_STRICT = os.getenv('COFIND_DEV_LLM_STRICT', 'false').strip().lower() in (
    '1',
    'true',
    'yes',
    'on',
)
# Modal quote summary: default deterministik (tanpa LLM per toko). Set true untuk LLM.
COFIND_MODAL_QUOTE_LLM = os.getenv('COFIND_MODAL_QUOTE_LLM', 'false').strip().lower() in (
    '1',
    'true',
    'yes',
    'on',
)
COFIND_SUMMARY_MIN_CHARS = max(
    40,
    int(os.getenv('COFIND_SUMMARY_MIN_CHARS', '120') or '120'),
)
COFIND_SUMMARY_MIN_SENTENCES = 2
COFIND_SUMMARY_GEMINI_RETRY = os.getenv(
    'COFIND_SUMMARY_GEMINI_RETRY',
    'true',
).strip().lower() in ('1', 'true', 'yes', 'on')
# Gemini: single_shot=true = tanpa retry; default false + COFIND_SUMMARY_GEMINI_RETRY = hingga 2 retry
COFIND_SUMMARY_GEMINI_SINGLE_SHOT = os.getenv(
    'COFIND_SUMMARY_GEMINI_SINGLE_SHOT',
    'false',
).strip().lower() in ('1', 'true', 'yes', 'on')
COFIND_SUMMARY_DEBUG_LOG = os.getenv(
    'COFIND_SUMMARY_DEBUG_LOG',
    'true',
).strip().lower() in ('1', 'true', 'yes', 'on')
COFIND_SUMMARY_MAX_TOKENS = max(
    256,
    # 480 (bukan 400): instruksi cakupan kebutuhan menambah 1 klausa wajib di
    # paragraf, model kecil (HF 8B) butuh sedikit ruang ekstra agar kalimat
    # terakhir tidak terpotong sebelum tanda baca penutup.
    int(os.getenv('COFIND_SUMMARY_MAX_TOKENS', '480') or '480'),
)
COFIND_SUMMARY_GEMINI_MAX_TOKENS = max(
    COFIND_SUMMARY_MAX_TOKENS,
    int(
        os.getenv('GEMINI_SUMMARY_MAX_TOKENS', str(GEMINI_SUMMARY_MAX_TOKENS))
        or GEMINI_SUMMARY_MAX_TOKENS
    ),
)
COFIND_RECOMMEND_VERBOSE = os.getenv('COFIND_RECOMMEND_VERBOSE', 'false').strip().lower() in (
    '1',
    'true',
    'yes',
    'on',
)
# Muat model embedding saat startup (thread terpisah) supaya request rekomendasi
# pertama tidak menanggung waktu load model. Default off untuk dev lokal.
COFIND_SEMANTIC_PRELOAD = os.getenv('COFIND_SEMANTIC_PRELOAD', 'false').strip().lower() in (
    '1',
    'true',
    'yes',
    'on',
)

if COFIND_SEMANTIC_PRELOAD and semantic_gate_enabled():
    import threading

    LOG_STARTUP.info('Semantic preload: muat model embedding di background...')
    threading.Thread(
        target=semantic_model_available,
        name='cofind-semantic-preload',
        daemon=True,
    ).start()

try:
    from query.expansion import warm_query_expansion_cache

    warm_query_expansion_cache()
except Exception as _expansion_warm_err:
    LOG_STARTUP.warning('Query expansion RAM warm gagal: %s', _expansion_warm_err)


def _warm_catalog_cache() -> None:
    """Isi cache katalog di background supaya request /api/coffeeshops pertama tidak menunggu DB."""
    try:
        from api.coffeeshop_routes import _build_catalog_body
        from catalog_cache import get_catalog_payload

        get_catalog_payload(_build_catalog_body)
        LOG_STARTUP.info('Catalog cache hangat.')
    except Exception as err:  # pragma: no cover - warm-up best effort
        LOG_STARTUP.warning('Catalog warm gagal: %s', err)


def _startup_db_migrations_with_retry(*, rounds: int = 4) -> None:
    """Migrasi ringan idempotent; ulang bila DNS/jaringan ke Supabase belum siap."""
    import time

    from core.db import get_connection
    from google_places_sync import ensure_coffee_shop_google_columns
    from google_reviews_snapshot_import import ensure_reviews_unified_schema
    from retrieval.embedding_store import ensure_review_embedding_vector_dim
    from retrieval.search_store import ensure_coffee_shop_search_columns

    fb_ok = fts_ok = places_ok = False
    for attempt in range(max(1, rounds)):
        if not fb_ok:
            try:
                fb_ok = bool(ensure_recommendation_feedback_table())
            except Exception as err:
                LOG_STARTUP.warning(f'Inisialisasi recommendation_feedback gagal: {err}')
        if not fts_ok:
            try:
                fts_ok = bool(ensure_coffee_shop_search_columns())
            except Exception as err:
                LOG_STARTUP.warning(f'Inisialisasi FTS coffee_shops gagal: {err}')
        if not places_ok:
            try:
                _places_conn = get_connection()
                try:
                    ensure_coffee_shop_google_columns(_places_conn)
                    ensure_reviews_unified_schema(_places_conn)
                    places_ok = True
                finally:
                    _places_conn.close()
            except Exception as err:
                LOG_STARTUP.warning(f'Inisialisasi kolom Google Places gagal: {err}')
        try:
            ensure_review_embedding_vector_dim()
        except Exception as err:
            if attempt == 0:
                LOG_STARTUP.warning(f'Selarasan dimensi pgvector: {err}')

        if fb_ok and fts_ok and places_ok:
            break
        if attempt < rounds - 1:
            delay = 2.5 * (attempt + 1)
            LOG_STARTUP.info(
                'Koneksi Supabase belum stabil (DNS/jaringan); migrasi startup diulang dalam %.1fs…',
                delay,
            )
            time.sleep(delay)

    if not fb_ok:
        LOG_STARTUP.warning(
            'Table recommendation_feedback belum siap — periksa internet/VPN dan '
            'DATABASE_URL (hostname pooler Supabase) di .env.'
        )
    elif not fts_ok:
        LOG_STARTUP.warning('Kolom coffee_shops review_tsv belum siap.')


try:
    _startup_db_migrations_with_retry()
except Exception as _startup_db_err:
    LOG_STARTUP.warning(f'Startup migrasi DB: {_startup_db_err}')

# Konfigurasi LLM: lihat generation/llm.py (GEMINI_*, HF_MODEL, HF_API_TOKEN, dll.)
LOG_STARTUP.info(f'LLM backend aktif: {LLM_BACKEND} | gemini={GEMINI_MODEL} hf={HF_MODEL}')
LOG_STARTUP.info('Database backend: postgresql (Supabase)')

# CORS: frontend Vercel + local Vite. Override lewat CORS_ORIGINS (comma-separated).
_CORS_DEFAULT_ORIGINS = (
    'https://cofind-pi.vercel.app,'
    'http://localhost:5173,'
    'http://127.0.0.1:5173,'
    'http://localhost:3000,'
    'http://127.0.0.1:3000'
)
_cors_origins_raw = (os.getenv('CORS_ORIGINS') or ''.join(_CORS_DEFAULT_ORIGINS)).strip()
_CORS_ORIGINS = [o.strip() for o in _cors_origins_raw.split(',') if o.strip()] or ['*']
_CORS_ALLOW_HEADERS = [
    'Content-Type',
    'Authorization',
    'Cache-Control',
    'Pragma',
    'Expires',
    'If-Modified-Since',
    'If-None-Match',
    'Accept',
    'X-Requested-With',
]
_CORS_ALLOW_METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS']

CORS(
    app,
    resources={
        r'/api/*': {
            'origins': _CORS_ORIGINS,
            'methods': _CORS_ALLOW_METHODS,
            'allow_headers': _CORS_ALLOW_HEADERS,
            'expose_headers': ['Content-Type', 'ETag'],
            'max_age': 86400,
        }
    },
    supports_credentials=False,
)


_GZIP_MIN_BYTES = 1024


@app.after_request
def gzip_json_response(response):
    """
    Kompres respons JSON biasa (bukan stream SSE) bila klien mendukung gzip.
    Katalog toko bisa ratusan KB; JSON turun ~5-10x. Berjalan sebelum header CORS.
    """
    try:
        if (
            response.status_code != 200
            or response.direct_passthrough
            or response.is_streamed
            or response.mimetype != 'application/json'
            or 'Content-Encoding' in response.headers
            or 'gzip' not in (request.headers.get('Accept-Encoding') or '').lower()
        ):
            return response
        data = response.get_data()
        if len(data) < _GZIP_MIN_BYTES:
            return response
        import gzip

        response.set_data(gzip.compress(data, compresslevel=5))
        response.headers['Content-Encoding'] = 'gzip'
        response.headers['Content-Length'] = str(len(response.get_data()))
        vary = response.headers.get('Vary')
        if not vary:
            response.headers['Vary'] = 'Accept-Encoding'
        elif 'accept-encoding' not in vary.lower():
            response.headers['Vary'] = f'{vary}, Accept-Encoding'
    except Exception:
        pass
    return response


@app.after_request
def add_cors_headers_to_response(response):
    """Pastikan semua response /api/* (termasuk 4xx/5xx & preflight) punya CORS headers."""
    if not request.path.startswith('/api/'):
        return response

    origin = request.headers.get('Origin')
    if origin and ('*' in _CORS_ORIGINS or origin in _CORS_ORIGINS):
        response.headers['Access-Control-Allow-Origin'] = origin
        response.headers['Vary'] = 'Origin'
    elif '*' in _CORS_ORIGINS:
        response.headers['Access-Control-Allow-Origin'] = '*'
    elif _CORS_ORIGINS:
        response.headers['Access-Control-Allow-Origin'] = _CORS_ORIGINS[0]

    response.headers['Access-Control-Allow-Methods'] = ', '.join(_CORS_ALLOW_METHODS)
    requested = request.headers.get('Access-Control-Request-Headers')
    if requested:
        allowed = {h.strip().lower() for h in _CORS_ALLOW_HEADERS}
        extra = [h.strip() for h in requested.split(',') if h.strip().lower() in allowed]
        response.headers['Access-Control-Allow-Headers'] = ', '.join(
            dict.fromkeys(_CORS_ALLOW_HEADERS + extra)
        )
    else:
        response.headers['Access-Control-Allow-Headers'] = ', '.join(_CORS_ALLOW_HEADERS)
    response.headers['Access-Control-Max-Age'] = '86400'
    return response


# Endpoint rekomendasi: api/recommendation_routes.py (blueprint)


# Endpoint untuk cek status LLM availability (lightweight, no token usage)
@app.route('/api/llm/status', methods=['GET'])
def llm_status():
    """Check if LLM is available (HF and/or Gemini configured)"""
    from generation.llm import llm_provider_summary

    providers = llm_provider_summary()
    if llm_is_available():
        msg = f'LLM siap ({LLM_BACKEND})'
    else:
        msg = 'LLM nonaktif: set HF_API_TOKEN dan/atau GEMINI_API_KEY'
    return jsonify(
        {
            'available': llm_is_available(),
            'backend': LLM_BACKEND,
            'providers': providers,
            'pipeline': full_pipeline_config(),
            'semantic_gate': semantic_gate_config(),
            'evidence_verification': evidence_verifier_config(),
            'message': msg,
        }
    )


@app.route('/health', methods=['GET'])
def health_liveness():
    """Liveness untuk health check platform (Railway). Murah, tanpa I/O, selalu 200
    selama proses hidup. Jangan dibuat bergantung pada LLM/Redis/Celery: kuota atau
    dependensi luar yang bermasalah tidak boleh memicu restart container."""
    return jsonify({'status': 'ok'}), 200


@app.route('/health/deep', methods=['GET'])
def health_check():
    """Health check mendalam untuk komponen utama runtime AI (LLM, Redis, Celery)."""
    health = {
        'status': 'ok',
        'llm_available': llm_is_available(),
        'llm_backend': LLM_BACKEND,
        'rerank_backend': COFIND_RERANK_BACKEND,
        'llm_pipeline': full_pipeline_config(),
    }
    try:
        from core.redis_client import get_redis_url, ping_redis

        health['redis_ok'] = ping_redis(timeout=2.0)
        health['redis_url_scheme'] = get_redis_url().split('://', 1)[0]
    except Exception as redis_err:
        health['redis_ok'] = False
        health['redis_error'] = str(redis_err)[:160]
    try:
        from celery_app import celery_app

        insp = celery_app.control.inspect(timeout=1.0)
        ping_resp = insp.ping() if insp else None
        health['celery_worker_ok'] = bool(ping_resp)
    except Exception:
        health['celery_worker_ok'] = False
    code = 200 if health['llm_available'] else 503
    return jsonify(health), code


import threading as _threading

_threading.Thread(target=_warm_catalog_cache, name='cofind-catalog-warm', daemon=True).start()

if __name__ == '__main__':
    # Jalankan app secara langsung untuk pengembangan
    # Gunakan host 0.0.0.0 untuk bind ke semua interface; port default 5000 (override lewat FLASK_RUN_PORT / PORT untuk E2E)
    # Debug False untuk menghindari restart cycle saat development
    import logging

    logging.getLogger('werkzeug').setLevel(logging.INFO)
    _run_port = int(os.getenv('FLASK_RUN_PORT') or os.getenv('PORT') or '5000')
    app.run(debug=False, host='0.0.0.0', port=_run_port, threaded=True)
