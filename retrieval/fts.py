"""
Skor lajur sparse via Postgres FTS per toko (kandidat terbatas).

Bukan BM25: skornya ``ts_rank_cd`` (cover density) atas kolom ``coffee_shops.review_tsv``.
Kolom itu dibangun dari token unik metadata + semua ulasan toko (dideduplikasi, lihat
retrieval/search_store.py), sehingga frekuensi kata tidak ikut dihitung: lajur ini praktis
menilai ada/tidaknya token kueri di toko. Aktif bila COFIND_BM25_BACKEND=postgres dan
COFIND_BM25_UNIT=shop; selain itu lajur sparse memakai BM25 in-memory per ulasan
(retrieval/bm25.py).
"""

from __future__ import annotations

import os
import re
from typing import Dict, List, Optional, Sequence

from core.log import get_logger

logger = get_logger('recommend')


def bm25_backend() -> str:
    return (os.getenv('COFIND_BM25_BACKEND') or 'memory').strip().lower()


def postgres_fts_enabled() -> bool:
    return bm25_backend() == 'postgres'


def _ts_lexeme(token: str) -> str:
    safe = re.sub(r'[^\w]', '', str(token or ''), flags=re.UNICODE)
    if not safe:
        return ''
    return safe.replace("'", "''")


def build_fts_tsquery(
    query_tokens: Sequence[str],
    expansion_tokens: Optional[Sequence[str]] = None,
) -> str:
    """
    Inti: AND antar token sparse. Expansion: OR antar sinonim (rescue).
    Gabungan: (core & ...) | (syn1 | syn2 | ...).
    """
    core_parts = [_ts_lexeme(t) for t in (query_tokens or []) if str(t or '').strip()]
    core_parts = [p for p in core_parts if p]
    exp_parts = [_ts_lexeme(t) for t in (expansion_tokens or []) if str(t or '').strip()]
    exp_parts = [p for p in exp_parts if p]

    clauses: List[str] = []
    if core_parts:
        clauses.append('(' + ' & '.join(core_parts) + ')')
    if exp_parts:
        clauses.append('(' + ' | '.join(exp_parts) + ')')
    if not clauses:
        return ''
    if len(clauses) == 1:
        return clauses[0]
    return ' | '.join(clauses)


def score_shops_fts(
    place_ids: Sequence[str],
    query_tokens: Sequence[str],
    *,
    expansion_tokens: Optional[Sequence[str]] = None,
) -> Dict[str, float]:
    tsquery = build_fts_tsquery(query_tokens, expansion_tokens)
    if not place_ids or not tsquery:
        return {}
    from core.db import get_connection
    from retrieval.search_store import ensure_coffee_shop_search_columns

    if not ensure_coffee_shop_search_columns():
        return {}
    ids = [str(p).strip() for p in place_ids if str(p or '').strip()]
    if not ids:
        return {}
    placeholders = ','.join(['%s'] * len(ids))
    sql = f"""
        SELECT place_id,
               ts_rank_cd(review_tsv, to_tsquery('simple', %s)) AS rank
        FROM coffee_shops
        WHERE place_id IN ({placeholders})
          AND review_tsv @@ to_tsquery('simple', %s)
    """
    conn = get_connection()
    try:
        cur = conn.cursor()
        params = [tsquery, *ids, tsquery]
        cur.execute(sql, params)
        out: Dict[str, float] = {}
        for row in cur.fetchall():
            out[str(row[0])] = float(row[1] or 0.0)
        return out
    except Exception as err:
        logger.warning('postgres FTS gagal: %s', str(err)[:200])
        return {}
    finally:
        conn.close()
