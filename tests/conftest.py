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
