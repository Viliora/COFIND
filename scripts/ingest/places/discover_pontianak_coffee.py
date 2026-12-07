#!/usr/bin/env python
"""
Discovery coffee shop Pontianak via Places API → JSON staging (tanpa INSERT DB).

Usage:
  python scripts/ingest/places/discover_pontianak_coffee.py --dry-run
  python scripts/ingest/places/discover_pontianak_coffee.py --target 35 \\
    -o data/pontianak_coffee_new_staging.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Set

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
PLACES_DIR = Path(__file__).resolve().parent
if str(PLACES_DIR) not in sys.path:
    sys.path.insert(0, str(PLACES_DIR))

load_dotenv(ROOT / '.env')

from pontianak_selection import (  # noqa: E402
    DEFAULT_DISCOVERY_QUERIES,
    candidate_from_details,
    candidate_from_search_hit,
    is_operational,
    passes_coffee_filter,
    passes_location_filter,
    select_candidates,
)

from places_api_client import (  # noqa: E402
    GOOGLE_PLACE_ID_RE,
    LEGACY_DETAILS_FIELDS_FULL,
    LEGACY_DETAILS_FIELDS_SUMMARY,
    legacy_place_details,
    legacy_text_search_page,
    normalize_reviews_legacy,
    resolve_api_key,
)

DEFAULT_OUT = ROOT / 'data' / 'pontianak_coffee_new_staging.json'
DEFAULT_RAW = ROOT / 'data' / 'pontianak_coffee_discovery_raw.json'


def load_existing_place_ids() -> Set[str]:
    from db_backend import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor()
        rows = cur.execute('SELECT place_id FROM coffee_shops').fetchall()
        return {str(r[0] if not isinstance(r, dict) else r.get('place_id')) for r in rows}
    finally:
        conn.close()


def discover_search_hits(
    session: requests.Session,
    api_key: str,
    queries: tuple[str, ...],
    *,
    delay: float,
    max_pages: int,
    page_token_delay: float,
) -> List[dict[str, Any]]:
    seen: Set[str] = set()
    out: List[dict[str, Any]] = []
    for q in queries:
        print(f'[search] {q}', flush=True)
        token: str | None = None
        for page_num in range(max_pages):
            if token and page_token_delay > 0:
                time.sleep(page_token_delay)
            page = legacy_text_search_page(
                session,
                api_key,
                q,
                page_token=token,
            )
            if page.get('_error'):
                print(f'  WARN: {page.get("message")}', flush=True)
                break
            for hit in page.get('results') or []:
                cand = candidate_from_search_hit(hit)
                if not cand:
                    continue
                pid = cand['place_id']
                if pid in seen:
                    continue
                seen.add(pid)
                cand['discovery_query'] = q
                out.append(cand)
            token = page.get('next_page_token')
            if not token:
                break
        if delay > 0:
            time.sleep(delay)
    return out


def enrich_summary(
    session: requests.Session,
    api_key: str,
    candidates: List[dict[str, Any]],
    *,
    delay: float,
) -> List[dict[str, Any]]:
    enriched: List[dict[str, Any]] = []
    for i, cand in enumerate(candidates):
        if i > 0 and delay > 0:
            time.sleep(delay)
        pid = cand['place_id']
        if cand.get('total_reviews') is not None and cand.get('rating') is not None:
            enriched.append(cand)
            continue
        details = legacy_place_details(
            session,
            api_key,
            pid,
            fields=LEGACY_DETAILS_FIELDS_SUMMARY,
        )
        if details.get('_error'):
            enriched.append(cand)
            continue
        merged = dict(cand)
        merged.update(candidate_from_details(details))
        enriched.append(merged)
    return enriched


def build_staging_shop(details: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any]:
    reviews = normalize_reviews_legacy(details)
    reviews = reviews[:5]
    has_text = any(str(r.get('text') or '').strip() for r in reviews)
    place_id = str(meta.get('place_id') or details.get('place_id') or '')
    lat = meta.get('latitude')
    lng = meta.get('longitude')
    if lat is None or lng is None:
        try:
            lat = float((details.get('geometry') or {}).get('location', {}).get('lat'))
            lng = float((details.get('geometry') or {}).get('location', {}).get('lng'))
        except (TypeError, ValueError):
            lat, lng = None, None
    return {
        'place_id': place_id,
        'google_place_id': place_id,
        'name': meta.get('name') or details.get('name'),
        'address': meta.get('address') or details.get('formatted_address'),
        'latitude': lat,
        'longitude': lng,
        'rating': meta.get('rating') if meta.get('rating') is not None else details.get('rating'),
        'total_reviews': (
            meta.get('total_reviews')
            if meta.get('total_reviews') is not None
            else details.get('user_ratings_total')
        ),
        'google_maps_url': details.get('url') or meta.get('google_maps_url'),
        'business_status': meta.get('business_status') or details.get('business_status'),
        'price_level': meta.get('price_level')
        if meta.get('price_level') is not None
        else details.get('price_level'),
        'types': meta.get('types') or details.get('types') or [],
        'selection_tier': meta.get('selection_tier'),
        'selection_score': meta.get('selection_score'),
        'selection_notes': meta.get('selection_notes'),
        'already_in_db': False,
        'eligible_for_pipeline': has_text,
        'reviews_sort': 'most_relevant',
        'reviews_count_returned': len(reviews),
        'reviews': reviews,
        'error': None,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--target', type=int, default=35)
    parser.add_argument('--min-reviews', type=int, default=50)
    parser.add_argument('-o', '--output', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--raw-out', type=Path, default=DEFAULT_RAW)
    parser.add_argument('--max-brand', type=int, default=2)
    parser.add_argument('--delay', type=float, default=0.35)
    parser.add_argument('--page-token-delay', type=float, default=2.0)
    parser.add_argument('--max-pages', type=int, default=3)
    parser.add_argument('--dry-run', action='store_true', help='Discovery + selection saja')
    args = parser.parse_args()

    try:
        existing = load_existing_place_ids()
    except Exception as err:
        print(f'Gagal baca coffee_shops: {err}', file=sys.stderr)
        return 1

    api_key, key_source = resolve_api_key()
    session = requests.Session()
    queries = DEFAULT_DISCOVERY_QUERIES

    hits = discover_search_hits(
        session,
        api_key,
        queries,
        delay=args.delay,
        max_pages=args.max_pages,
        page_token_delay=args.page_token_delay,
    )
    print(f'Hit unik dari text search: {len(hits)}', flush=True)

    prefiltered = [
        h
        for h in hits
        if h['place_id'] not in existing
        and passes_location_filter(h)
        and passes_coffee_filter(h)
        and is_operational(h)
    ]
    print(f'Lolos filter lokasi/kopi: {len(prefiltered)}', flush=True)

    pool = enrich_summary(session, api_key, prefiltered, delay=args.delay)
    selected, near_miss, summary = select_candidates(
        pool,
        existing_place_ids=existing,
        target=args.target,
        max_per_brand=args.max_brand,
        min_reviews=args.min_reviews,
    )
    print(f'Ter pilih: {len(selected)} / {args.target}', flush=True)

    raw_payload = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'discovery_queries': list(queries),
        'existing_place_ids': sorted(existing),
        'pool': pool,
        'near_miss': near_miss,
        'selection_summary': summary,
    }
    args.raw_out.parent.mkdir(parents=True, exist_ok=True)
    args.raw_out.write_text(
        json.dumps(raw_payload, ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8',
    )
    print(f'Raw discovery: {args.raw_out}', flush=True)

    if args.dry_run:
        print(
            json.dumps(
                {'selection_summary': summary, 'selected_ids': [s['place_id'] for s in selected]},
                indent=2,
            )
        )
        return 0

    shops: List[dict[str, Any]] = []
    errors = 0
    for i, meta in enumerate(selected):
        if i > 0 and args.delay > 0:
            time.sleep(args.delay)
        pid = meta['place_id']
        if not GOOGLE_PLACE_ID_RE.match(pid):
            errors += 1
            continue
        details = legacy_place_details(
            session,
            api_key,
            pid,
            fields=LEGACY_DETAILS_FIELDS_FULL,
        )
        if details.get('_error'):
            shops.append(
                {
                    'place_id': pid,
                    'name': meta.get('name'),
                    'error': details.get('message'),
                    'selection_tier': meta.get('selection_tier'),
                    'already_in_db': False,
                }
            )
            errors += 1
            print(f'[WARN] {meta.get("name")}: {details.get("message")}', flush=True)
            continue
        row = build_staging_shop(details, meta)
        shops.append(row)
        print(
            f'[OK] {row.get("name")} tier={row.get("selection_tier")} '
            f'reviews={row.get("reviews_count_returned")}',
            flush=True,
        )

    payload = {
        'schema_version': 1,
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'api_mode': 'legacy',
        'api_key_env': key_source,
        'target_new_count': args.target,
        'existing_place_ids': sorted(existing),
        'discovery_queries': list(queries),
        'selection_summary': summary,
        'reviews_sort': 'most_relevant',
        'min_reviews': args.min_reviews,
        'note': (
            f'Staging toko baru (min {args.min_reviews} ulasan Google); '
            'migrasi DB via import_pontianak_staging.py on-demand.'
        ),
        'shop_count': len(shops),
        'error_count': errors,
        'shops': shops,
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    print(f'Staging: {args.output}', flush=True)
    return 0 if len(shops) >= min(args.target, summary.get('pool_size', 0)) or len(shops) > 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
