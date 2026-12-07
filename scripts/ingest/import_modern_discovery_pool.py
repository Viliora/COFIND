"""
Impor pool dari pontianak_modern_coffee_discovery.json ke coffee_shops (skip by name).

  python scripts/ingest/import_modern_discovery_pool.py
  python scripts/ingest/import_modern_discovery_pool.py --dry-run
  python scripts/ingest/import_modern_discovery_pool.py --exclude "Masterpiece Signature Pontianak"
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from api.admin_coffee_shop import normalize_shop_write_payload

load_dotenv(ROOT / '.env')

DEFAULT_JSON = ROOT / 'data' / 'pontianak_modern_coffee_discovery.json'

PRICE_LEVEL_TO_INT = {
    'PRICE_LEVEL_FREE': 0,
    'PRICE_LEVEL_INEXPENSIVE': 1,
    'PRICE_LEVEL_MODERATE': 2,
    'PRICE_LEVEL_EXPENSIVE': 3,
    'PRICE_LEVEL_VERY_EXPENSIVE': 4,
}


def price_level_int(raw: object) -> int | None:
    if raw is None or raw == '':
        return None
    if isinstance(raw, int):
        return raw
    key = str(raw).strip()
    if key.isdigit():
        return int(key)
    return PRICE_LEVEL_TO_INT.get(key)


def maps_url(place_id: str) -> str:
    return f'https://www.google.com/maps/place/?q=place_id:{place_id}'


def import_pool(
    path: Path,
    *,
    exclude_names: set[str],
    dry_run: bool,
) -> dict[str, int]:
    from db_backend import get_connection

    with path.open(encoding='utf-8') as f:
        payload = json.load(f)
    pool = payload.get('pool') or []

    exclude_lower = {n.strip().lower() for n in exclude_names if n.strip()}
    counts = {'skipped_exclude': 0, 'skipped_exists': 0, 'inserted': 0, 'errors': 0}

    conn = get_connection()
    cursor = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()

    for row in pool:
        name = str(row.get('name') or '').strip()
        place_id = str(row.get('place_id') or '').strip()
        if not place_id or not name:
            counts['errors'] += 1
            continue
        if name.lower() in exclude_lower:
            counts['skipped_exclude'] += 1
            print(f'SKIP (exclude): {name}')
            continue

        exists = cursor.execute(
            'SELECT 1 FROM coffee_shops WHERE place_id = ?',
            (place_id,),
        ).fetchone()
        if exists:
            counts['skipped_exists'] += 1
            print(f'SKIP (exists): {name}')
            continue

        fields = normalize_shop_write_payload(
            {
                'name': name,
                'address': row.get('address') or '',
                'rating': row.get('rating'),
                'total_reviews': row.get('total_reviews'),
                'latitude': row.get('latitude'),
                'longitude': row.get('longitude'),
                'google_maps_url': maps_url(place_id),
                'price_level': price_level_int(row.get('price_level')),
                'business_status': row.get('business_status'),
            }
        )

        if dry_run:
            counts['inserted'] += 1
            print(f'DRY-RUN insert: {name} ({place_id})')
            continue

        cursor.execute(
            """
            INSERT INTO coffee_shops (
                place_id, name, address, rating, total_reviews, created_at, updated_at,
                map_embed_url, latitude, longitude, opening_hours_display,
                phone, website, google_maps_url, price_level, business_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                place_id,
                fields['name'],
                fields['address'],
                fields['rating'],
                fields['total_reviews'],
                now,
                now,
                fields['map_embed_url'],
                fields['latitude'],
                fields['longitude'],
                fields['opening_hours_display'],
                fields['phone'],
                fields['website'],
                fields['google_maps_url'],
                fields['price_level'],
                fields['business_status'],
            ),
        )
        counts['inserted'] += 1
        print(f'INSERT: {name}')

    if not dry_run:
        conn.commit()
    conn.close()
    return counts


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('-i', '--input', type=Path, default=DEFAULT_JSON)
    parser.add_argument(
        '--exclude',
        action='append',
        default=['Masterpiece Signature Pontianak'],
        help='Nama toko yang tidak diimpor (bisa diulang)',
    )
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()

    if not args.input.is_file():
        print(f'File tidak ada: {args.input}', file=sys.stderr)
        return 1

    counts = import_pool(
        args.input,
        exclude_names=set(args.exclude),
        dry_run=args.dry_run,
    )
    print(
        f'inserted={counts["inserted"]} exists={counts["skipped_exists"]} '
        f'exclude={counts["skipped_exclude"]} errors={counts["errors"]}'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
