"""
Discovery coffee shop modern via Places API (New) searchText — tanpa INSERT DB.

    python discover_modern_coffee_shops.py
    python discover_modern_coffee_shops.py --max-pages 2 -o data/pontianak_modern_coffee_discovery.json
    python discover_modern_coffee_shops.py --no-heuristics
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from typing import Any

import requests
from dotenv import load_dotenv

from coffee_shop_discovery_heuristics import evaluate_place
from places_api_client import (
    MODERN_DISCOVERY_FIELD_MASK,
    PONTIANAK_LOCATION_RESTRICTION,
    iter_places_search_text_body,
    resolve_api_key,
)

load_dotenv()

SEARCH_BODY_BASE: dict[str, Any] = {
    'languageCode': 'id',
    'regionCode': 'ID',
    'minRating': 4.3,
    'priceLevels': [
        'PRICE_LEVEL_MODERATE',
        'PRICE_LEVEL_EXPENSIVE',
    ],
    'rankPreference': 'RELEVANCE',
    'pageSize': 20,
    'locationRestriction': PONTIANAK_LOCATION_RESTRICTION,
}

DISCOVERY_QUERY_SPECS: list[dict[str, Any]] = [
    {
        'textQuery': (
            'modern aesthetic specialty coffee shop pastry roastery workspace in Pontianak'
        ),
        'includedType': 'coffee_shop',
        'strictTypeFiltering': False,
    },
    {
        'textQuery': 'modern specialty coffee aesthetic cafe in Pontianak',
        'includedType': 'cafe',
        'strictTypeFiltering': False,
    },
    {
        'textQuery': 'coffee shop Pontianak',
        'includedType': 'coffee_shop',
        'strictTypeFiltering': False,
    },
    {
        'textQuery': 'specialty coffee Pontianak',
        'includedType': 'cafe',
        'strictTypeFiltering': False,
    },
    {
        'textQuery': 'coffee roastery Pontianak',
        'includedType': 'coffee_shop',
        'strictTypeFiltering': False,
    },
    {
        'textQuery': 'café Pontianak Kalimantan Barat',
        'includedType': 'cafe',
        'strictTypeFiltering': False,
    },
]


def build_search_body(spec: dict[str, Any]) -> dict[str, Any]:
    body = dict(SEARCH_BODY_BASE)
    body.update(spec)
    body['locationRestriction'] = PONTIANAK_LOCATION_RESTRICTION
    return body


def place_id_from_new(place: dict[str, Any]) -> str:
    pid = str(place.get('id') or '').replace('places/', '').strip()
    return pid


def place_to_record(place: dict[str, Any], *, query: str) -> dict[str, Any]:
    display = place.get('displayName') or {}
    name = display.get('text') if isinstance(display, dict) else display
    loc = place.get('location') or {}
    try:
        lat = float(loc.get('latitude'))
        lng = float(loc.get('longitude'))
    except (TypeError, ValueError):
        lat, lng = None, None
    return {
        'place_id': place_id_from_new(place),
        'name': str(name or '').strip(),
        'address': str(place.get('formattedAddress') or ''),
        'latitude': lat,
        'longitude': lng,
        'types': list(place.get('types') or []),
        'primary_type': place.get('primaryType'),
        'rating': place.get('rating'),
        'total_reviews': place.get('userRatingCount'),
        'price_level': place.get('priceLevel'),
        'business_status': place.get('businessStatus'),
        'source': 'places_search_text_new',
        'discovery_query': query,
    }


def dedupe_by_place_id(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for row in records:
        pid = row.get('place_id') or ''
        if not pid or pid in seen:
            continue
        seen.add(pid)
        out.append(row)
    return out


def fetch_places_for_body(
    session: requests.Session,
    api_key: str,
    body: dict[str, Any],
    *,
    max_pages: int,
    sleep_seconds: float,
) -> tuple[list[tuple[dict[str, Any], str]], list[dict[str, Any]]]:
    text_query = str(body.get('textQuery') or '')
    raw: list[tuple[dict[str, Any], str]] = []
    page_errors: list[dict[str, Any]] = []

    for item in iter_places_search_text_body(
        session,
        api_key,
        body,
        field_mask=MODERN_DISCOVERY_FIELD_MASK,
        max_pages=max_pages,
    ):
        if item.get('_page_error'):
            page_errors.append({**item['_page_error'], 'textQuery': text_query})
            break
        raw.append((item, text_query))
        if sleep_seconds > 0:
            time.sleep(sleep_seconds)
    return raw, page_errors


def run_discovery(
    *,
    query_specs: list[dict[str, Any]],
    max_pages: int,
    use_heuristics: bool,
    sleep_seconds: float,
) -> dict[str, Any]:
    api_key, key_env = resolve_api_key()
    session = requests.Session()

    bodies = [build_search_body(spec) for spec in query_specs]
    raw_places: list[tuple[dict[str, Any], str]] = []
    page_errors: list[dict[str, Any]] = []

    for body in bodies:
        batch, errors = fetch_places_for_body(
            session,
            api_key,
            body,
            max_pages=max_pages,
            sleep_seconds=sleep_seconds,
        )
        raw_places.extend(batch)
        page_errors.extend(errors)
        if sleep_seconds > 0:
            time.sleep(sleep_seconds)

    seen_raw_ids: set[str] = set()
    unique_raw: list[tuple[dict[str, Any], str]] = []
    for place, query in raw_places:
        pid = place_id_from_new(place)
        if not pid or pid in seen_raw_ids:
            continue
        seen_raw_ids.add(pid)
        unique_raw.append((place, query))

    filtered_pool: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    for place, query in unique_raw:
        record = place_to_record(place, query=query)
        if not record['place_id']:
            continue
        if use_heuristics:
            verdict = evaluate_place(place)
            record['aesthetic_score'] = verdict['aesthetic_score']
            record['keyword_hits'] = verdict['keyword_hits']
            if not verdict['keep']:
                rejected.append(
                    {
                        **record,
                        'reject_reason': verdict['reject_reason'],
                    }
                )
                continue
        filtered_pool.append(record)

    filtered_pool = dedupe_by_place_id(filtered_pool)
    filtered_pool.sort(
        key=lambda r: (
            -(r.get('aesthetic_score') or 0),
            -(float(r.get('rating') or 0)),
            -(int(r.get('total_reviews') or 0)),
        )
    )

    return {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'api_key_env': key_env,
        'field_mask': MODERN_DISCOVERY_FIELD_MASK,
        'location_restriction': PONTIANAK_LOCATION_RESTRICTION,
        'discovery_queries': [b.get('textQuery') for b in bodies],
        'search_bodies': bodies,
        'page_errors': page_errors,
        'counts': {
            'raw_from_api': len(unique_raw),
            'kept_after_heuristics': len(filtered_pool),
            'rejected': len(rejected),
        },
        'pool': filtered_pool,
        'rejected': rejected,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description='Discovery coffee shop (no DB)')
    parser.add_argument(
        '-o',
        '--output',
        default='data/pontianak_modern_coffee_discovery.json',
        help='File JSON keluaran',
    )
    parser.add_argument('--max-pages', type=int, default=3)
    parser.add_argument(
        '--no-heuristics',
        action='store_true',
        help='Simpan semua hasil API tanpa filter nama/rating/keyword',
    )
    parser.add_argument(
        '--text-query',
        help='Satu query saja (abaikan daftar discovery default)',
    )
    parser.add_argument(
        '--sleep',
        type=float,
        default=0.0,
        help='Jeda detik antar halaman (rate limit)',
    )
    args = parser.parse_args()

    if args.text_query:
        specs = [
            {
                'textQuery': args.text_query.strip(),
                'includedType': 'coffee_shop',
                'strictTypeFiltering': False,
            }
        ]
    else:
        specs = list(DISCOVERY_QUERY_SPECS)

    payload = run_discovery(
        query_specs=specs,
        max_pages=max(1, args.max_pages),
        use_heuristics=not args.no_heuristics,
        sleep_seconds=max(0.0, args.sleep),
    )

    if payload['page_errors'] and not payload['pool']:
        print(payload['page_errors'][0].get('message', 'API error'), file=sys.stderr)
        return 1

    out_path = args.output
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    c = payload['counts']
    print(
        f'Selesai. raw={c["raw_from_api"]} kept={c["kept_after_heuristics"]} '
        f'rejected={c["rejected"]} -> {out_path}'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
