"""
Cache katalog coffee shop (GET /api/coffeeshops) di memori proses.

Katalog kecil (puluhan toko) dan jarang berubah, tetapi dibaca setiap kali beranda dibuka.
Cache menyimpan payload JSON sudah-serialisasi + ETag, jadi request berikutnya tidak
menyentuh database dan klien bisa memakai If-None-Match (304).

Env:
  COFIND_CATALOG_CACHE_TTL   detik umur cache server (default 120; 0 = nonaktif)
  COFIND_CATALOG_BROWSER_TTL detik max-age di browser (default 60)
"""

from __future__ import annotations

import hashlib
import os
import threading
import time
from typing import Callable, Optional, Tuple

_lock = threading.Lock()
_entry: Optional[dict] = None


def _int_env(name: str, default: int) -> int:
    try:
        return max(0, int(os.getenv(name, str(default)) or default))
    except ValueError:
        return default


def server_ttl() -> int:
    return _int_env('COFIND_CATALOG_CACHE_TTL', 120)


def browser_ttl() -> int:
    return _int_env('COFIND_CATALOG_BROWSER_TTL', 60)


def invalidate_catalog_cache() -> None:
    """Panggil setelah data toko berubah (admin tambah/ubah/hapus)."""
    global _entry
    with _lock:
        _entry = None


def get_catalog_payload(build: Callable[[], bytes]) -> Tuple[bytes, str]:
    """Kembalikan (body JSON bytes, etag). `build` dipanggil hanya saat cache kosong/kedaluwarsa."""
    global _entry
    ttl = server_ttl()
    now = time.time()
    if ttl > 0:
        with _lock:
            entry = _entry
        if entry and now - entry['at'] < ttl:
            return entry['body'], entry['etag']
    body = build()
    etag = '"' + hashlib.sha1(body).hexdigest()[:20] + '"'
    if ttl > 0:
        with _lock:
            _entry = {'at': now, 'body': body, 'etag': etag}
    return body, etag
