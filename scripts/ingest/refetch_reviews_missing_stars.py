#!/usr/bin/env python3
"""
Fetch ulasan SearchApi untuk toko yang masih kurang per bintang (google_places di DB).

Target: hingga 20 ulasan per bintang 1–5 (sampling stratified, cap 100/toko).

Contoh:
  python scripts/ingest/refetch_reviews_missing_stars.py --dry-run
  python scripts/ingest/refetch_reviews_missing_stars.py --run --import-db
  python scripts/ingest/refetch_reviews_missing_stars.py --run --import-db --target-per-star 20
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

from db_backend import get_connection  # noqa: E402
from google_reviews_snapshot_import import (  # noqa: E402
    DEFAULT_SNAPSHOT_PATH,
    import_google_reviews_snapshot,
)
from searchapi_reviews_bridge import (  # noqa: E402
    DEFAULT_MAX_REVIEWS_PER_SHOP,
    DEFAULT_OUTPUT_PATH,
    DEFAULT_REVIEW_SORT,
    SORT_FETCH_ALL_WITH_TEXT,
    fetch_shop_reviews_via_searchapi,
    is_small_shop_full_text_fetch,
    plan_searchapi_fetch,
    resolve_max_pages_for_small_text_fetch,
    resolve_max_pages_for_target,
    resolve_shop_review_fetch_target,
)

GOOGLE_SOURCE = 'google_places'


def find_place_ids_needing_refetch(
    *,
    target_per_star: int,
    only_star_zero: bool,
) -> list[dict]:
    """
    Kembalikan {place_id, name, star_counts} untuk toko yang perlu di-fetch ulang.
    only_star_zero: hanya jika ada bintang dengan count == 0.
    """
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT cs.place_id, cs.name
            FROM coffee_shops cs
            ORDER BY cs.name
            """
        )
        shops = [(str(r[0]), str(r[1] or '')) for r in cur.fetchall() if r and r[0]]
        needy: list[dict] = []
        for place_id, name in shops:
            cur.execute(
                """
                SELECT ROUND(rating)::int AS star, COUNT(*)::int AS c
                FROM reviews
                WHERE place_id = %s
                  AND review_source = %s
                  AND rating IS NOT NULL
                  AND ROUND(rating) BETWEEN 1 AND 5
                GROUP BY ROUND(rating)::int
                """,
                (place_id, GOOGLE_SOURCE),
            )
            counts = {str(i): 0 for i in range(1, 6)}
            for row in cur.fetchall():
                star = str(int(row[0]))
                counts[star] = int(row[1])
            missing = any(counts[str(s)] < target_per_star for s in range(1, 6))
            has_zero = any(counts[str(s)] == 0 for s in range(1, 6))
            if not missing:
                continue
            if only_star_zero and not has_zero:
                continue
            needy.append({'place_id': place_id, 'name': name, 'star_counts': counts})
        return needy
    finally:
        conn.close()


def _load_shop_rows(place_ids: list[str]) -> list[dict]:
    if not place_ids:
        return []
    conn = get_connection()
    try:
        cur = conn.cursor()
        ph = ','.join(['%s'] * len(place_ids))
        cur.execute(
            f"""
            SELECT id, place_id, name, google_maps_url, total_reviews
            FROM coffee_shops
            WHERE place_id IN ({ph})
            ORDER BY name
            """,
            tuple(place_ids),
        )
        rows = cur.fetchall()
        out = []
        for row in rows:
            if isinstance(row, dict):
                out.append(row)
            else:
                out.append(
                    {
                        'id': row[0],
                        'place_id': row[1],
                        'name': row[2],
                        'google_maps_url': row[3],
                        'total_reviews': row[4],
                    }
                )
        return out
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description='Refetch ulasan untuk toko dengan bucket bintang kurang'
    )
    parser.add_argument(
        '--dry-run', action='store_true', help='Hanya daftar toko (default jika tanpa --run)'
    )
    parser.add_argument('--run', action='store_true', help='Panggil SearchApi')
    parser.add_argument('--import-db', action='store_true', help='Impor snapshot setelah fetch')
    parser.add_argument(
        '--target-per-star',
        type=int,
        default=20,
        help='Anggap perlu refetch jika ada bintang di bawah angka ini (default 20)',
    )
    parser.add_argument(
        '--only-star-zero',
        action='store_true',
        help='Hanya toko dengan minimal satu bintang bernilai 0',
    )
    parser.add_argument(
        '--max-reviews',
        type=int,
        default=DEFAULT_MAX_REVIEWS_PER_SHOP,
        help='Cap sampling per toko',
    )
    parser.add_argument('-o', '--output', default=DEFAULT_OUTPUT_PATH)
    parser.add_argument('--limit', type=int, default=None, help='Maks toko di-fetch (urutan needy)')
    parser.add_argument('--json', action='store_true', help='Keluarkan daftar needy sebagai JSON')
    args = parser.parse_args()

    needy = find_place_ids_needing_refetch(
        target_per_star=max(1, args.target_per_star),
        only_star_zero=args.only_star_zero,
    )

    if args.json:
        print(json.dumps(needy, indent=2, ensure_ascii=False))
        return 0

    print(f'Toko perlu refetch: {len(needy)} (target ≥{args.target_per_star}/bintang)')
    for item in needy:
        sc = item['star_counts']
        print(
            f'  - {item["name"][:50]} | ★1={sc["1"]} ★2={sc["2"]} ★3={sc["3"]} '
            f'★4={sc["4"]} ★5={sc["5"]}'
        )

    if not args.run:
        print('\nDry-run. Tambahkan --run [--import-db] untuk fetch.')
        return 0

    if args.limit is not None:
        needy = needy[: max(0, int(args.limit))]

    place_ids = [n['place_id'] for n in needy]
    shops = _load_shop_rows(place_ids)
    if not shops:
        print('Tidak ada baris coffee_shops.', file=sys.stderr)
        return 1

    plans = plan_searchapi_fetch(shops, max_reviews_override=args.max_reviews)
    blocked = [p for p in plans if not p.get('can_fetch')]
    if blocked:
        print(
            f'Peringatan: {len(blocked)} toko tanpa data_id/place_id untuk SearchApi.', flush=True
        )

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    shop_blocks: list[dict] = []
    errors = 0

    for index, shop in enumerate(shops):
        print(f'[{index + 1}/{len(shops)}] Fetch {shop.get("name")} …', flush=True)
        review_target = resolve_shop_review_fetch_target(
            shop,
            max_reviews_override=args.max_reviews,
        )
        small = is_small_shop_full_text_fetch(shop)
        if small:
            pages = resolve_max_pages_for_small_text_fetch(review_target, max_pages_override=None)
            sort_by = SORT_FETCH_ALL_WITH_TEXT
        else:
            pages = resolve_max_pages_for_target(review_target, max_pages_override=None)
            sort_by = DEFAULT_REVIEW_SORT
        block = fetch_shop_reviews_via_searchapi(
            shop,
            max_pages=pages,
            max_reviews=review_target,
            sort_by=sort_by,
            request_delay_seconds=3.0,
        )
        if block.get('error'):
            errors += 1
            print(f'  ERROR: {block.get("error")}', flush=True)
        telem = (block.get('searchapi') or {}).get('star_stratified_sample') or {}
        sel = telem.get('per_star_selected') or {}
        print(
            f'  ulasan={block.get("reviews_count_returned")} '
            f'★1={sel.get("1")} ★2={sel.get("2")} ★3={sel.get("3")} '
            f'★4={sel.get("4")} ★5={sel.get("5")}',
            flush=True,
        )
        shop_blocks.append(block)

        if args.import_db:
            mini_snapshot = {
                'generated_at': __import__('datetime')
                .datetime.now(
                    __import__('datetime').timezone.utc,
                )
                .isoformat(),
                'source': 'searchapi.io/google_maps_reviews',
                'shops': [block],
            }
            tmp = out_path.with_suffix(f'.shop{index}.json')
            tmp.write_text(
                json.dumps(mini_snapshot, ensure_ascii=False, indent=2), encoding='utf-8'
            )
            summary = import_google_reviews_snapshot(str(tmp))
            print(
                f'  Import: +{summary.get("reviews_inserted")} / -{summary.get("reviews_removed")} reviews',
                flush=True,
            )
            try:
                tmp.unlink()
            except OSError:
                pass

    snapshot = {
        'generated_at': __import__('datetime')
        .datetime.now(
            __import__('datetime').timezone.utc,
        )
        .isoformat(),
        'source': 'searchapi.io/google_maps_reviews',
        'reviews_sort': DEFAULT_REVIEW_SORT,
        'shop_count': len(shop_blocks),
        'error_count': errors,
        'shops': shop_blocks,
    }
    out_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'Snapshot lengkap: {out_path}', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
