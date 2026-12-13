"""
Impor ulasan Google dari data/google_reviews_snapshot.json ke tabel `reviews`.

Operasional (tanpa API di runtime):
  1. python -m ingest.places_reviews -o data/google_reviews_snapshot.json
  2. python -m ingest.import_snapshot

Baris impor: review_source = 'google_places', user_id NULL.
Ulasan komunitas: review_source = 'cofind' (default).
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any

from core.db import get_connection
from core.log import get_logger
from preprocessing.review_text import (
    compute_review_text_normalized,
    ensure_review_text_normalized_schema,
)

logger = get_logger('google_reviews_import')

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # root repo
DEFAULT_SNAPSHOT_PATH = os.path.join(_REPO_ROOT, 'data', 'google_reviews_snapshot.json')

GOOGLE_REVIEW_SOURCE = 'google_places'
COFIND_REVIEW_SOURCE = 'cofind'


def trim_review_for_storage(rev: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(rev, dict):
        return {}
    text = rev.get('text')
    return {
        'rating': rev.get('rating'),
        'text': (str(text).strip() if text is not None else ''),
        'publish_time': rev.get('publish_time'),
        'relative_time': rev.get('relative_time'),
        'author_display_name': rev.get('author_display_name'),
    }


def _parse_json_col(value: Any) -> dict:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def _parse_snapshot_generated_at(payload: dict) -> datetime | None:
    raw = payload.get('generated_at')
    if not raw:
        return None
    try:
        s = str(raw).replace('Z', '+00:00')
        return datetime.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def _publish_time_to_created_at(publish_time: Any) -> str:
    try:
        ts = int(publish_time)
        if ts <= 0:
            return datetime.utcnow().isoformat()
        return datetime.utcfromtimestamp(ts).replace(microsecond=0).isoformat()
    except (TypeError, ValueError):
        return datetime.utcnow().isoformat()


def ensure_reviews_unified_schema(conn) -> None:
    """Kolom & indeks untuk ulasan Google di tabel reviews; migrasi dari google_maps_reviews jika ada."""
    cur = conn.cursor()
    stmts = [
        "ALTER TABLE reviews ADD COLUMN IF NOT EXISTS review_source TEXT NOT NULL DEFAULT 'cofind'",
        'ALTER TABLE reviews ADD COLUMN IF NOT EXISTS author_display_name TEXT',
        'ALTER TABLE reviews ADD COLUMN IF NOT EXISTS relative_time TEXT',
        'ALTER TABLE reviews ADD COLUMN IF NOT EXISTS external_publish_time BIGINT',
        'ALTER TABLE reviews ADD COLUMN IF NOT EXISTS ingested_at TIMESTAMPTZ',
        'ALTER TABLE reviews ADD COLUMN IF NOT EXISTS review_text_normalized TEXT',
        "ALTER TABLE reviews ADD COLUMN IF NOT EXISTS liked_by BIGINT[] NOT NULL DEFAULT '{}'",
    ]
    for sql in stmts:
        try:
            cur.execute(sql)
        except Exception as err:
            if 'duplicate column' not in str(err).lower():
                raise
    try:
        cur.execute('ALTER TABLE reviews ALTER COLUMN user_id DROP NOT NULL')
    except Exception:
        pass
    try:
        cur.execute(
            """
            UPDATE reviews
            SET ingested_at = COALESCE(ingested_at, created_at, NOW())
            WHERE ingested_at IS NULL
            """
        )
        cur.execute('ALTER TABLE reviews ALTER COLUMN ingested_at SET DEFAULT NOW()')
        cur.execute('ALTER TABLE reviews ALTER COLUMN ingested_at SET NOT NULL')
    except Exception as err:
        if 'ingested_at' not in str(err).lower():
            raise
    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_reviews_cofind_ingested
        ON reviews (ingested_at DESC)
        WHERE review_source IS NULL OR review_source = 'cofind'
        """
    )
    cur.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_reviews_google_places_dedupe
        ON reviews (place_id, author_display_name, external_publish_time)
        WHERE review_source = 'google_places'
        """
    )
    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_reviews_place_source_created
        ON reviews (place_id, review_source, created_at DESC)
        """
    )
    # Satu entri (rating + ulasan opsional) per pengguna per toko untuk sumber Cofind.
    cur.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_reviews_cofind_user_place
        ON reviews (user_id, place_id)
        WHERE review_source = 'cofind' AND user_id IS NOT NULL
        """
    )
    conn.commit()
    ensure_review_text_normalized_schema(conn)
    _migrate_legacy_google_maps_reviews_table(conn)


def _migrate_legacy_google_maps_reviews_table(conn) -> None:
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT 1 FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name = 'google_maps_reviews'
            """
        )
        if not cur.fetchone():
            return
    except Exception:
        return

    cur.execute(
        """
        SELECT gmr.place_id, gmr.rating, gmr.review_text, gmr.publish_time,
               gmr.relative_time, gmr.author_display_name, cs.id AS shop_id
        FROM google_maps_reviews gmr
        INNER JOIN coffee_shops cs ON cs.place_id = gmr.place_id
        """
    )
    rows = cur.fetchall() or []
    migrated = 0
    for row in rows:
        if isinstance(row, dict):
            place_id = row.get('place_id')
            shop_id = row.get('shop_id')
            rating = row.get('rating')
            text = row.get('review_text')
            pub = row.get('publish_time')
            rel = row.get('relative_time')
            author = row.get('author_display_name')
        else:
            place_id, rating, text, pub, rel, author, shop_id = (list(row) + [None] * 7)[:7]
        author = str(author or '').strip() or 'Google User'
        try:
            pub_int = int(pub) if pub is not None else None
        except (TypeError, ValueError):
            pub_int = None
        created = _publish_time_to_created_at(pub_int)
        cur.execute(
            """
            SELECT 1 FROM reviews
            WHERE place_id = %s AND review_source = %s
              AND author_display_name = %s AND external_publish_time IS NOT DISTINCT FROM %s
            """,
            (place_id, GOOGLE_REVIEW_SOURCE, author, pub_int),
        )
        if cur.fetchone():
            continue
        text_body = text or ''
        cur.execute(
            """
            INSERT INTO reviews (
                user_id, shop_id, place_id, rating, review_text,
                review_text_normalized,
                created_at, updated_at, review_source,
                author_display_name, relative_time, external_publish_time
            )
            VALUES (NULL, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                shop_id,
                place_id,
                rating,
                text_body,
                compute_review_text_normalized(text_body),
                created,
                created,
                GOOGLE_REVIEW_SOURCE,
                author,
                rel,
                pub_int,
            ),
        )
        migrated += 1

    cur.execute('DROP TABLE IF EXISTS google_maps_reviews CASCADE')
    conn.commit()
    if migrated:
        logger.info('Migrasi %s baris dari google_maps_reviews ke reviews', migrated)


def import_google_reviews_snapshot(
    json_path: str | None = None,
    *,
    conn=None,
) -> dict[str, Any]:
    path = json_path or DEFAULT_SNAPSHOT_PATH
    summary: dict[str, Any] = {
        'snapshot_path': path,
        'shops_processed': 0,
        'reviews_inserted': 0,
        'reviews_removed': 0,
        'shops_updated': 0,
        'fts_refreshed': 0,
        'fts_failed': 0,
        'skipped_place_ids': [],
        'warnings': [],
        'errors': [],
    }
    if not os.path.isfile(path):
        summary['errors'].append(f'File tidak ditemukan: {path}')
        return summary

    with open(path, 'r', encoding='utf-8') as handle:
        payload = json.load(handle)

    shops = payload.get('shops') or []
    if not isinstance(shops, list):
        summary['errors'].append('Format snapshot: shops bukan array')
        return summary

    snapshot_at = _parse_snapshot_generated_at(payload)
    snapshot_at_iso = snapshot_at.isoformat() if snapshot_at else None

    own_conn = conn is None
    if own_conn:
        conn = get_connection()
    ensure_reviews_unified_schema(conn)
    cur = conn.cursor()
    fts_pending_place_ids: list[str] = []
    embedding_pending: list[tuple[int, str]] = []

    for shop in shops:
        if not isinstance(shop, dict):
            continue
        place_id = str(shop.get('db_place_id') or '').strip()
        if not place_id:
            continue

        google_place_id = str(shop.get('google_place_id') or '').strip()
        if google_place_id and google_place_id != place_id:
            summary['warnings'].append(
                f'{place_id}: db_place_id != google_place_id ({google_place_id})'
            )

        cur.execute(
            'SELECT id FROM coffee_shops WHERE place_id = %s',
            (place_id,),
        )
        shop_row = cur.fetchone()
        if not shop_row:
            summary['skipped_place_ids'].append(place_id)
            continue
        shop_id = shop_row[0] if not isinstance(shop_row, dict) else shop_row.get('id')

        cur.execute(
            """
            SELECT COUNT(*) FROM reviews
            WHERE place_id = %s AND review_source = %s
            """,
            (place_id, GOOGLE_REVIEW_SOURCE),
        )
        removed_row = cur.fetchone()
        removed_before = int((removed_row[0] if removed_row else 0) or 0)

        cur.execute(
            """
            SELECT id FROM reviews
            WHERE place_id = %s AND review_source = %s
            """,
            (place_id, GOOGLE_REVIEW_SOURCE),
        )
        old_review_rows = cur.fetchall() or []
        old_review_ids: list[int] = []
        for old_row in old_review_rows:
            if isinstance(old_row, dict):
                rid = old_row.get('id')
            else:
                rid = old_row[0] if old_row else None
            if rid is not None:
                old_review_ids.append(int(rid))
        if old_review_ids:
            from retrieval.embedding_store import embeddings_table

            emb_ph = ','.join(['%s'] * len(old_review_ids))
            # Tabel vektor aktif (mis. review_embeddings_gemini), bukan nama lama yang di-hard-code.
            cur.execute(
                f'DELETE FROM {embeddings_table()} WHERE review_id IN ({emb_ph})',
                tuple(old_review_ids),
            )

        cur.execute(
            """
            DELETE FROM reviews
            WHERE place_id = %s AND review_source = %s
            """,
            (place_id, GOOGLE_REVIEW_SOURCE),
        )
        summary['reviews_removed'] += removed_before

        reviews_raw = shop.get('reviews') or []
        inserted = 0
        shop_trimmed: list[dict] = []
        for rev in reviews_raw:
            trimmed = trim_review_for_storage(rev)
            text_body = (trimmed.get('text') or '').strip()
            if not text_body:
                continue
            author = str(trimmed.get('author_display_name') or '').strip() or 'Google User'
            pub = trimmed.get('publish_time')
            try:
                pub_int = int(pub) if pub is not None else None
            except (TypeError, ValueError):
                pub_int = None
            rating = trimmed.get('rating')
            try:
                rating_int = int(rating) if rating is not None else None
            except (TypeError, ValueError):
                rating_int = None

            created = _publish_time_to_created_at(pub_int)
            text_body = trimmed.get('text') or ''
            cur.execute(
                """
                INSERT INTO reviews (
                    user_id, shop_id, place_id, rating, review_text,
                    review_text_normalized,
                    created_at, updated_at, review_source,
                    author_display_name, relative_time, external_publish_time
                )
                VALUES (NULL, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    shop_id,
                    place_id,
                    rating_int,
                    text_body,
                    compute_review_text_normalized(text_body),
                    created,
                    created,
                    GOOGLE_REVIEW_SOURCE,
                    author,
                    trimmed.get('relative_time'),
                    pub_int,
                ),
            )
            new_row = cur.fetchone()
            review_id = (
                new_row[0]
                if new_row and not isinstance(new_row, dict)
                else (new_row.get('id') if isinstance(new_row, dict) else None)
            )
            if review_id:
                embedding_pending.append((int(review_id), trimmed.get('text') or ''))
            inserted += 1
            shop_trimmed.append(trimmed)

        summary['reviews_inserted'] += inserted
        summary['shops_processed'] += 1
        fts_pending_place_ids.append(place_id)

        cur.execute(
            'SELECT google_places_snapshot, rating, total_reviews FROM coffee_shops WHERE place_id = %s',
            (place_id,),
        )
        row = cur.fetchone()
        existing_snapshot = {}
        old_rating = None
        old_total = None
        if row:
            if isinstance(row, dict):
                existing_snapshot = _parse_json_col(row.get('google_places_snapshot'))
                old_rating = row.get('rating')
                old_total = row.get('total_reviews')
            else:
                existing_snapshot = _parse_json_col(row[0])
                old_rating = row[1]
                old_total = row[2]

        merged = {**existing_snapshot}
        aggregates = dict(merged.get('aggregates') or {})
        google_rating = shop.get('google_rating')
        google_total = shop.get('google_user_rating_count')
        if google_rating is not None:
            aggregates['rating'] = google_rating
        if google_total is not None:
            aggregates['user_ratings_total'] = google_total
        merged['aggregates'] = aggregates
        merged['reviews'] = shop_trimmed
        if snapshot_at_iso:
            merged['fetched_at'] = snapshot_at_iso
        if shop.get('google_maps_uri'):
            merged['google_maps_url'] = shop.get('google_maps_uri')

        new_rating = float(google_rating) if google_rating is not None else old_rating
        new_total = int(google_total) if google_total is not None else old_total

        cur.execute(
            """
            UPDATE coffee_shops
            SET rating = %s,
                total_reviews = %s,
                google_places_snapshot = %s::jsonb,
                updated_at = NOW()
            WHERE place_id = %s
            """,
            (
                new_rating if new_rating is not None else 0,
                new_total if new_total is not None else 0,
                json.dumps(merged, ensure_ascii=False),
                place_id,
            ),
        )
        if cur.rowcount:
            summary['shops_updated'] += 1

    conn.commit()
    if own_conn:
        conn.close()

    if embedding_pending:
        try:
            from retrieval.embedding_store import schedule_review_embedding_after_write

            for pending_id, pending_text in embedding_pending:
                try:
                    schedule_review_embedding_after_write(pending_id, pending_text)
                except Exception as embed_err:
                    logger.debug('embedding schedule skip(%s): %s', pending_id, embed_err)
        except Exception as embed_import_err:
            logger.warning('embedding batch setelah commit gagal: %s', embed_import_err)

    if fts_pending_place_ids:
        from retrieval.search_store import refresh_shop_search_document

        for pid in fts_pending_place_ids:
            try:
                if refresh_shop_search_document(pid):
                    summary['fts_refreshed'] += 1
                else:
                    summary['fts_failed'] += 1
            except Exception as fts_err:
                logger.warning('refresh_shop_search_document(%s) setelah impor: %s', pid, fts_err)
                summary['fts_failed'] += 1

    logger.info(
        'Impor snapshot selesai: %s toko, %s ulasan, fts_ok=%s fts_fail=%s',
        summary['shops_processed'],
        summary['reviews_inserted'],
        summary.get('fts_refreshed', 0),
        summary.get('fts_failed', 0),
    )
    return summary


def append_google_places_reviews(
    place_id: str,
    reviews: list[dict[str, Any]],
    *,
    min_rating: int = 5,
    max_rating: int = 5,
    conn=None,
) -> dict[str, Any]:
    """
    Tambah ulasan google_places tanpa menghapus yang ada (top-up bucket bintang).
    """
    pid = (place_id or '').strip()
    if not pid:
        return {'success': False, 'error': 'place_id required', 'inserted': 0}

    own_conn = conn is None
    if own_conn:
        conn = get_connection()
    ensure_reviews_unified_schema(conn)
    cur = conn.cursor()

    cur.execute('SELECT id FROM coffee_shops WHERE place_id = %s', (pid,))
    shop_row = cur.fetchone()
    if not shop_row:
        if own_conn:
            conn.close()
        return {'success': False, 'error': 'shop not found', 'inserted': 0}
    shop_id = shop_row[0] if not isinstance(shop_row, dict) else shop_row.get('id')

    inserted = 0
    skipped_dup = 0
    skipped_rating = 0
    skipped_no_text = 0
    embedding_pending: list[tuple[int, str]] = []

    for rev in reviews or []:
        trimmed = trim_review_for_storage(rev)
        text_body = (trimmed.get('text') or '').strip()
        if not text_body:
            skipped_no_text += 1
            continue
        rating = trimmed.get('rating')
        try:
            rating_int = int(rating) if rating is not None else None
        except (TypeError, ValueError):
            rating_int = None
        if rating_int is None or rating_int < min_rating or rating_int > max_rating:
            skipped_rating += 1
            continue

        author = str(trimmed.get('author_display_name') or '').strip() or 'Google User'
        pub = trimmed.get('publish_time')
        try:
            pub_int = int(pub) if pub is not None else None
        except (TypeError, ValueError):
            pub_int = None

        cur.execute(
            """
            SELECT 1 FROM reviews
            WHERE place_id = %s AND review_source = %s
              AND author_display_name = %s AND external_publish_time IS NOT DISTINCT FROM %s
            """,
            (pid, GOOGLE_REVIEW_SOURCE, author, pub_int),
        )
        if cur.fetchone():
            skipped_dup += 1
            continue

        created = _publish_time_to_created_at(pub_int)
        cur.execute(
            """
            INSERT INTO reviews (
                user_id, shop_id, place_id, rating, review_text,
                review_text_normalized,
                created_at, updated_at, review_source,
                author_display_name, relative_time, external_publish_time
            )
            VALUES (NULL, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                shop_id,
                pid,
                rating_int,
                text_body,
                compute_review_text_normalized(text_body),
                created,
                created,
                GOOGLE_REVIEW_SOURCE,
                author,
                trimmed.get('relative_time'),
                pub_int,
            ),
        )
        new_row = cur.fetchone()
        review_id = (
            new_row[0]
            if new_row and not isinstance(new_row, dict)
            else (new_row.get('id') if isinstance(new_row, dict) else None)
        )
        if review_id:
            embedding_pending.append((int(review_id), text_body))
        inserted += 1

    conn.commit()
    if own_conn:
        conn.close()

    if embedding_pending:
        try:
            from retrieval.embedding_store import schedule_review_embedding_after_write

            for pending_id, pending_text in embedding_pending:
                try:
                    schedule_review_embedding_after_write(pending_id, pending_text)
                except Exception:
                    pass
        except Exception:
            pass

    if inserted:
        try:
            from retrieval.search_store import refresh_shop_search_document

            refresh_shop_search_document(pid)
        except Exception as fts_err:
            logger.warning('refresh_shop_search_document(%s) setelah top-up: %s', pid, fts_err)

    return {
        'success': True,
        'place_id': pid,
        'inserted': inserted,
        'skipped_duplicate': skipped_dup,
        'skipped_rating': skipped_rating,
        'skipped_no_text': skipped_no_text,
    }
