"""Kolom FTS agregat per coffee shop (review_document_text + review_tsv)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from core.log import get_logger
from features.reviews import get_reviews_for_shop

logger = get_logger('db')

_TABLE_READY = False


def ensure_coffee_shop_search_columns() -> bool:
    global _TABLE_READY
    if _TABLE_READY:
        return True
    from core.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute('ALTER TABLE coffee_shops ADD COLUMN IF NOT EXISTS review_document_text TEXT')
        cur.execute('ALTER TABLE coffee_shops ADD COLUMN IF NOT EXISTS review_tsv tsvector')
        cur.execute(
            'CREATE INDEX IF NOT EXISTS idx_coffee_shops_review_tsv '
            'ON coffee_shops USING GIN (review_tsv)'
        )
        conn.commit()
        _TABLE_READY = True
        return True
    except Exception as err:
        conn.rollback()
        logger.warning('ensure_coffee_shop_search_columns gagal: %s', err)
        return False
    finally:
        conn.close()


def load_coffee_shop_profile(place_id: str) -> Optional[Dict[str, Any]]:
    """Baris coffee_shops untuk pembangun dokumen FTS."""
    pid = str(place_id or '').strip()
    if not pid:
        return None
    from core.db import dict_from_row, get_connection

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT place_id, name, address, phone, website, opening_hours_display,
                   business_status, facilities, google_places_snapshot
            FROM coffee_shops
            WHERE place_id = %s
            """,
            (pid,),
        )
        row = cur.fetchone()
        if not row:
            return None
        data = dict_from_row(cur, row)
        return data if isinstance(data, dict) else None
    finally:
        conn.close()


def refresh_shop_search_document(place_id: str) -> bool:
    from preprocessing.normalize import normalize_text_with_slang
    from preprocessing.review_text import (
        tokenize_review_for_match,
    )
    from retrieval.bm25 import coffee_shop_search_document_text
    from retrieval.hybrid import tokenize_for_match

    pid = str(place_id or '').strip()
    if not pid:
        return False
    if not ensure_coffee_shop_search_columns():
        return False
    shop = load_coffee_shop_profile(pid) or {'place_id': pid}
    result = get_reviews_for_shop(pid, limit=None)
    reviews = (result.get('reviews') or []) if isinstance(result, dict) else []
    doc = coffee_shop_search_document_text(shop, reviews or [])
    meta_doc = coffee_shop_search_document_text(shop, [])
    meta_tokens = tokenize_for_match(normalize_text_with_slang(meta_doc))
    review_tokens: list[str] = []
    for review in reviews or []:
        review_tokens.extend(tokenize_review_for_match(review))
    normalized = ' '.join(dict.fromkeys(meta_tokens + review_tokens))
    from core.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE coffee_shops
            SET review_document_text = %s,
                review_tsv = to_tsvector('simple', COALESCE(%s, ''))
            WHERE place_id = %s
            """,
            (doc, normalized, pid),
        )
        conn.commit()
        return cur.rowcount > 0
    except Exception as err:
        conn.rollback()
        logger.warning('refresh_shop_search_document(%s): %s', pid, err)
        return False
    finally:
        conn.close()


def refresh_shop_search_documents_safely(place_ids: Sequence[str]) -> int:
    """Segarkan dokumen FTS beberapa toko setelah ulasannya berubah; tidak pernah melempar.

    Dipakai setelah ulasan dihapus (oleh admin, oleh penulisnya, atau ikut terhapus bersama
    akun) supaya teks ulasan yang sudah tidak ada tidak lagi ikut menentukan peringkat BM25.
    Mengembalikan jumlah toko yang berhasil disegarkan.
    """
    refreshed = 0
    seen: set[str] = set()
    for raw in place_ids or []:
        pid = str(raw or '').strip()
        if not pid or pid in seen:
            continue
        seen.add(pid)
        try:
            if refresh_shop_search_document(pid):
                refreshed += 1
        except Exception as err:
            logger.warning('refresh_shop_search_documents_safely(%s): %s', pid, err)
    return refreshed


def list_coffee_shop_place_ids() -> List[str]:
    """Semua place_id dari coffee_shops (untuk backfill FTS)."""
    from core.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute('SELECT place_id FROM coffee_shops ORDER BY place_id')
        rows = cur.fetchall()
        out: List[str] = []
        for row in rows or []:
            pid = row[0] if not isinstance(row, dict) else row.get('place_id')
            text = str(pid or '').strip()
            if text:
                out.append(text)
        return out
    except Exception as err:
        logger.warning('list_coffee_shop_place_ids gagal: %s', err)
        return []
    finally:
        conn.close()


def backfill_shop_review_tsv(
    place_ids: Optional[Sequence[str]] = None,
    *,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """
    Refresh review_document_text + review_tsv untuk tiap place_id.
    Idempotent; aman dijalankan ulang setelah impor ulasan.
    """
    summary: Dict[str, Any] = {
        'dry_run': dry_run,
        'total': 0,
        'ok': 0,
        'failed': 0,
        'skipped_empty': 0,
        'failed_place_ids': [],
    }
    if not dry_run and not ensure_coffee_shop_search_columns():
        summary['error'] = 'ensure_coffee_shop_search_columns failed'
        return summary

    ids = [
        str(p).strip() for p in (place_ids or list_coffee_shop_place_ids()) if str(p or '').strip()
    ]
    summary['total'] = len(ids)
    for pid in ids:
        if dry_run:
            shop = load_coffee_shop_profile(pid) or {}
            result = get_reviews_for_shop(pid, limit=None)
            reviews = (result.get('reviews') or []) if isinstance(result, dict) else []
            from retrieval.bm25 import coffee_shop_search_document_text

            doc = coffee_shop_search_document_text(shop, reviews or [])
            if not str(doc or '').strip():
                summary['skipped_empty'] += 1
            else:
                summary['ok'] += 1
            continue
        try:
            shop = load_coffee_shop_profile(pid) or {}
            result = get_reviews_for_shop(pid, limit=None)
            reviews = (result.get('reviews') or []) if isinstance(result, dict) else []
            from retrieval.bm25 import coffee_shop_search_document_text

            if not str(coffee_shop_search_document_text(shop, reviews or [])).strip():
                summary['skipped_empty'] += 1
            if refresh_shop_search_document(pid):
                summary['ok'] += 1
            else:
                summary['failed'] += 1
                summary['failed_place_ids'].append(pid)
        except Exception as err:
            logger.warning('backfill_shop_review_tsv(%s): %s', pid, err)
            summary['failed'] += 1
            summary['failed_place_ids'].append(pid)
    return summary
