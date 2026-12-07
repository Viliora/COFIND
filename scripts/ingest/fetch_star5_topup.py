#!/usr/bin/env python3
"""
Top-up ulasan bintang 5 (berisi teks) tanpa menghapus ulasan lain.

Contoh:
  python scripts/ingest/fetch_star5_topup.py --dry-run --all-shops --target 20
  python scripts/ingest/fetch_star5_topup.py --run --all-shops --target 20 --provider serpapi --sort relevant
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / '.env')
os.environ.setdefault('COFIND_DEFER_REVIEW_EMBEDDING', '1')

from db_backend import get_connection  # noqa: E402
from google_reviews_snapshot_import import append_google_places_reviews  # noqa: E402
from review_star_sampling import _review_dedupe_key, review_has_text  # noqa: E402
from searchapi_client import (  # noqa: E402
    extract_data_id_from_maps_uri,
    iter_google_maps_reviews,
    searchapi_review_to_snapshot_row,
)
from searchapi_reviews_bridge import resolve_max_pages_for_small_text_fetch  # noqa: E402
from serpapi_client import (  # noqa: E402
    iter_serpapi_google_maps_reviews,
    serpapi_review_to_snapshot_row,
)

GOOGLE_SOURCE = 'google_places'

SERP_RELEVANT_SORT_PHASES = ('qualityScore', 'relevant')
SEARCHAPI_RELEVANT_SORT_PHASES = ('highest_rating', 'newest')
FALLBACK_SORT_PHASES = ('highest_rating', 'newest')


def _count_star5(place_id: str) -> int:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COUNT(*)::int
            FROM reviews
            WHERE place_id = %s
              AND review_source = %s
              AND rating IS NOT NULL
              AND ROUND(rating) = 5
              AND COALESCE(TRIM(review_text), '') <> ''
            """,
            (place_id, GOOGLE_SOURCE),
        )
        row = cur.fetchone()
        return int(row[0] if row else 0)
    finally:
        conn.close()


def _load_all_shops() -> list[dict]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT id, place_id, name, google_maps_url, total_reviews
            FROM coffee_shops
            ORDER BY name ASC
            """
        )
        out: list[dict] = []
        for row in cur.fetchall():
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


def _load_shops_by_place_ids(place_ids: list[str]) -> list[dict]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        out: list[dict] = []
        for pid in place_ids:
            cur.execute(
                """
                SELECT id, place_id, name, google_maps_url, total_reviews
                FROM coffee_shops WHERE place_id = %s
                """,
                (pid.strip(),),
            )
            row = cur.fetchone()
            if row:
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


def _resolve_sort_phases(sort_mode: str, *, provider: str) -> tuple[str, ...]:
    mode = (sort_mode or 'relevant').strip().lower()
    if provider == 'serpapi':
        if mode in ('relevant', 'most_relevant'):
            return SERP_RELEVANT_SORT_PHASES
        if mode == 'qualityscore':
            return ('qualityScore',)
        if mode in SERP_RELEVANT_SORT_PHASES:
            return (mode,)
        if mode == 'highest_rating':
            return ('highest_rating',)
        return SERP_RELEVANT_SORT_PHASES
    if mode == 'relevant':
        return SEARCHAPI_RELEVANT_SORT_PHASES
    if mode in SEARCHAPI_RELEVANT_SORT_PHASES + FALLBACK_SORT_PHASES:
        return (mode,)
    return SEARCHAPI_RELEVANT_SORT_PHASES


def _iter_star5_reviews(
    shop: dict,
    *,
    provider: str,
    sort_phases: tuple[str, ...],
    max_pages: int,
    delay: float,
):
    """Yield snapshot rows bintang 5 berisi teks."""
    pid = str(shop.get('place_id') or '').strip()
    url = str(shop.get('google_maps_url') or '').strip()
    did = extract_data_id_from_maps_uri(url)
    seen_sort: set[str] = set()
    to_snap = (
        serpapi_review_to_snapshot_row
        if provider == 'serpapi'
        else searchapi_review_to_snapshot_row
    )

    for sort_by in sort_phases:
        if sort_by in seen_sort:
            continue
        seen_sort.add(sort_by)
        if provider == 'serpapi':
            iterator = iter_serpapi_google_maps_reviews(
                data_id=did,
                place_id=pid if not did else None,
                max_pages=max_pages,
                max_reviews=None,
                sort_by=sort_by,
                request_delay_seconds=delay,
            )
        else:
            iterator = iter_google_maps_reviews(
                data_id=None,
                place_id=pid,
                max_pages=max_pages,
                max_reviews=None,
                sort_by=sort_by,
                request_delay_seconds=delay,
            )
        for row in iterator:
            snap = to_snap(row)
            if snap.get('rating') != 5 or not review_has_text(snap):
                continue
            yield snap


def topup_shop(
    shop: dict,
    *,
    provider: str,
    target: int,
    sort_phases: tuple[str, ...],
    delay: float,
    dry_run: bool,
) -> dict:
    pid = str(shop['place_id'])
    name = shop.get('name') or pid
    have = _count_star5(pid)
    need = max(0, target - have)
    if need == 0:
        return {'place_id': pid, 'name': name, 'skipped': True, 'have': have, 'need': 0}

    if dry_run:
        return {'place_id': pid, 'name': name, 'have': have, 'need': need}

    pages = min(
        40, resolve_max_pages_for_small_text_fetch(max(need, 10), max_pages_override=None) + 3
    )
    inserted = 0
    dup = 0
    scanned = 0
    seen: set[str] = set()

    try:
        for snap in _iter_star5_reviews(
            shop,
            provider=provider,
            sort_phases=sort_phases,
            max_pages=pages,
            delay=delay,
        ):
            scanned += 1
            if _count_star5(pid) >= target:
                break
            key = _review_dedupe_key(snap)
            if key in seen:
                continue
            seen.add(key)
            one = append_google_places_reviews(pid, [snap], min_rating=5, max_rating=5)
            inserted += int(one.get('inserted') or 0)
            dup += int(one.get('skipped_duplicate') or 0)
    except Exception as err:
        return {
            'place_id': pid,
            'name': name,
            'error': str(err)[:300],
            'inserted': inserted,
            'dup': dup,
            'after': _count_star5(pid),
        }

    after = _count_star5(pid)
    return {
        'place_id': pid,
        'name': name,
        'inserted': inserted,
        'dup': dup,
        'scanned': scanned,
        'after': after,
        'need_before': need,
    }


def _count_total(place_id: str) -> int:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute('SELECT COUNT(*)::int FROM reviews WHERE place_id = %s', (place_id,))
        row = cur.fetchone()
        return int(row[0] if row else 0)
    finally:
        conn.close()


def _fetch_pool(
    shop: dict, *, provider: str, sort_by: str, max_pages: int, delay: float
) -> list[dict]:
    """Ambil semua ulasan berteks (bintang 1-5) untuk satu sort; dipakai ulang untuk tiap bintang."""
    pid = str(shop.get('place_id') or '').strip()
    did = extract_data_id_from_maps_uri(str(shop.get('google_maps_url') or '').strip())
    if provider == 'serpapi':
        it = iter_serpapi_google_maps_reviews(
            data_id=did,
            place_id=pid if not did else None,
            max_pages=max_pages,
            max_reviews=None,
            sort_by=sort_by,
            request_delay_seconds=delay,
        )
        to_snap = serpapi_review_to_snapshot_row
    else:
        it = iter_google_maps_reviews(
            data_id=None,
            place_id=pid,
            max_pages=max_pages,
            max_reviews=None,
            sort_by=sort_by,
            request_delay_seconds=delay,
        )
        to_snap = searchapi_review_to_snapshot_row
    out = []
    for row in it:
        snap = to_snap(row)
        if snap.get('rating') in (1, 2, 3, 4, 5) and review_has_text(snap):
            out.append(snap)
    return out


CASCADE_SORTS = ('highest_rating', 'qualityScore', 'newest')


def topup_shop_cascade(
    shop: dict, *, provider: str, cap: int, min_star: int, max_pages: int, delay: float
) -> dict:
    """Isi ulasan berteks hingga MAKS ``cap`` total di DB (batas atas, bukan target wajib).

    Urutan: bintang 5 dulu, lalu 4, 3, ... hingga min_star. Berhenti jika cap tercapai
    atau jika sumber habis untuk bintang tsb (sort baru tak menambah apa pun) -> lanjut bintang berikutnya.
    """
    pid = str(shop['place_id'])
    name = shop.get('name') or pid
    before = _count_total(pid)
    pools: dict[str, list[dict]] = {}
    per_star = {s: 0 for s in range(1, 6)}
    dup = 0
    try:
        for star in range(5, min_star - 1, -1):
            for sort_by in CASCADE_SORTS:
                if _count_total(pid) >= cap:
                    break
                fresh = False
                if sort_by not in pools:
                    pools[sort_by] = _fetch_pool(
                        shop, provider=provider, sort_by=sort_by, max_pages=max_pages, delay=delay
                    )
                    fresh = True
                inserted_here = 0
                seen: set[str] = set()
                for snap in pools[sort_by]:
                    if snap['rating'] != star:
                        continue
                    if _count_total(pid) >= cap:
                        break
                    key = _review_dedupe_key(snap)
                    if key in seen:
                        continue
                    seen.add(key)
                    one = append_google_places_reviews(
                        pid, [snap], min_rating=star, max_rating=star
                    )
                    got = int(one.get('inserted') or 0)
                    per_star[star] += got
                    inserted_here += got
                    dup += int(one.get('skipped_duplicate') or 0)
                if fresh and inserted_here == 0:
                    break  # sort baru tak menambah bintang ini -> lanjut ke bintang di bawahnya
            if _count_total(pid) >= cap:
                break
    except Exception as err:
        return {
            'name': name,
            'error': str(err)[:300],
            'before': before,
            'after': _count_total(pid),
            'per_star': per_star,
        }
    after = _count_total(pid)
    return {
        'name': name,
        'before': before,
        'after': after,
        'per_star': per_star,
        'dup': dup,
        'api_sorts': list(pools),
        'stopped': 'cap' if after >= cap else 'sumber habis (tidak ada ulasan baru)',
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description='Top-up bintang 5 hingga target (tanpa hapus ulasan lain)'
    )
    parser.add_argument('--dry-run', action='store_true', help='Hanya hitung kekurangan')
    parser.add_argument('--run', action='store_true', help='Panggil API + insert')
    parser.add_argument(
        '--provider',
        choices=('serpapi', 'searchapi'),
        default='searchapi',
        help='Sumber ulasan (default searchapi; gunakan serpapi untuk qualityScore)',
    )
    parser.add_argument(
        '--target',
        type=int,
        default=20,
        help='Target jumlah bintang-5 berteks per toko (default 20, maks 100)',
    )
    parser.add_argument('--place-id', action='append', default=None)
    parser.add_argument('--all-shops', action='store_true', help='Semua coffee_shops di DB')
    parser.add_argument(
        '--sort',
        default='relevant',
        choices=['relevant', 'most_relevant', 'highest_rating', 'newest'],
        help='Urutan fetch (relevant = most relevant lalu cadangan)',
    )
    parser.add_argument('--delay', type=float, default=2.0)
    parser.add_argument(
        '--cap',
        type=int,
        default=None,
        help='Mode cascade: batas ATAS total ulasan DB per toko (5 -> 4 -> 3 -> 2 -> 1); boleh kurang jika sumber habis',
    )
    parser.add_argument(
        '--min-star', type=int, default=1, help='Bintang terendah untuk cascade (default 1)'
    )
    parser.add_argument(
        '--max-pages', type=int, default=10, help='Maks halaman API per sort (cascade)'
    )
    args = parser.parse_args()

    if args.place_id:
        shops = _load_shops_by_place_ids(args.place_id)
    elif args.all_shops:
        shops = _load_all_shops()
    else:
        print('Gunakan --all-shops atau --place-id', file=sys.stderr)
        return 1

    if not shops:
        print('Tidak ada toko.', file=sys.stderr)
        return 1

    if args.cap:
        cap = max(1, int(args.cap))
        min_star = max(1, min(5, int(args.min_star)))
        for shop in shops:
            print(
                f'  {shop.get("name")[:48]}: total DB={_count_total(str(shop["place_id"]))} / cap {cap}',
                flush=True,
            )
        if not args.run:
            print('Dry-run. Tambahkan --run untuk fetch (cascade).', flush=True)
            return 0
        for shop in shops:
            if _count_total(str(shop['place_id'])) >= cap:
                continue
            out = topup_shop_cascade(
                shop,
                provider=args.provider,
                cap=cap,
                min_star=min_star,
                max_pages=args.max_pages,
                delay=args.delay,
            )
            print(out, flush=True)
        return 0

    target = max(1, min(100, int(args.target)))
    sort_phases = _resolve_sort_phases(args.sort, provider=args.provider)
    needy = 0
    for shop in shops:
        have = _count_star5(str(shop['place_id']))
        need = max(0, target - have)
        if need > 0:
            needy += 1
        mark = 'FETCH' if need else 'ok'
        print(
            f'  [{mark}] {shop.get("name")[:48]}: bintang-5={have} butuh +{need}',
            flush=True,
        )

    print(
        f'\nToko: {len(shops)}, perlu top-up: {needy}, target={target}, '
        f'provider={args.provider}, sort={sort_phases}',
        flush=True,
    )

    if not args.run:
        if not args.dry_run:
            print('Dry-run. Tambahkan --run untuk fetch.', flush=True)
        return 0

    total_ins = 0
    for index, shop in enumerate(shops, 1):
        have = _count_star5(str(shop['place_id']))
        if have >= target:
            continue
        print(f'\n[{index}/{len(shops)}] {shop.get("name")} …', flush=True)
        out = topup_shop(
            shop,
            provider=args.provider,
            target=target,
            sort_phases=sort_phases,
            delay=args.delay,
            dry_run=False,
        )
        if out.get('error'):
            print(f'  ERROR: {out["error"]}', flush=True)
            continue
        if out.get('skipped'):
            continue
        total_ins += int(out.get('inserted') or 0)
        print(
            f'  scan={out.get("scanned")} insert={out.get("inserted")} dup={out.get("dup")} '
            f'→ bintang-5={out.get("after")}/{target}',
            flush=True,
        )

    print(f'\nSelesai. Total insert={total_ins}', flush=True)
    if total_ins:
        print(
            'Embedding ditunda (COFIND_DEFER_REVIEW_EMBEDDING). '
            'Jalankan: python scripts/ops/backfill_review_embeddings.py',
            flush=True,
        )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
