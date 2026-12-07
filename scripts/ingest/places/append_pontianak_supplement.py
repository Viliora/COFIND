#!/usr/bin/env python
"""
Tambah toko ke data/pontianak_coffee_new_staging.json (tanpa menghapus entri lama).

- Text Search (Places API New) + includedType cafe | coffee_shop
- Query: cafe kekinian / coffee shop / cafe modern Pontianak
- Prioritas nama: CW Coffee & Eatery, TOSS cafe, Weng Coffee, Lokale, tumbuh
- Tanpa min reviews; ulasan Legacy: reviews_sort=newest (bukan most_relevant)

Usage:
  python scripts/ingest/places/append_pontianak_supplement.py --fetch-target 35
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]
STAGING = ROOT / 'data' / 'pontianak_coffee_new_staging.json'

PLACES_DIR = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(PLACES_DIR) not in sys.path:
    sys.path.insert(0, str(PLACES_DIR))

load_dotenv(ROOT / '.env')

from discover_pontianak_coffee import build_staging_shop  # noqa: E402
from pontianak_selection import (  # noqa: E402
    address_in_pontianak,
    in_pontianak_bbox,
    is_operational,
)

from places_api_client import (  # noqa: E402
    GOOGLE_PLACE_ID_RE,
    LEGACY_DETAILS_FIELDS_FULL,
    iter_places_text_search_new,
    legacy_place_details,
    new_place_to_candidate,
    normalize_reviews_legacy,
    resolve_api_key,
)

SUPPLEMENT_QUERIES = (
    'cafe kekinian Pontianak',
    'coffee shop Pontianak',
    'cafe modern Pontianak',
)

INCLUDED_TYPES = ('cafe', 'coffee_shop')

PRIORITY_SEARCH_NAMES = (
    'CW Coffee & Eatery',
    'TOSS cafe',
    'Weng Coffee',
    'Lokale',
    'tumbuh',
)


def _priority_rank(display_name: str) -> int:
    n = (display_name or '').lower()
    if re.search(r'cw\s+coffee', n):
        return 0
    if 'toss' in n:
        return 1
    if re.search(r'weng\s+coffee', n) or n.startswith('weng '):
        return 2
    if 'lokale' in n:
        return 3
    if 'tumbuh' in n:
        return 4
    return 100


def load_skip_ids(staging_path: Path) -> Set[str]:
    skip: Set[str] = set()
    if staging_path.is_file():
        data = json.loads(staging_path.read_text(encoding='utf-8'))
        for shop in data.get('shops') or []:
            pid = str(shop.get('place_id') or shop.get('google_place_id') or '')
            if pid:
                skip.add(pid)
    try:
        from db_backend import get_connection

        conn = get_connection()
        try:
            rows = conn.execute('SELECT place_id FROM coffee_shops').fetchall()
            for row in rows:
                skip.add(str(row[0] if not isinstance(row, dict) else row.get('place_id')))
        finally:
            conn.close()
    except Exception:
        pass
    return skip


def passes_pontianak(candidate: dict[str, Any]) -> bool:
    if address_in_pontianak(candidate.get('address')):
        return True
    return in_pontianak_bbox(candidate.get('latitude'), candidate.get('longitude'))


def collect_candidates(
    session: requests.Session,
    api_key: str,
    *,
    delay: float,
    max_pages: int,
) -> Dict[str, dict[str, Any]]:
    pool: Dict[str, dict[str, Any]] = {}

    def add(cand: dict[str, Any] | None, *, query: str, included_type: str | None) -> None:
        if not cand:
            return
        pid = cand.get('place_id')
        if not pid:
            return
        entry = dict(cand)
        entry.setdefault('discovery_query', query)
        entry.setdefault('included_type', included_type)
        pool[pid] = entry

    for pname in PRIORITY_SEARCH_NAMES:
        q = f'{pname} Pontianak Kalimantan Barat'
        print(f'[priority-search] {q}', flush=True)
        for included in INCLUDED_TYPES:
            for place in iter_places_text_search_new(
                session,
                api_key,
                q,
                included_type=included,
                max_pages=2,
            ):
                add(new_place_to_candidate(place), query=q, included_type=included)
            if delay > 0:
                time.sleep(delay)

    for q in SUPPLEMENT_QUERIES:
        print(f'[search] {q}', flush=True)
        for included in INCLUDED_TYPES:
            for place in iter_places_text_search_new(
                session,
                api_key,
                q,
                included_type=included,
                max_pages=max_pages,
            ):
                add(new_place_to_candidate(place), query=q, included_type=included)
            if delay > 0:
                time.sleep(delay)

    return pool


def order_for_fetch(
    pool: Dict[str, dict[str, Any]],
    skip_ids: Set[str],
    *,
    max_per_brand: int = 2,
) -> List[dict[str, Any]]:
    rows = []
    for pid, cand in pool.items():
        if pid in skip_ids:
            continue
        if not passes_pontianak(cand):
            continue
        if not is_operational(cand):
            continue
        name = str(cand.get('name') or '')
        rows.append(
            {
                **cand,
                'priority_rank': _priority_rank(name),
            }
        )

    def sort_key(r: dict[str, Any]) -> tuple:
        return (r['priority_rank'], -(float(r.get('rating') or 0)))

    ordered: List[dict[str, Any]] = []
    used_ids: Set[str] = set()
    brand_counts: Dict[str, int] = {}

    def brand_key(name: str) -> str:
        n = name.lower()
        if re.search(r'cw\s+coffee', n):
            return 'cw'
        if 'toss' in n:
            return 'toss'
        if 'weng' in n:
            return 'weng'
        if 'lokale' in n:
            return 'lokale'
        if 'tumbuh' in n:
            return 'tumbuh'
        return n.split()[0] if n.split() else n

    for rank in range(5):
        tier = [r for r in rows if r['priority_rank'] == rank]
        tier.sort(key=sort_key)
        if tier:
            best = tier[0]
            ordered.append(best)
            used_ids.add(best['place_id'])

    for r in sorted(rows, key=sort_key):
        if r['place_id'] in used_ids:
            continue
        if r['priority_rank'] < 100:
            bk = brand_key(str(r.get('name') or ''))
            if brand_counts.get(bk, 0) >= max_per_brand:
                continue
            brand_counts[bk] = brand_counts.get(bk, 0) + 1
        ordered.append(r)
        used_ids.add(r['place_id'])

    return ordered


def fetch_and_build(
    session: requests.Session,
    api_key: str,
    meta: dict[str, Any],
    *,
    delay: float,
) -> dict[str, Any]:
    pid = meta['place_id']
    details = legacy_place_details(
        session,
        api_key,
        pid,
        fields=LEGACY_DETAILS_FIELDS_FULL,
        reviews_sort='newest',
    )
    if details.get('_error'):
        return {
            'place_id': pid,
            'name': meta.get('name'),
            'error': details.get('message'),
            'already_in_db': False,
        }
    tier = 'priority_named' if meta.get('priority_rank', 100) < 100 else 'supplement_discovery'
    notes = (
        f'Supplement batch; query={meta.get("discovery_query")}; type={meta.get("included_type")}'
    )
    if meta.get('priority_rank', 100) < 100:
        notes = f'Priority displayName match; {notes}'
    shop = build_staging_shop(
        details,
        {
            **meta,
            'selection_tier': tier,
            'selection_notes': notes,
        },
    )
    shop['reviews_sort'] = 'newest'
    shop['supplement_batch'] = True
    return shop


def merge_staging(
    staging_path: Path,
    new_shops: List[dict[str, Any]],
    *,
    batch_meta: dict[str, Any],
) -> None:
    if staging_path.is_file():
        data = json.loads(staging_path.read_text(encoding='utf-8'))
    else:
        data = {'schema_version': 1, 'shops': []}

    existing_ids = {str(s.get('place_id') or '') for s in (data.get('shops') or [])}
    appended = []
    for shop in new_shops:
        pid = str(shop.get('place_id') or '')
        if not pid or pid in existing_ids or shop.get('error'):
            continue
        existing_ids.add(pid)
        appended.append(shop)

    data.setdefault('shops', []).extend(appended)
    data['shop_count'] = len(data['shops'])
    data['last_supplement_at'] = datetime.now(timezone.utc).isoformat()
    batches = list(data.get('supplement_batches') or [])
    batches.append({**batch_meta, 'appended_count': len(appended)})
    data['supplement_batches'] = batches
    data['reviews_sort_supplement'] = 'newest'

    staging_path.parent.mkdir(parents=True, exist_ok=True)
    staging_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--fetch-target', type=int, default=35)
    parser.add_argument('--staging', type=Path, default=STAGING)
    parser.add_argument('--delay', type=float, default=0.35)
    parser.add_argument('--max-pages', type=int, default=3)
    args = parser.parse_args()

    skip = load_skip_ids(args.staging)
    print(f'Skip {len(skip)} place_id (staging + DB)', flush=True)

    api_key, key_source = resolve_api_key()
    session = requests.Session()
    pool = collect_candidates(
        session,
        api_key,
        delay=args.delay,
        max_pages=args.max_pages,
    )
    print(f'Kandidat unik dari search: {len(pool)}', flush=True)

    ordered = order_for_fetch(pool, skip)
    priority_pending = [r for r in ordered if r['priority_rank'] < 100]
    print(
        f'Siap fetch (prioritas dulu): {len(ordered)}, priority={len(priority_pending)}', flush=True
    )

    to_fetch = ordered[: args.fetch_target]
    fetched: List[dict[str, Any]] = []
    for i, meta in enumerate(to_fetch):
        if i > 0 and args.delay > 0:
            time.sleep(args.delay)
        print(f'[fetch] {meta.get("name")} (priority={meta.get("priority_rank")})', flush=True)
        fetched.append(fetch_and_build(session, api_key, meta, delay=args.delay))

    merge_staging(
        args.staging,
        fetched,
        batch_meta={
            'fetch_target': args.fetch_target,
            'api_key_env': key_source,
            'discovery_queries': list(SUPPLEMENT_QUERIES),
            'included_types': list(INCLUDED_TYPES),
            'priority_names': list(PRIORITY_SEARCH_NAMES),
            'min_reviews': None,
            'reviews_sort': 'newest',
            'fetched_attempted': len(fetched),
        },
    )

    data = json.loads(args.staging.read_text(encoding='utf-8'))
    print(
        f'Staging total: {data.get("shop_count")} toko (+{len([s for s in fetched if not s.get("error")])} attempt)',
        flush=True,
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
