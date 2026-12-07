"""
Fetch SearchApi + impor DB per coffee_shop (tahan putus proses panjang).

Default: toko dengan ulasan di DB < 100 (atau --force semua).
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / '.env')

from db_backend import dict_from_row, get_connection
from google_reviews_snapshot_import import import_google_reviews_snapshot
from searchapi_reviews_bridge import (
    DEFAULT_MAX_REVIEWS_PER_SHOP,
    DEFAULT_REVIEW_SORT,
    _load_shops,
    build_searchapi_snapshot,
)


def _review_counts() -> dict[int, int]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        rows = cur.execute(
            """
            SELECT shop_id, COUNT(*)::int AS c
            FROM reviews
            WHERE shop_id IS NOT NULL
            GROUP BY shop_id
            """
        ).fetchall()
        out: dict[int, int] = {}
        for row in rows:
            item = dict_from_row(cur, row) or {}
            sid = item.get('shop_id')
            if sid is not None:
                out[int(sid)] = int(item.get('c') or 0)
        return out
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--force', action='store_true', help='Fetch ulang meski DB sudah >= cap')
    parser.add_argument('--delay', type=float, default=4.0)
    parser.add_argument('--max-reviews', type=int, default=DEFAULT_MAX_REVIEWS_PER_SHOP)
    parser.add_argument(
        '--sort-by',
        default=DEFAULT_REVIEW_SORT,
        choices=(
            DEFAULT_REVIEW_SORT,
            'lowest_then_highest',
            'most_relevant',
            'newest',
            'highest_rating',
            'lowest_rating',
        ),
    )
    args = parser.parse_args()

    shops = _load_shops()
    counts = _review_counts()
    cap = max(1, int(args.max_reviews))
    todo: list[dict] = []
    for shop in shops:
        sid = int(shop['id'])
        have = counts.get(sid, 0)
        if args.force or have < cap:
            todo.append(shop)

    if not todo:
        print('Semua toko sudah memenuhi cap ulasan di DB.')
        return 0

    print(f'Fetch {len(todo)}/{len(shops)} toko (cap {cap}, sort={args.sort_by})')
    failures = 0
    for index, shop in enumerate(todo, start=1):
        sid = int(shop['id'])
        name = shop.get('name')
        print(f'[{index}/{len(todo)}] {name} (id={sid})...', flush=True)
        snapshot = build_searchapi_snapshot(
            [shop],
            max_reviews_per_shop=cap,
            sort_by=args.sort_by,
            request_delay_seconds=args.delay,
        )
        block = (snapshot.get('shops') or [None])[0] or {}
        n = int(block.get('reviews_count_returned') or 0)
        err = block.get('error')
        if err:
            failures += 1
            print(f'  ERROR: {err[:200]}', flush=True)
        else:
            with tempfile.NamedTemporaryFile(
                mode='w',
                suffix='.json',
                delete=False,
                encoding='utf-8',
            ) as tmp:
                json.dump(snapshot, tmp, ensure_ascii=False, indent=2)
                tmp_path = tmp.name
            import_google_reviews_snapshot(tmp_path)
            Path(tmp_path).unlink(missing_ok=True)
            print(f'  OK: {n} ulasan diimpor', flush=True)

    print(f'Selesai. gagal={failures} sukses={len(todo) - failures}')
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())
