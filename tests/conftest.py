"""Konfigurasi pytest: taruh root repo di sys.path.

Paket backend (core/, retrieval/, generation/, ...) dan app.py ada di root repo,
sementara test hidup di tests/. Tanpa ini `from retrieval import hybrid` gagal saat
pytest dijalankan dari root.
"""

from __future__ import annotations

import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

# Pembatas laju mati secara default di tes; tes khusus (test_rate_limit.py) menyalakannya.
os.environ.setdefault('COFIND_RATE_LIMIT_ENABLED', 'false')
# Tahap LLM cascade polaritas mati secara default: .env developer memuat GEMINI_API_KEY,
# dan tes tidak boleh memanggil Gemini. tests/generation/test_polarity_judge.py menyalakannya
# dengan LLM tiruan.
os.environ.setdefault('COFIND_POLARITY_LLM', 'false')
# Thread perbaikan embedding berkala (app.py) menulis ke basis data; jangan jalan di tes.
os.environ.setdefault('COFIND_EMBEDDING_REPAIR_INTERVAL_SECONDS', '0')

# Isolasi dari tuning lokal di .env: banyak modul memanggil load_dotenv() saat
# import dan membaca COFIND_* sekali di level modul, sehingga nilai .env developer
# bisa mengubah hasil test (mis. COFIND_STAR_MAX_PER_BUCKET_1_4=10). Wrapper ini
# tetap memuat .env (DATABASE_URL, API key, dll.) tetapi melewati kunci COFIND_*.
# Harus jalan sebelum modul backend di-import. Env var yang di-set eksplisit di
# shell/CI tetap berlaku. Set COFIND_TEST_USE_DOTENV=1 untuk perilaku .env asli.
if os.environ.get('COFIND_TEST_USE_DOTENV') != '1':
    try:
        import dotenv

        _real_dotenv_values = dotenv.dotenv_values
        _real_find_dotenv = dotenv.find_dotenv

        def _load_dotenv_without_cofind_tuning(dotenv_path=None, *args, **kwargs):
            try:
                path = dotenv_path or _real_find_dotenv(usecwd=True)
                values = _real_dotenv_values(path) if path else {}
            except Exception:
                return False
            loaded = False
            override = bool(kwargs.get('override', False))
            for key, val in values.items():
                if key.startswith('COFIND_') or val is None:
                    continue
                if override or key not in os.environ:
                    os.environ[key] = val
                    loaded = True
            return loaded

        dotenv.load_dotenv = _load_dotenv_without_cofind_tuning
    except ImportError:
        pass


import pytest  # noqa: E402  (setelah wrapper dotenv di atas)


@pytest.fixture(autouse=True)
def _block_db_writes_from_lazy_paths(monkeypatch):
    """Tes boleh membaca DB dari .env, tetapi tidak boleh menulis (lihat tests/README.md).

    Beberapa jalur menulis ke DB secara lazy: telemetri run rekomendasi, kolom cuplikan
    laporan ulasan, dan event aplikasi. Jalur itu dimatikan di sumbernya supaya tes yang
    lupa men-stub tidak pernah menulis ke database sungguhan. Tes yang memeriksa jalur
    tersebut men-stub fungsi pemanggilnya sendiri.
    """
    import core.telemetry as telemetry
    import features.reviews as reviews

    monkeypatch.setattr(telemetry, 'ensure_pipeline_runs_table', lambda: False)
    monkeypatch.setattr(reviews, '_REPORT_SNAPSHOT_COLUMNS_READY', True)
    try:
        import features.events as events
    except ImportError:
        events = None
    if events is not None:
        monkeypatch.setattr(events, 'ensure_app_events_table', lambda: False)
