#!/usr/bin/env python3
"""
Top-up ulasan google_places via SerpApi (append, maks per bintang).

  python scripts/ingest/fetch_serpapi_shop_stars.py --place-id ChIJ... --run
  python scripts/ingest/fetch_serpapi_shop_stars.py --name "House of Le Gita" --run --target 10
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / '.env')

from db_backend import get_connection  # noqa: E402
from google_reviews_snapshot_import import append_google_places_reviews  # noqa: E402
from review_star_sampling import _review_dedupe_key, review_has_text  # noqa: E402
from searchapi_client import extract_data_id_from_maps_uri  # noqa: E402
from serpapi_client import (  # noqa: E402
    iter_serpapi_google_maps_reviews,
    serpapi_review_to_snapshot_row,
)

GOOGLE_SOURCE = 'google_places'


def _star_counts(place_id: str) -> dict[int, int]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT ROUND(rating)::int AS star, COUNT(*)::int AS c
            FROM reviews
            WHERE place_id = %s AND review_source = %s
              AND rating IS NOT NULL AND ROUND(rating) BETWEEN 1 AND 5
            GROUP BY ROUND(rating)::int
            """,
            (place_id, GOOGLE_SOURCE),
        )
        out = {i: 0 for i in range(1, 6)}
        for row in cur.fetchall():
            out[int(row[0])] = int(row[1])
        return out
    finally:
        conn.close()


def _load_shop(*, place_id: str | None, name: str | None) -> dict | None:
    conn = get_connection()
    try:
        cur = conn.cursor()
        if place_id:
            cur.execute(
                """
                SELECT id, place_id, name, google_maps_url, total_reviews
                FROM coffee_shops WHERE place_id = %s LIMIT 1
                """,
                (place_id.strip(),),
            )
        elif name:
            cur.execute(
                """
                SELECT id, place_id, name, google_maps_url, total_reviews
                FROM coffee_shops WHERE LOWER(TRIM(name)) = LOWER(TRIM(%s)) LIMIT 1
                """,
                (name.strip(),),
            )
        else:
            return None
        row = cur.fetchone()
        if not row:
            return None
        if isinstance(row, dict):
            return row
        return {
            'id': row[0],
            'place_id': row[1],
            'name': row[2],
            'google_maps_url': row[3],
            'total_reviews': row[4],
        }
    finally:
        conn.close()


def _still_needs(counts: dict[int, int], target: int) -> bool:
    return any(counts.get(s, 0) < target for s in range(1, 6))


def run_topup(shop: dict, *, target: int, delay: float, max_pages: int) -> dict:
    pid = str(shop['place_id'])
    url = str(shop.get('google_maps_url') or '').strip()
    did = extract_data_id_from_maps_uri(url)

    before = _star_counts(pid)
    if not _still_needs(before, target):
        return {'place_id': pid, 'skipped': True, 'before': before, 'after': before}

    sort_phases = ['lowest_rating', 'highest_rating', 'newest']
    inserted = 0
    dup = 0
    seen: set[str] = set()
    scanned = 0

    for sort_by in sort_phases:
        if not _still_needs(_star_counts(pid), target):
            break
        for row in iter_serpapi_google_maps_reviews(
            data_id=did,
            place_id=pid if not did else None,
            max_pages=max_pages,
            max_reviews=None,
            sort_by=sort_by,
            hl='id',
            request_delay_seconds=delay,
        ):
            scanned += 1
            snap = serpapi_review_to_snapshot_row(row)
            if not review_has_text(snap):
                continue
            try:
                star = int(round(float(snap.get('rating'))))
            except (TypeError, ValueError):
                continue
            if star < 1 or star > 5:
                continue
            counts = _star_counts(pid)
            if counts.get(star, 0) >= target:
                continue
            key = _review_dedupe_key(snap)
            if key in seen:
                continue
            seen.add(key)
            one = append_google_places_reviews(pid, [snap], min_rating=1, max_rating=5)
            inserted += int(one.get('inserted') or 0)
            dup += int(one.get('skipped_duplicate') or 0)
            if not _still_needs(_star_counts(pid), target):
                break

    after = _star_counts(pid)
    return {
        'place_id': pid,
        'name': shop.get('name'),
        'before': before,
        'after': after,
        'inserted': inserted,
        'dup': dup,
        'scanned': scanned,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description='SerpApi top-up ulasan per bintang')
    parser.add_argument('--place-id', default=None)
    parser.add_argument('--name', default=None)
    parser.add_argument('--target', type=int, default=10)
    parser.add_argument('--max-pages', type=int, default=15)
    parser.add_argument('--delay', type=float, default=1.5)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()

    shop = _load_shop(place_id=args.place_id, name=args.name)
    if not shop:
        print('Toko tidak ditemukan.', file=sys.stderr)
        return 1

    pid = str(shop['place_id'])
    counts = _star_counts(pid)
    print(f'{shop.get("name")} ({pid})', flush=True)
    print('Sebelum: ' + ' '.join(f'★{s}={counts.get(s, 0)}' for s in range(1, 6)), flush=True)

    if not _still_needs(counts, args.target):
        print('Sudah memenuhi target per bintang.', flush=True)
        return 0

    if not args.run:
        print('Dry-run. Tambahkan --run untuk memanggil SerpApi.', flush=True)
        return 0

    out = run_topup(shop, target=max(1, args.target), delay=args.delay, max_pages=args.max_pages)
    print(
        f'scan={out.get("scanned")} insert={out.get("inserted")} dup={out.get("dup")}',
        flush=True,
    )
    after = out.get('after') or {}
    print('Sesudah: ' + ' '.join(f'★{s}={after.get(s, 0)}' for s in range(1, 6)), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
