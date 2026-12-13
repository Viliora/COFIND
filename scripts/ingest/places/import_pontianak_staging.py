#!/usr/bin/env python
"""
Migrasi staging JSON → coffee_shops + reviews (google_places).

Jalankan hanya setelah review manual JSON dan perintah eksplisit:
  python scripts/ingest/places/validate_pontianak_staging.py
  python scripts/ingest/places/import_pontianak_staging.py --dry-run
  python scripts/ingest/places/import_pontianak_staging.py --input data/pontianak_coffee_new_staging.json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_IN = ROOT / 'data' / 'pontianak_coffee_new_staging.json'


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, default=DEFAULT_IN)
    parser.add_argument(
        '--top-by-reviews',
        type=int,
        default=0,
        help='Hanya impor N toko dengan total_reviews tertinggi (0 = semua)',
    )
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    if not args.input.is_file():
        print(f'Staging tidak ada: {args.input}', file=sys.stderr)
        return 1

    payload = json.loads(args.input.read_text(encoding='utf-8'))
    shops = [s for s in (payload.get('shops') or []) if not s.get('error')]
    if args.top_by_reviews and args.top_by_reviews > 0:
        shops = sorted(
            shops,
            key=lambda s: (-(int(s.get('total_reviews') or 0)), str(s.get('name') or '')),
        )[: args.top_by_reviews]
        payload = {
            **payload,
            'shops': shops,
            'shop_count': len(shops),
            'import_filter': {
                'top_by_reviews': args.top_by_reviews,
                'note': 'Hanya subset review terbanyak; sisanya tidak diimpor.',
            },
        }
        if not args.dry_run:
            args.input.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + '\n',
                encoding='utf-8',
            )
    print(f'Toko siap impor: {len(shops)}', flush=True)

    if args.dry_run:
        for s in shops:
            print(f'  would insert {s.get("place_id")} {s.get("name")}', flush=True)
        return 0

    from core.db import get_connection
    from ingest.review_snapshot import (
        GOOGLE_REVIEW_SOURCE,
        ensure_reviews_unified_schema,
        trim_review_for_storage,
    )

    conn = get_connection()
    ensure_reviews_unified_schema(conn)
    cur = conn.cursor()
    inserted_shops = 0
    inserted_reviews = 0

    for shop in shops:
        place_id = str(shop.get('place_id') or '').strip()
        if not place_id:
            continue
        exists = cur.execute(
            'SELECT 1 FROM coffee_shops WHERE place_id = %s',
            (place_id,),
        ).fetchone()
        if exists:
            print(f'SKIP shop exists: {place_id}', flush=True)
            continue

        now = datetime.utcnow().isoformat()
        cur.execute(
            """
            INSERT INTO coffee_shops (
                place_id, name, address, rating, total_reviews, created_at, updated_at,
                latitude, longitude, google_maps_url, price_level, business_status
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                place_id,
                shop.get('name') or '',
                shop.get('address') or '',
                shop.get('rating'),
                shop.get('total_reviews'),
                now,
                now,
                shop.get('latitude'),
                shop.get('longitude'),
                shop.get('google_maps_url'),
                shop.get('price_level'),
                shop.get('business_status'),
            ),
        )
        shop_row = cur.execute(
            'SELECT id FROM coffee_shops WHERE place_id = %s',
            (place_id,),
        ).fetchone()
        shop_id = shop_row[0] if shop_row else None
        inserted_shops += 1

        for rev in shop.get('reviews') or []:
            trimmed = trim_review_for_storage(rev)
            if not trimmed.get('text') and trimmed.get('rating') is None:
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
            created = datetime.utcnow().isoformat()
            cur.execute(
                """
                INSERT INTO reviews (
                    user_id, shop_id, place_id, rating, review_text,
                    created_at, updated_at, review_source,
                    author_display_name, relative_time, external_publish_time
                )
                VALUES (NULL, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    shop_id,
                    place_id,
                    rating_int,
                    trimmed.get('text') or '',
                    created,
                    created,
                    GOOGLE_REVIEW_SOURCE,
                    author,
                    trimmed.get('relative_time'),
                    pub_int,
                ),
            )
            inserted_reviews += 1

    conn.commit()
    conn.close()
    print(f'Selesai: {inserted_shops} toko, {inserted_reviews} review google_places', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
