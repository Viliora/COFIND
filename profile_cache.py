"""
Cache profil toko untuk Fase 1 pipeline rekomendasi (seluruh korpus, di memori proses).

Memuat 20 toko + ~1.000 ulasan + vote butuh beberapa kali bolak-balik ke Supabase di setiap
request. Cache ini menyimpan hasil pemuatan dan hanya memakainya ulang bila "sidik jari data"
(satu query agregat: jumlah dan waktu ubah terbaru di reviews, coffee_shops; penilaian pengguna ada di reviews)
tidak berubah. Ulasan, vote, atau data toko baru langsung membuat cache dianggap usang,
termasuk bila ditulis proses lain (admin, skrip ingest).

Aman bila gagal: kegagalan membaca sidik jari atau cache dimatikan -> pemuatan normal.

Env:
  COFIND_PROFILE_CACHE              aktifkan (default true)
  COFIND_PROFILE_CACHE_MAX_AGE      umur maksimum entri dalam detik (default 600)
"""

from __future__ import annotations

import copy
import os
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

_FINGERPRINT_SQL = """
SELECT
  (SELECT COUNT(*) FROM reviews),
  (SELECT MAX(COALESCE(updated_at, created_at)) FROM reviews),
  (SELECT COALESCE(SUM(length(review_text_normalized)), 0) FROM reviews),
  (SELECT COUNT(*) FROM coffee_shops),
  (SELECT MAX(updated_at) FROM coffee_shops)
"""

_lock = threading.Lock()
_entry: Optional[Dict[str, Any]] = None


def profile_cache_enabled() -> bool:
    return (os.getenv('COFIND_PROFILE_CACHE') or 'true').strip().lower() in (
        '1',
        'true',
        'yes',
        'on',
    )


def profile_cache_max_age() -> float:
    try:
        return max(1.0, float(os.getenv('COFIND_PROFILE_CACHE_MAX_AGE') or 600))
    except ValueError:
        return 600.0


def clear_profile_cache() -> None:
    global _entry
    with _lock:
        _entry = None


def data_fingerprint() -> Optional[str]:
    """Sidik jari data sumber profil, atau None bila tidak bisa dibaca (cache dilewati)."""
    from db_backend import get_connection

    try:
        conn = get_connection()
        try:
            row = conn.execute(_FINGERPRINT_SQL).fetchone()
        finally:
            conn.close()
        if row is None:
            return None
        values = list(row.values()) if isinstance(row, dict) else list(row)
        return '|'.join(str(v) for v in values)
    except Exception:
        return None


def cached_profiles(
    *,
    load_place_ids: Callable[[], List[str]],
    load_facilities: Callable[[], Dict[str, dict]],
    build_profiles: Callable[..., Tuple[List[dict], List[str]]],
    fingerprint: Optional[Callable[[], Optional[str]]] = None,
) -> Dict[str, Any]:
    """
    Kembalikan {place_ids, facilities_index, profiles, shops_without_reviews, cache}.

    `cache` = 'hit' | 'miss' | 'bypass' (disabled / sidik jari gagal). Profil selalu berupa
    salinan, jadi tahap hilir boleh memutasinya tanpa merusak cache.
    """
    global _entry
    fp = None
    if profile_cache_enabled():
        fp = (fingerprint or data_fingerprint)()
    if fp is not None:
        with _lock:
            entry = _entry
        if (
            entry is not None
            and entry['fingerprint'] == fp
            and (time.time() - entry['stored_at']) <= profile_cache_max_age()
        ):
            return {
                'place_ids': list(entry['place_ids']),
                'facilities_index': copy.deepcopy(entry['facilities_index']),
                'profiles': copy.deepcopy(entry['profiles']),
                'shops_without_reviews': list(entry['shops_without_reviews']),
                'cache': 'hit',
            }

    place_ids = load_place_ids()
    facilities_index = load_facilities() if place_ids else {}
    profiles: List[dict] = []
    without: List[str] = []
    if place_ids:
        profiles, without = build_profiles(place_ids, facilities_index=facilities_index)
    result = {
        'place_ids': place_ids,
        'facilities_index': facilities_index,
        'profiles': profiles,
        'shops_without_reviews': without,
        'cache': 'miss' if fp is not None else 'bypass',
    }
    if fp is not None and place_ids:
        with _lock:
            _entry = {
                'fingerprint': fp,
                'stored_at': time.time(),
                'place_ids': list(place_ids),
                'facilities_index': copy.deepcopy(facilities_index),
                'profiles': copy.deepcopy(profiles),
                'shops_without_reviews': list(without),
            }
    return result
