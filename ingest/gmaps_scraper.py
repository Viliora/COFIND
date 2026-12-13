"""
Jembatan antara gosom/google-maps-scraper dan pipeline Cofind (snapshot + DB).

Input: baris URL Maps + #!#<coffee_shops.place_id>
Output: format google_reviews_snapshot.json + pembaruan metadata opsional.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Iterator

from core.db import dict_from_row, get_connection
from ingest.places_api import build_search_query

# Pusat Pontianak — membatasi hasil pencarian teks scraper
DEFAULT_SCRAPER_GEO = '-0.026330,109.342503'

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # root repo
DEFAULT_INPUT_PATH = os.path.join(_REPO_ROOT, 'data', 'gmaps_scraper_input.txt')
DEFAULT_RESULTS_PATH = os.path.join(_REPO_ROOT, 'data', 'gmaps_scraper_results.jsonl')
DEFAULT_SCRAPER_EXE = os.path.join(
    _REPO_ROOT, 'tools', 'google_maps_scraper-1.19.0-windows-amd64.exe'
)
SCRAPER_RELEASE_URL = (
    'https://github.com/gosom/google-maps-scraper/releases/download/'
    'v1.19.0/google_maps_scraper-1.19.0-windows-amd64.exe'
)


def place_id_maps_url(place_id: str) -> str:
    pid = (place_id or '').strip()
    return f'https://www.google.com/maps/place/?q=place_id:{pid}'


def resolve_scrape_query(
    place_id: str,
    name: str | None,
    address: str | None,
    google_maps_url: str | None,
) -> str:
    """
    Query teks + koordinat (-geo) lebih stabil di Windows daripada URL place_id saja.
    Fallback: URL place_id canonical.
    """
    q = build_search_query(str(name or ''), str(address or ''))
    if q:
        if 'pontianak' not in q.lower():
            q = f'{q}, Pontianak'
        return q
    url = (google_maps_url or '').strip()
    if url:
        return url
    return place_id_maps_url(place_id)


def export_scraper_input(
    output_path: str | None = None,
    *,
    place_id: str | None = None,
    limit: int | None = None,
    shop_ids: list[int] | None = None,
) -> dict[str, Any]:
    path = output_path or DEFAULT_INPUT_PATH
    sql = """
        SELECT id, place_id, name, address, google_maps_url
        FROM coffee_shops
        ORDER BY name ASC
    """
    params: list[Any] = []
    if shop_ids:
        placeholders = ','.join(['%s'] * len(shop_ids))
        sql = f"""
            SELECT id, place_id, name, address, google_maps_url
            FROM coffee_shops
            WHERE id IN ({placeholders})
            ORDER BY id ASC
        """
        params.extend(int(i) for i in shop_ids)
    elif place_id:
        sql = """
            SELECT id, place_id, name, address, google_maps_url
            FROM coffee_shops
            WHERE place_id = %s
        """
        params.append(place_id.strip())
    elif limit is not None:
        sql += ' LIMIT %s'
        params.append(int(limit))

    conn = get_connection()
    try:
        cur = conn.cursor()
        rows = cur.execute(sql, tuple(params)).fetchall()
        shops = [dict_from_row(cur, row) or {} for row in rows]
    finally:
        conn.close()

    lines: list[str] = []
    for shop in shops:
        pid = str(shop.get('place_id') or '').strip()
        if not pid:
            continue
        query = resolve_scrape_query(
            pid,
            shop.get('name'),
            shop.get('address'),
            shop.get('google_maps_url'),
        )
        lines.append(f'{query} #!#{pid}')

    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write('\n'.join(lines))
        if lines:
            handle.write('\n')

    return {
        'input_path': path,
        'shop_count': len(lines),
        'shops': [
            {
                'id': s.get('id'),
                'place_id': s.get('place_id'),
                'name': s.get('name'),
            }
            for s in shops
            if s.get('place_id')
        ],
    }


def iter_gmaps_result_objects(path: str) -> Iterator[dict[str, Any]]:
    """Baca hasil scraper: JSON array atau JSONL."""
    with open(path, 'r', encoding='utf-8') as handle:
        raw = handle.read().strip()
    if not raw:
        return
    if raw.startswith('['):
        payload = json.loads(raw)
        if isinstance(payload, list):
            for item in payload:
                if isinstance(item, dict):
                    yield item
        return
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            yield obj


def _publish_seconds_from_review(rev: dict[str, Any]) -> int | None:
    micros = rev.get('posted_at_unix_micros')
    if micros is not None:
        try:
            return int(int(micros) / 1_000_000)
        except (TypeError, ValueError, OverflowError):
            pass
    published = rev.get('published_at')
    if isinstance(published, str) and published.strip():
        try:
            dt = datetime.fromisoformat(published.replace('Z', '+00:00'))
            return int(dt.timestamp())
        except ValueError:
            pass
    return None


def normalize_gmaps_review(rev: dict[str, Any]) -> dict[str, Any]:
    text = (
        rev.get('text_original')
        or rev.get('Description')
        or rev.get('description')
        or rev.get('text_translated')
        or ''
    )
    if not isinstance(text, str):
        text = str(text or '')
    text = text.strip()
    rating = rev.get('rating_float')
    if rating is None:
        rating = rev.get('Rating')
    if rating is None:
        rating = rev.get('rating')
    try:
        rating_out = int(float(rating)) if rating is not None else None
    except (TypeError, ValueError):
        rating_out = None
    author = rev.get('Name') or rev.get('name') or 'Google User'
    return {
        'rating': rating_out,
        'text': text,
        'publish_time': _publish_seconds_from_review(rev),
        'relative_time': (rev.get('When') or rev.get('when') or '').strip() or None,
        'author_display_name': str(author).strip() or 'Google User',
        'review_id': rev.get('review_id'),
    }


def collect_reviews_from_entry(entry: dict[str, Any]) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    order: list[str] = []

    def add_raw(raw: dict[str, Any]) -> None:
        norm = normalize_gmaps_review(raw)
        rid = str(norm.get('review_id') or '').strip()
        key = (
            rid
            or f'{norm.get("author_display_name")}|{norm.get("publish_time")}|{hash(norm.get("text") or "")}'
        )
        if key in merged:
            return
        merged[key] = norm
        order.append(key)

    for block in ('user_reviews', 'user_reviews_extended'):
        items = entry.get(block) or []
        if not isinstance(items, list):
            continue
        for raw in items:
            if isinstance(raw, dict):
                add_raw(raw)

    return [merged[k] for k in order]


def entry_db_place_id(entry: dict[str, Any]) -> str:
    custom = str(entry.get('input_id') or '').strip()
    if custom:
        return custom
    return str(entry.get('place_id') or '').strip()


def entry_to_snapshot_shop(
    entry: dict[str, Any],
    *,
    db_place_id: str | None = None,
) -> dict[str, Any]:
    pid = (db_place_id or entry_db_place_id(entry)).strip()
    google_pid = str(entry.get('place_id') or '').strip()
    reviews = collect_reviews_from_entry(entry)
    return {
        'db_place_id': pid,
        'db_name': entry.get('title'),
        'google_place_id': google_pid or pid,
        'google_rating': entry.get('review_rating'),
        'google_user_rating_count': entry.get('review_count'),
        'google_maps_uri': entry.get('link'),
        'matched_display_name': entry.get('title'),
        'matched_formatted_address': entry.get('address'),
        'reviews_count_returned': len(reviews),
        'reviews': reviews,
        'review_collection': entry.get('review_collection'),
        'error': None,
        'scraper': {
            'phone': entry.get('phone'),
            'website': entry.get('web_site'),
            'latitude': entry.get('latitude'),
            'longitude': entry.get('longtitude') or entry.get('longitude'),
            'status': entry.get('status'),
            'categories': entry.get('categories'),
            'open_hours': entry.get('open_hours'),
        },
    }


def convert_results_to_snapshot(
    results_path: str,
    output_path: str,
    *,
    place_id_index: dict[str, str] | None = None,
) -> dict[str, Any]:
    """place_id_index: input_id → db place_id jika scraper mengembalikan ID berbeda."""
    by_place: dict[str, dict[str, Any]] = {}
    errors = 0
    index = place_id_index or {}

    for entry in iter_gmaps_result_objects(results_path):
        if not entry:
            continue
        db_pid = index.get(entry_db_place_id(entry), entry_db_place_id(entry))
        if not db_pid:
            errors += 1
            continue
        shop = entry_to_snapshot_shop(entry, db_place_id=db_pid)
        if entry.get('error') or entry.get('status') == 'failed':
            shop['error'] = entry.get('error') or 'scrape_failed'
            errors += 1
        prev = by_place.get(db_pid)
        if prev is None or shop.get('reviews_count_returned', 0) >= prev.get(
            'reviews_count_returned', 0
        ):
            by_place[db_pid] = shop

    shops = list(by_place.values())

    payload = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'source': 'gosom/google-maps-scraper',
        'reviews_sort': 'scraper_extra_reviews',
        'note': (
            'Ulasan dari google-maps-scraper (-extra-reviews). '
            'Google bisa membatasi jumlah ulasan anonim.'
        ),
        'shop_count': len(shops),
        'error_count': errors,
        'shops': shops,
    }
    parent = os.path.dirname(output_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)

    return {
        'output_path': output_path,
        'shop_count': len(shops),
        'error_count': errors,
    }


def apply_scraped_metadata_from_results(
    results_path: str,
    *,
    conn=None,
) -> dict[str, Any]:
    """Perbarui kolom coffee_shops dari hasil scraper (phone, website, koordinat, dll.)."""
    summary = {'updated': 0, 'skipped': 0, 'errors': []}
    own_conn = conn is None
    if own_conn:
        conn = get_connection()
    cur = conn.cursor()

    for entry in iter_gmaps_result_objects(results_path):
        place_id = entry_db_place_id(entry)
        if not place_id:
            summary['skipped'] += 1
            continue
        cur.execute('SELECT id FROM coffee_shops WHERE place_id = %s', (place_id,))
        if not cur.fetchone():
            summary['skipped'] += 1
            continue

        lat = entry.get('latitude')
        lng = entry.get('longtitude') or entry.get('longitude')
        try:
            lat_f = float(lat) if lat is not None else None
        except (TypeError, ValueError):
            lat_f = None
        try:
            lng_f = float(lng) if lng is not None else None
        except (TypeError, ValueError):
            lng_f = None

        address = (entry.get('address') or '').strip() or None
        phone = (entry.get('phone') or '').strip() or None
        website = (entry.get('web_site') or '').strip() or None
        maps_url = (entry.get('link') or '').strip() or place_id_maps_url(place_id)
        rating = entry.get('review_rating')
        total = entry.get('review_count')
        status = (entry.get('status') or '').strip() or None

        try:
            cur.execute(
                """
                UPDATE coffee_shops
                SET rating = COALESCE(%s, rating),
                    total_reviews = COALESCE(%s, total_reviews),
                    phone = COALESCE(%s, phone),
                    website = COALESCE(%s, website),
                    google_maps_url = COALESCE(%s, google_maps_url),
                    address = COALESCE(%s, address),
                    latitude = COALESCE(%s, latitude),
                    longitude = COALESCE(%s, longitude),
                    business_status = COALESCE(%s, business_status),
                    updated_at = NOW()
                WHERE place_id = %s
                """,
                (
                    float(rating) if rating is not None else None,
                    int(total) if total is not None else None,
                    phone,
                    website,
                    maps_url,
                    address,
                    lat_f,
                    lng_f,
                    status,
                    place_id,
                ),
            )
            if cur.rowcount:
                summary['updated'] += 1
        except Exception as exc:
            summary['errors'].append(f'{place_id}: {exc}')

    conn.commit()
    if own_conn:
        conn.close()
    return summary
