"""Klien SerpApi (engine=google_maps_reviews)."""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from typing import Any, Callable, Iterator

import requests

from searchapi_client import extract_data_id_from_maps_uri

SERPAPI_BASE_URL = 'https://serpapi.com/search.json'

SERP_SORT_MAP = {
    'newest': 'newestFirst',
    'lowest_rating': 'ratingLow',
    'highest_rating': 'ratingHigh',
    'qualityScore': 'qualityScore',
    'relevant': 'qualityScore',
    'most_relevant': 'qualityScore',
}


def resolve_serpapi_key() -> str:
    for env_name in ('SERPAPI_API_KEY', 'SERP_API_KEY'):
        key = (os.getenv(env_name) or '').strip()
        if key and not key.startswith('YOUR_'):
            return key
    raise RuntimeError('SERPAPI_API_KEY belum di-set di .env')


def _parse_iso_date_to_unix(iso_value: str | None) -> int | None:
    raw = (iso_value or '').strip()
    if not raw:
        return None
    try:
        if raw.endswith('Z'):
            raw = raw[:-1] + '+00:00'
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp())
    except ValueError:
        return None


def serpapi_google_maps_reviews_search(
    *,
    data_id: str | None = None,
    place_id: str | None = None,
    next_page_token: str | None = None,
    num: int = 20,
    sort_by: str = 'newestFirst',
    hl: str = 'id',
    api_key: str | None = None,
    timeout: float = 60.0,
) -> dict[str, Any]:
    key = api_key or resolve_serpapi_key()
    params: dict[str, Any] = {
        'engine': 'google_maps_reviews',
        'api_key': key,
        'num': max(1, min(int(num), 60)),
        'sort_by': SERP_SORT_MAP.get(sort_by, sort_by),
        'hl': hl,
    }
    did = (data_id or '').strip()
    pid = (place_id or '').strip()
    if did:
        params['data_id'] = did
    elif pid:
        params['place_id'] = pid
    elif not next_page_token:
        raise ValueError('data_id atau place_id wajib pada permintaan pertama')
    if next_page_token:
        params['next_page_token'] = next_page_token

    resp = requests.get(SERPAPI_BASE_URL, params=params, timeout=timeout)
    resp.raise_for_status()
    body = resp.json()
    if body.get('error'):
        raise RuntimeError(str(body.get('error'))[:400])
    return body


def iter_serpapi_google_maps_reviews(
    *,
    data_id: str | None = None,
    place_id: str | None = None,
    max_pages: int = 10,
    max_reviews: int | None = None,
    sort_by: str = 'newest',
    hl: str = 'id',
    request_delay_seconds: float = 1.0,
    api_key: str | None = None,
    on_first_page: Callable[[dict[str, Any]], None] | None = None,
) -> Iterator[dict[str, Any]]:
    token: str | None = None
    pages = 0
    count = 0
    sticky_data_id = (data_id or '').strip() or None
    sticky_place_id = (place_id or '').strip() or None

    while pages < max(1, int(max_pages)):
        body = serpapi_google_maps_reviews_search(
            data_id=sticky_data_id,
            place_id=sticky_place_id,
            next_page_token=token,
            sort_by=sort_by,
            hl=hl,
            api_key=api_key,
        )
        if pages == 0 and on_first_page is not None:
            on_first_page(body)
        for row in body.get('reviews') or []:
            if isinstance(row, dict):
                yield row
                count += 1
                if max_reviews is not None and count >= int(max_reviews):
                    return
        pagination = body.get('serpapi_pagination') or {}
        token = (pagination.get('next_page_token') or '').strip() or None
        pages += 1
        if not token:
            break
        if request_delay_seconds > 0:
            time.sleep(float(request_delay_seconds))


def serpapi_review_to_snapshot_row(review: dict[str, Any]) -> dict[str, Any]:
    user = review.get('user') if isinstance(review.get('user'), dict) else {}
    text = str(review.get('text') or review.get('snippet') or '').strip()
    if not text and isinstance(review.get('extracted_snippet'), dict):
        text = str(review['extracted_snippet'].get('original') or '').strip()
    rating = review.get('rating')
    try:
        rating_val = int(round(float(rating))) if rating is not None else None
    except (TypeError, ValueError):
        rating_val = None
    publish_time = _parse_iso_date_to_unix(review.get('iso_date'))
    return {
        'rating': rating_val,
        'text': text,
        'publish_time': publish_time,
        'relative_time': str(review.get('date') or '').strip() or None,
        'author_display_name': str(user.get('name') or '').strip() or None,
        'review_id': str(review.get('review_id') or '').strip() or None,
    }
