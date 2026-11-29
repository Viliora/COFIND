"""Klien HTTP SearchApi.io (google_maps_reviews dan engine lain)."""

from __future__ import annotations

import os
import re
import time
from datetime import datetime, timezone
from typing import Any, Callable, Iterator, Optional

import requests

SEARCHAPI_BASE_URL = "https://www.searchapi.io/api/v1/search"

SEARCH_API_KEY_ENV_ORDER = (
    "SEARCH_API_KEY",
    "SEARCHAPI_API_KEY",
)

# Contoh: .../1s0x2e1d5940389df3e9:0x1d63e19c7dd55d71!8m2...
_DATA_ID_IN_URI_RE = re.compile(
    r"1s(0x[0-9a-f]+:0x[0-9a-f]+)",
    re.IGNORECASE,
)
_DATA_ID_BARE_RE = re.compile(
    r"(0x[0-9a-f]+:0x[0-9a-f]+)",
    re.IGNORECASE,
)


def resolve_searchapi_key() -> str:
    if (os.getenv("COFIND_SEARCHAPI_DISABLED") or "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    ):
        raise RuntimeError(
            "SearchApi dinonaktifkan (COFIND_SEARCHAPI_DISABLED). "
            "Hapus atau set 0 setelah kuota kredit tersedia."
        )
    for env_name in SEARCH_API_KEY_ENV_ORDER:
        key = (os.getenv(env_name) or "").strip()
        if key and not key.startswith("YOUR_"):
            return key
    raise RuntimeError(
        "SEARCH_API_KEY belum di-set di .env (lihat .env.example)."
    )


def extract_data_id_from_maps_uri(maps_uri: str | None) -> str | None:
    """Ambil data_id Google Maps dari URL (format 0x...:0x...)."""
    url = (maps_uri or "").strip()
    if not url:
        return None
    match = _DATA_ID_IN_URI_RE.search(url)
    if match:
        return match.group(1).lower()
    match = _DATA_ID_BARE_RE.search(url)
    if match:
        return match.group(1).lower()
    return None


def _parse_iso_date_to_unix(iso_value: str | None) -> int | None:
    raw = (iso_value or "").strip()
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp())
    except ValueError:
        return None


def google_maps_reviews_search(
    *,
    data_id: str | None = None,
    place_id: str | None = None,
    next_page_token: str | None = None,
    num: int = 20,
    sort_by: str = "newest",
    hl: str = "id",
    gl: str | None = "id",
    api_key: str | None = None,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """
    Satu halaman google_maps_reviews.
    Wajib salah satu: data_id atau place_id (kecuali halaman berikutnya hanya token).
    """
    key = api_key or resolve_searchapi_key()
    params: dict[str, Any] = {
        "engine": "google_maps_reviews",
        "api_key": key,
        "num": max(1, min(int(num), 20)),
        "sort_by": sort_by,
        "hl": hl,
    }
    if gl:
        params["gl"] = gl
    did = (data_id or "").strip()
    pid = (place_id or "").strip()
    if did:
        params["data_id"] = did
    elif pid:
        params["place_id"] = pid
    elif not next_page_token:
        raise ValueError("data_id atau place_id wajib pada permintaan pertama")
    if next_page_token:
        params["next_page_token"] = next_page_token

    max_429_retries = max(1, int(os.getenv("COFIND_SEARCHAPI_429_RETRIES", "8")))
    base_429_wait = max(1.0, float(os.getenv("COFIND_SEARCHAPI_429_WAIT", "20")))
    body: dict[str, Any] | None = None
    for attempt in range(max_429_retries):
        resp = requests.get(SEARCHAPI_BASE_URL, params=params, timeout=timeout)
        if resp.status_code == 429:
            time.sleep(min(180.0, base_429_wait * (1.5 ** attempt)))
            continue
        resp.raise_for_status()
        body = resp.json()
        break
    if body is None:
        raise RuntimeError(
            f"SearchApi 429 Too Many Requests setelah {max_429_retries} percobaan"
        )
    meta = body.get("search_metadata") or {}
    if str(meta.get("status") or "").lower() not in ("success", "cached"):
        raise RuntimeError(
            f"SearchApi status={meta.get('status')!r}: "
            f"{(body.get('error') or meta)}"[:300]
        )
    return body


def iter_google_maps_reviews(
    *,
    data_id: str | None = None,
    place_id: str | None = None,
    max_pages: int = 10,
    max_reviews: int | None = None,
    sort_by: str = "newest",
    hl: str = "id",
    gl: str | None = "id",
    request_delay_seconds: float = 1.0,
    api_key: str | None = None,
    on_first_page: Callable[[dict[str, Any]], None] | None = None,
) -> Iterator[dict[str, Any]]:
    """Iterator ulasan; callback opsional untuk isi place_result halaman pertama."""
    token: str | None = None
    pages = 0
    count = 0
    sticky_data_id = (data_id or "").strip() or None
    sticky_place_id = (place_id or "").strip() or None

    while pages < max(1, int(max_pages)):
        body = google_maps_reviews_search(
            data_id=sticky_data_id,
            place_id=sticky_place_id,
            next_page_token=token,
            sort_by=sort_by,
            hl=hl,
            gl=gl,
            api_key=api_key,
        )
        if pages == 0 and on_first_page is not None:
            on_first_page(body)
        for row in body.get("reviews") or []:
            if not isinstance(row, dict):
                continue
            yield row
            count += 1
            if max_reviews is not None and count >= int(max_reviews):
                return
        pagination = body.get("pagination") or {}
        token = (pagination.get("next_page_token") or "").strip() or None
        pages += 1
        if not token:
            break
        if request_delay_seconds > 0:
            time.sleep(float(request_delay_seconds))


def searchapi_review_to_snapshot_row(review: dict[str, Any]) -> dict[str, Any]:
    """Map satu baris SearchApi → format reviews[] di google_reviews_snapshot.json."""
    user = review.get("user") if isinstance(review.get("user"), dict) else {}
    text = str(review.get("text") or "").strip()
    rating = review.get("rating")
    try:
        rating_val = int(rating) if rating is not None else None
    except (TypeError, ValueError):
        rating_val = None
    publish_time = _parse_iso_date_to_unix(review.get("iso_date"))
    return {
        "rating": rating_val,
        "text": text,
        "publish_time": publish_time,
        "relative_time": str(review.get("date") or "").strip() or None,
        "author_display_name": str(user.get("name") or "").strip() or None,
        "review_id": str(review.get("review_id") or "").strip() or None,
    }