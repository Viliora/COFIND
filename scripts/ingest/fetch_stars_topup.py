#!/usr/bin/env python3
"""
Top-up ulasan google_places per bintang (append, tidak menghapus ulasan lama).

Daftar toko: total ulasan di DB < max_total (default 50), urut terendah dulu;
hanya fetch bila masih ada bintang di bawah target (default 10).

  python scripts/ingest/fetch_stars_topup.py --dry-run
  python scripts/ingest/fetch_stars_topup.py --run --stars 1,2,3,4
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
from searchapi_client import (  # noqa: E402
    extract_data_id_from_maps_uri,
    iter_google_maps_reviews,
    searchapi_review_to_snapshot_row,
)
from searchapi_reviews_bridge import resolve_max_pages_for_small_text_fetch  # noqa: E402

GOOGLE_SOURCE = 'google_places'


def _star_counts(place_id: str) -> dict[int, int]:
    conn = get_connection()
    try:
        cur = conn.cursor()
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
        out = {i: 0 for i in range(1, 6)}
        for row in cur.fetchall():
            out[int(row[0])] = int(row[1])
        return out
    finally:
        conn.close()


def _total_reviews(place_id: str) -> int:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COUNT(*)::int FROM reviews
            WHERE place_id = %s AND review_source = %s
            """,
            (place_id, GOOGLE_SOURCE),
        )
        row = cur.fetchone()
        return int(row[0] if row else 0)
    finally:
        conn.close()


def list_shops_below_total(*, max_total: int) -> list[dict]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT id, place_id, name, google_maps_url, total_reviews
            FROM coffee_shops
            ORDER BY name
            """
        )
        shops: list[dict] = []
        totals: list[tuple[int, dict]] = []
        for row in cur.fetchall():
            if isinstance(row, dict):
                shop = row
            else:
                shop = {
                    'id': row[0],
                    'place_id': row[1],
                    'name': row[2],
                    'google_maps_url': row[3],
                    'total_reviews': row[4],
                }
            pid = str(shop['place_id'])
            db_total = _total_reviews(pid)
            if db_total >= max_total:
                continue
            shop['db_review_count'] = db_total
            shop['star_counts'] = _star_counts(pid)
            totals.append((db_total, shop))
        totals.sort(key=lambda t: (t[0], str(t[1].get('name') or '')))
        return [s for _, s in totals]
    finally:
        conn.close()


def _still_needs(counts: dict[int, int], *, target: int, stars: set[int]) -> bool:
    return any(counts.get(s, 0) < target for s in stars)


def _total_need(counts: dict[int, int], *, target: int, stars: set[int]) -> int:
    return sum(max(0, target - counts.get(s, 0)) for s in stars)


def _sort_phases(stars_wanted: set[int]) -> list[str]:
    phases: list[str] = []
    if stars_wanted & {1, 2, 3}:
        phases.append('lowest_rating')
    phases.extend(['newest', 'highest_rating'])
    ordered: list[str] = []
    seen: set[str] = set()
    for phase in phases:
        if phase in seen:
            continue
        seen.add(phase)
        ordered.append(phase)
    return ordered


def _rating_star(snap: dict) -> int | None:
    try:
        star = int(round(float(snap.get('rating'))))
    except (TypeError, ValueError):
        return None
    if 1 <= star <= 5:
        return star
    return None


def topup_shop(
    shop: dict,
    *,
    target: int,
    stars: set[int],
    delay: float,
    dry_run: bool,
) -> dict:
    pid = str(shop['place_id'])
    name = shop.get('name') or pid
    counts = _star_counts(pid)
    need = _total_need(counts, target=target, stars=stars)
    if not _still_needs(counts, target=target, stars=stars):
        return {
            'place_id': pid,
            'name': name,
            'skipped': True,
            'reason': 'target_met',
            'counts': counts,
        }

    if dry_run:
        return {
            'place_id': pid,
            'name': name,
            'skipped': False,
            'dry_run': True,
            'need': need,
            'counts': counts,
        }

    url = str(shop.get('google_maps_url') or '').strip()
    did = extract_data_id_from_maps_uri(url) or None
    use_place_id = pid.startswith('ChIJ')
    pages = min(
        40, resolve_max_pages_for_small_text_fetch(max(need, 10), max_pages_override=None) + 5
    )

    inserted = 0
    dup = 0
    seen_api: set[str] = set()
    scanned = 0

    try:
        for sort_by in _sort_phases(stars):
            counts = _star_counts(pid)
            if not _still_needs(counts, target=target, stars=stars):
                break
            for row in iter_google_maps_reviews(
                data_id=None if use_place_id else did,
                place_id=pid if use_place_id or not did else None,
                max_pages=pages,
                max_reviews=None,
                sort_by=sort_by,
                request_delay_seconds=delay,
            ):
                scanned += 1
                snap = searchapi_review_to_snapshot_row(row)
                if not review_has_text(snap):
                    continue
                star = _rating_star(snap)
                if star is None or star not in stars:
                    continue
                counts = _star_counts(pid)
                if counts.get(star, 0) >= target:
                    continue
                key = _review_dedupe_key(snap)
                if key in seen_api:
                    continue
                seen_api.add(key)
                one = append_google_places_reviews(
                    pid,
                    [snap],
                    min_rating=1,
                    max_rating=5,
                )
                inserted += int(one.get('inserted') or 0)
                dup += int(one.get('skipped_duplicate') or 0)
                if inserted and not _still_needs(_star_counts(pid), target=target, stars=stars):
                    break
    except Exception as err:
        return {
            'place_id': pid,
            'name': name,
            'error': str(err)[:300],
            'counts': _star_counts(pid),
            'inserted': inserted,
            'dup': dup,
        }

    after = _star_counts(pid)
    return {
        'place_id': pid,
        'name': name,
        'inserted': inserted,
        'dup': dup,
        'scanned': scanned,
        'before': shop.get('star_counts'),
        'after': after,
        'db_total_after': _total_reviews(pid),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description='Top-up bintang untuk toko dengan total ulasan DB < cap'
    )
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--target', type=int, default=10)
    parser.add_argument(
        '--max-total', type=int, default=50, help='Hanya toko dengan jumlah ulasan DB < nilai ini'
    )
    parser.add_argument(
        '--stars',
        default='1,2,3,4',
        help='Bintang yang diisi (default 1,2,3,4 — bintang 5 diasumsikan sudah penuh)',
    )
    parser.add_argument('--delay', type=float, default=2.0)
    parser.add_argument('--place-id', action='append', default=None)
    args = parser.parse_args()

    star_set = {int(s.strip()) for s in args.stars.split(',') if s.strip().isdigit()}
    star_set = {s for s in star_set if 1 <= s <= 5}
    if not star_set:
        print('Tidak ada bintang valid di --stars', file=sys.stderr)
        return 1

    target = max(1, int(args.target))
    max_total = max(1, int(args.max_total))

    if args.place_id:
        shops = []
        conn = get_connection()
        try:
            cur = conn.cursor()
            for pid in args.place_id:
                cur.execute(
                    """
                    SELECT id, place_id, name, google_maps_url, total_reviews
                    FROM coffee_shops WHERE place_id = %s
                    """,
                    (pid.strip(),),
                )
                row = cur.fetchone()
                if not row:
                    continue
                shop = {
                    'id': row[0],
                    'place_id': row[1],
                    'name': row[2],
                    'google_maps_url': row[3],
                    'total_reviews': row[4],
                }
                shop['db_review_count'] = _total_reviews(str(shop['place_id']))
                shop['star_counts'] = _star_counts(str(shop['place_id']))
                shops.append(shop)
        finally:
            conn.close()
        shops.sort(key=lambda s: (s['db_review_count'], str(s.get('name') or '')))
    else:
        shops = list_shops_below_total(max_total=max_total)

    if not shops:
        print('Tidak ada toko di bawah max-total.', flush=True)
        return 0

    run = bool(args.run)
    if not run and not args.dry_run:
        args.dry_run = True

    print(f'Toko DB total < {max_total}: {len(shops)} (urut total terendah)', flush=True)
    for shop in shops:
        sc = shop['star_counts']
        need = _total_need(sc, target=target, stars=star_set)
        flags = ' '.join(f'★{s}={sc.get(s, 0)}' for s in range(1, 6))
        mark = 'FETCH' if need > 0 else 'ok'
        print(
            f'  [{mark}] total={shop["db_review_count"]} {shop.get("name")[:48]} | {flags} | butuh +{need}',
            flush=True,
        )

    if args.dry_run and not run:
        print('\nDry-run. Tambahkan --run untuk SearchApi.', flush=True)
        return 0

    for index, shop in enumerate(shops):
        sc = shop['star_counts']
        if not _still_needs(sc, target=target, stars=star_set):
            continue
        print(f'\n[{index + 1}/{len(shops)}] {shop.get("name")} …', flush=True)
        out = topup_shop(shop, target=target, stars=star_set, delay=args.delay, dry_run=False)
        if out.get('error'):
            print(f'  ERROR: {out["error"]}', flush=True)
            continue
        if out.get('skipped'):
            continue
        print(
            f'  scan={out.get("scanned")} insert={out.get("inserted")} dup={out.get("dup")} '
            f'total_db={out.get("db_total_after")} after={out.get("after")}',
            flush=True,
        )

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
