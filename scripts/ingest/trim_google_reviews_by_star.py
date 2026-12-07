#!/usr/bin/env python
"""
Potong ulasan google_places di DB sesuai sampling per bintang (max 100/toko).

Utamakan ulasan berisi teks; rating tanpa teks dihapus lebih dulu bila kuota penuh.
Sebelum hapus, baris yang dibuang disalin ke file arsip (--archive).

Usage:
  python scripts/ingest/trim_google_reviews_by_star.py --dry-run
  python scripts/ingest/trim_google_reviews_by_star.py --cap 50
  python scripts/ingest/trim_google_reviews_by_star.py --place-id ChIJ...
  python scripts/ingest/restore_google_reviews_archive.py data/archives/<file>.json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / '.env')

from core.db import dict_from_row, get_connection
from retrieval.embedding_store import embeddings_table
from retrieval.search_store import refresh_shop_search_document
from review_star_sampling import DEFAULT_MAX_REVIEWS_PER_SHOP, select_review_ids_to_keep
from review_trim_archive import write_trim_archive

GOOGLE_SOURCE = 'google_places'


def _place_ids_to_trim(
    *,
    place_id: str | None,
    min_star_count: int | None,
) -> list[str]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        if place_id:
            cur.execute(
                """
                SELECT DISTINCT place_id FROM reviews
                WHERE place_id = %s AND review_source = %s
                """,
                (place_id.strip(), GOOGLE_SOURCE),
            )
            return [str(r[0]) for r in cur.fetchall() if r and r[0]]

        if min_star_count is not None:
            cur.execute(
                """
                SELECT place_id
                FROM reviews
                WHERE review_source = %s AND rating BETWEEN 1 AND 5
                GROUP BY place_id, ROUND(rating)::int
                HAVING COUNT(*) > %s
                """,
                (GOOGLE_SOURCE, int(min_star_count)),
            )
            return sorted({str(r[0]) for r in cur.fetchall() if r and r[0]})

        cur.execute(
            """
            SELECT DISTINCT place_id FROM reviews
            WHERE review_source = %s
            ORDER BY place_id ASC
            """,
            (GOOGLE_SOURCE,),
        )
        return [str(r[0]) for r in cur.fetchall() if r and r[0]]
    finally:
        conn.close()


def _load_shop_reviews(place_id: str) -> list[dict]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT id, user_id, shop_id, place_id, rating, review_text,
                   created_at, updated_at, review_source,
                   author_display_name, relative_time, external_publish_time,
                   ingested_at
            FROM reviews
            WHERE place_id = %s AND review_source = %s
            ORDER BY id ASC
            """,
            (place_id, GOOGLE_SOURCE),
        )
        rows = cur.fetchall() or []
        return [dict_from_row(cur, row) or {} for row in rows]
    finally:
        conn.close()


def _delete_review_ids(ids: list[int], *, dry_run: bool) -> int:
    if not ids:
        return 0
    if dry_run:
        return len(ids)
    conn = get_connection()
    try:
        cur = conn.cursor()
        deleted = 0
        chunk = 200
        for i in range(0, len(ids), chunk):
            batch = ids[i : i + chunk]
            placeholders = ','.join(['%s'] * len(batch))
            for table in (
                embeddings_table(),
                'review_reports',
            ):
                try:
                    cur.execute(
                        f'DELETE FROM {table} WHERE review_id IN ({placeholders})',
                        tuple(batch),
                    )
                except Exception:
                    pass
            cur.execute(
                f'DELETE FROM reviews WHERE id IN ({placeholders})',
                tuple(batch),
            )
            deleted += int(cur.rowcount or 0)
        conn.commit()
        return deleted
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def plan_trim_for_place(
    place_id: str,
    *,
    cap: int,
) -> tuple[list[dict], list[dict], dict]:
    rows = _load_shop_reviews(place_id)
    keep_ids, telem = select_review_ids_to_keep(rows, cap=cap)
    kept = [r for r in rows if r.get('id') in keep_ids]
    removed = [r for r in rows if r.get('id') not in keep_ids]
    return kept, removed, telem


def trim_place(
    place_id: str,
    *,
    cap: int,
    dry_run: bool,
) -> dict:
    kept, removed, telem = plan_trim_for_place(place_id, cap=cap)
    before = len(kept) + len(removed)
    remove_ids = [int(r['id']) for r in removed if r.get('id') is not None]
    if not remove_ids:
        return {
            'place_id': place_id,
            'skipped': True,
            'reason': 'already_within_rules',
            'before': before,
            'kept': len(kept),
            'removed_rows': [],
        }
    deleted = _delete_review_ids(remove_ids, dry_run=dry_run)
    if not dry_run and deleted:
        refresh_shop_search_document(place_id)

    return {
        'place_id': place_id,
        'skipped': False,
        'before': before,
        'kept': len(kept),
        'deleted': deleted,
        'dry_run': dry_run,
        'telemetry': telem,
        'removed_rows': removed,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description='Trim google_places reviews per aturan bintang')
    parser.add_argument('--place-id', default=None)
    parser.add_argument('--cap', type=int, default=DEFAULT_MAX_REVIEWS_PER_SHOP)
    parser.add_argument(
        '--min-star-count',
        type=int,
        default=None,
        help='Opsional: hanya toko yang punya bintang dengan count > N',
    )
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument(
        '--archive',
        default=None,
        help='Path arsip JSON (default: data/archives/google_reviews_trim_<timestamp>.json)',
    )
    parser.add_argument(
        '--skip-archive',
        action='store_true',
        help='Jangan tulis arsip (tidak disarankan)',
    )
    args = parser.parse_args()

    place_ids = _place_ids_to_trim(place_id=args.place_id, min_star_count=args.min_star_count)
    if not place_ids:
        print(
            json.dumps({'status': 'noop', 'message': 'Tidak ada toko yang cocok filter.'}, indent=2)
        )
        return 0

    run_for_real = not args.dry_run
    if run_for_real and not args.skip_archive and not args.archive:
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        args.archive = str(ROOT / 'data' / 'archives' / f'google_reviews_trim_{stamp}.json')

    pending: list[tuple[str, list[dict], list[dict], dict]] = []
    archive_rows: list[dict] = []
    shop_meta: list[dict] = []

    for pid in place_ids:
        kept, removed, telem = plan_trim_for_place(pid, cap=args.cap)
        before = len(kept) + len(removed)
        if not removed:
            shop_meta.append(
                {
                    'place_id': pid,
                    'skipped': True,
                    'reason': 'already_within_rules',
                    'before': before,
                    'kept': len(kept),
                    'telemetry': telem,
                }
            )
            continue
        remove_ids = [int(r['id']) for r in removed if r.get('id') is not None]
        pending.append((pid, remove_ids, removed, telem))
        for row in removed:
            row_copy = dict(row)
            row_copy['archived_from_place_id'] = pid
            archive_rows.append(row_copy)
        shop_meta.append(
            {
                'place_id': pid,
                'skipped': False,
                'before': before,
                'kept': len(kept),
                'to_delete': len(remove_ids),
                'telemetry': telem,
            }
        )

    archive_path: str | None = None
    if archive_rows and args.dry_run:
        archive_path = '(dry-run: tidak ditulis)'
    elif archive_rows and run_for_real and not args.skip_archive:
        archive_path = str(
            write_trim_archive(
                args.archive,
                reviews=archive_rows,
                metadata={
                    'generated_at': datetime.now(timezone.utc).isoformat(),
                    'reason': 'trim_google_reviews_by_star',
                    'cap_per_shop': args.cap,
                    'place_ids': place_ids,
                    'total_to_remove': len(archive_rows),
                    'shops': shop_meta,
                },
            )
        )

    results = []
    total_deleted = 0
    for meta in shop_meta:
        if meta.get('skipped'):
            results.append(
                {k: v for k, v in meta.items() if k != 'telemetry'}
                | {
                    'telemetry': meta.get('telemetry'),
                }
            )
    for pid, remove_ids, _removed, telem in pending:
        if run_for_real:
            deleted = _delete_review_ids(remove_ids, dry_run=False)
            if deleted:
                refresh_shop_search_document(pid)
        else:
            deleted = len(remove_ids)
        total_deleted += deleted
        before = next(m['before'] for m in shop_meta if m.get('place_id') == pid)
        kept_n = next(m['kept'] for m in shop_meta if m.get('place_id') == pid)
        results.append(
            {
                'place_id': pid,
                'skipped': False,
                'before': before,
                'kept': kept_n,
                'deleted': deleted,
                'dry_run': bool(args.dry_run),
                'telemetry': telem,
            }
        )

    summary = {
        'status': 'dry_run' if args.dry_run else 'done',
        'shops_processed': len(results),
        'total_deleted': total_deleted,
        'archived_count': len(archive_rows),
        'archive_path': archive_path,
        'cap_per_shop': args.cap,
        'shops': results,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
