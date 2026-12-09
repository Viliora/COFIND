"""
Mode penelusuran retrieval (konstanta + normalisasi).

Router otomatis ``classify_retrieval_strategy`` sudah dihapus: pipeline rekomendasi
selalu memakai ``hybrid`` (BM25 + dense, digabung RRF). Mode ``sparse`` / ``dense``
hanya bisa diminta eksplisit lewat parameter ``retrieval_mode`` (mis. skrip ablasi).

Env:
  COFIND_INTENT_MIN_CANDIDATES     kandidat minimum lajur tunggal sebelum fallback (default 3)
"""

from __future__ import annotations

import os
from typing import Optional

MODE_SPARSE = 'sparse'
MODE_DENSE = 'dense'
MODE_HYBRID = 'hybrid'
VALID_MODES = (MODE_SPARSE, MODE_DENSE, MODE_HYBRID)


def intent_min_candidates(limit: Optional[int] = None) -> int:
    raw = (os.getenv('COFIND_INTENT_MIN_CANDIDATES') or '').strip()
    try:
        value = int(raw) if raw else 3
    except ValueError:
        value = 3
    value = max(1, min(50, value))
    if limit is not None:
        value = min(value, max(1, int(limit)))
    return value


def normalize_mode(value: Optional[str]) -> str:
    raw = str(value or '').strip().lower()
    aliases = {
        'bm25': MODE_SPARSE,
        'sparse_only': MODE_SPARSE,
        'lexical': MODE_SPARSE,
        'dense_only': MODE_DENSE,
        'semantic': MODE_DENSE,
        'vector': MODE_DENSE,
        'hybrid_rrf': MODE_HYBRID,
        'rrf': MODE_HYBRID,
    }
    raw = aliases.get(raw, raw)
    return raw if raw in VALID_MODES else MODE_HYBRID
