"""
Ambil ulasan Google via SearchApi (engine=google_maps_reviews).

Default: dry-run — hanya rencana (data_id / place_id), TIDAK memanggil API.
Jalankan fetch sungguhan hanya dengan flag --run.

Contoh:
  python scripts/ingest/fetch_searchapi_gmaps_reviews.py
  python scripts/ingest/fetch_searchapi_gmaps_reviews.py --place-id ChIJ...
  python scripts/ingest/fetch_searchapi_gmaps_reviews.py --run --limit 2
  python scripts/ingest/fetch_searchapi_gmaps_reviews.py --run --import-db
  python scripts/ingest/fetch_searchapi_gmaps_reviews.py --run --import-db
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / '.env')

from google_reviews_snapshot_import import (  # noqa: E402
    DEFAULT_SNAPSHOT_PATH,
    import_google_reviews_snapshot,
)
from searchapi_reviews_bridge import (  # noqa: E402
    DEFAULT_MAX_REVIEWS_PER_SHOP,
    DEFAULT_OUTPUT_PATH,
    DEFAULT_REVIEW_SORT,
    SORT_LOWEST_THEN_HIGHEST,
    SORT_STRATIFIED_STAR_SAMPLE,
    _load_shops,
    build_searchapi_snapshot,
    plan_searchapi_fetch,
)


def main() -> int:
    parser = argparse.ArgumentParser(description='SearchApi google_maps_reviews → snapshot')
    parser.add_argument(
        '--run', action='store_true', help='Panggil API SearchApi (default: dry-run)'
    )
    parser.add_argument('--place-id', dest='place_id', default=None)
    parser.add_argument('--limit', type=int, default=None)
    parser.add_argument('--shop-id', action='append', type=int, dest='shop_ids', default=None)
    parser.add_argument(
        '--max-total-reviews',
        type=int,
        default=None,
        metavar='N',
        help='Hanya toko dengan total_reviews < N (COALESCE 0 bila NULL)',
    )
    parser.add_argument(
        '--max-pages',
        type=int,
        default=None,
        help='Override halaman API per toko (default: otomatis dari --max-reviews)',
    )
    parser.add_argument(
        '--max-reviews',
        type=int,
        default=DEFAULT_MAX_REVIEWS_PER_SHOP,
        metavar='N',
        help=f'Maks ulasan per toko (default: {DEFAULT_MAX_REVIEWS_PER_SHOP})',
    )
    parser.add_argument(
        '--sort-by',
        default=DEFAULT_REVIEW_SORT,
        choices=(
            SORT_STRATIFIED_STAR_SAMPLE,
            SORT_LOWEST_THEN_HIGHEST,
            'most_relevant',
            'newest',
            'highest_rating',
            'lowest_rating',
        ),
        help=(
            f'Default: {SORT_STRATIFIED_STAR_SAMPLE} — pool lowest+highest+newest, '
            f'lalu sampling 20%/bintang (max {DEFAULT_MAX_REVIEWS_PER_SHOP}/toko)'
        ),
    )
    parser.add_argument('--delay', type=float, default=3.0, help='Jeda detik antar halaman API')
    parser.add_argument(
        '-o',
        '--output',
        default=DEFAULT_OUTPUT_PATH,
        help=f'Output JSON (default: {DEFAULT_OUTPUT_PATH})',
    )
    parser.add_argument(
        '--import-db',
        action='store_true',
        help='Setelah --run, impor ke DB via google_reviews_snapshot_import',
    )
    parser.add_argument('--json', action='store_true', help='Dry-run: keluarkan rencana JSON')
    args = parser.parse_args()

    shops = _load_shops(
        place_id=args.place_id,
        limit=args.limit,
        shop_ids=args.shop_ids,
        max_total_reviews=args.max_total_reviews,
    )
    if not shops:
        print('Tidak ada coffee_shops yang cocok filter.', file=sys.stderr)
        return 1

    plans = plan_searchapi_fetch(
        shops,
        max_reviews_override=args.max_reviews,
        max_pages_override=args.max_pages,
    )
    blocked = [p for p in plans if not p['can_fetch']]

    if not args.run:
        print(f'Dry-run: {len(plans)} toko ({len(blocked)} tanpa data_id/place_id).')
        print('Tambahkan --run untuk memanggil SearchApi.')
        if args.json:
            print(json.dumps({'plans': plans}, ensure_ascii=False, indent=2))
        else:
            for p in plans:
                mark = 'OK' if p['can_fetch'] else 'SKIP'
                print(
                    f'  [{mark}] {p.get("name")} | via={p["query_via"]} | '
                    f'target={p.get("fetch_review_target")} ulasan | '
                    f'max_pages={p.get("fetch_max_pages")} | '
                    f'db_total={p.get("db_total_reviews")} | place_id={p.get("place_id")}'
                )
        return 0

    fetchable = [s for s, p in zip(shops, plans) if p['can_fetch']]
    if not fetchable:
        print('Tidak ada toko yang bisa di-fetch.', file=sys.stderr)
        return 1

    snapshot = build_searchapi_snapshot(
        fetchable,
        max_pages=args.max_pages,
        max_reviews_per_shop=args.max_reviews,
        sort_by=args.sort_by,
        request_delay_seconds=args.delay,
    )
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding='utf-8')
    print(
        f'Wrote {out} — shops={snapshot["shop_count"]} errors={snapshot["error_count"]}',
        file=sys.stderr,
    )

    if args.import_db:
        import_google_reviews_snapshot(str(out))
        print('Impor DB selesai.', file=sys.stderr)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
