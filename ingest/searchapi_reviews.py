"""Ekspor ulasan Google via SearchApi → google_reviews_snapshot.json."""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from typing import Any

from core.db import dict_from_row, get_connection
from core.log import get_logger
from ingest.searchapi import (
    extract_data_id_from_maps_uri,
    iter_google_maps_reviews,
    searchapi_review_to_snapshot_row,
)
from ingest.star_sampling import (
    DEFAULT_MAX_REVIEWS_PER_SHOP,
    _review_dedupe_key,
    resolve_raw_pool_cap,
    review_has_text,
    sample_reviews_stratified_by_rating,
)

logger = get_logger(__name__)

# Estimasi ulasan per halaman SearchApi (untuk hitung max_pages otomatis).
_REVIEWS_PER_PAGE_ESTIMATE = max(
    1,
    int(os.getenv('COFIND_SEARCHAPI_REVIEWS_PER_PAGE_ESTIMATE', '10')),
)
_MAX_PAGES_CEILING = max(
    5,
    int(os.getenv('COFIND_SEARCHAPI_MAX_PAGES', '500')),
)
SORT_LOWEST_THEN_HIGHEST = 'lowest_then_highest'
SORT_STRATIFIED_STAR_SAMPLE = 'stratified_star_sample'
SORT_FETCH_ALL_WITH_TEXT = 'fetch_all_with_text'
DEFAULT_REVIEW_SORT = SORT_STRATIFIED_STAR_SAMPLE


def is_small_shop_full_text_fetch(shop: dict[str, Any]) -> bool:
    """Toko dengan total ulasan Google ≤ cap: ambil semua ulasan berisi teks (tanpa sampling bintang)."""
    db_total = shop_total_reviews_from_row(shop)
    if db_total is None:
        return False
    return db_total <= DEFAULT_MAX_REVIEWS_PER_SHOP


def shop_total_reviews_from_row(shop: dict[str, Any]) -> int | None:
    """Angka total ulasan Google dari baris coffee_shops (bukan jumlah di DB)."""
    raw = shop.get('total_reviews')
    if raw is None:
        return None
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return None
    return val if val > 0 else None


def resolve_shop_review_fetch_target(
    shop: dict[str, Any],
    *,
    max_reviews_override: int | None,
) -> int:
    """
    Batas jumlah ulasan yang diambil untuk satu toko (default 100).

    Tidak melebihi total_reviews metadata Google bila diketahui.
    """
    cap = (
        DEFAULT_MAX_REVIEWS_PER_SHOP
        if max_reviews_override is None
        else max(1, int(max_reviews_override))
    )
    db_total = shop_total_reviews_from_row(shop)
    if db_total is not None:
        return min(db_total, cap)
    return cap


def merge_reviews_low_then_high(
    lowest_first: list[dict[str, Any]],
    highest_next: list[dict[str, Any]],
    *,
    cap: int,
) -> list[dict[str, Any]]:
    """Gabung hasil dua fase sort; prioritas baris lowest, dedupe, potong cap."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for batch in (lowest_first, highest_next):
        for row in batch:
            key = _review_dedupe_key(row)
            if key in seen:
                continue
            seen.add(key)
            out.append(row)
            if len(out) >= cap:
                return out
    return out


def resolve_max_pages_for_small_text_fetch(
    review_target: int | None,
    *,
    max_pages_override: int | None,
) -> int:
    """Halaman ekstra karena rating tanpa teks dilewati."""
    if max_pages_override is not None:
        return max(1, min(int(max_pages_override), _MAX_PAGES_CEILING))
    if review_target is None or review_target <= 0:
        return min(30, _MAX_PAGES_CEILING)
    mult = max(2, int(os.getenv('COFIND_SMALL_SHOP_TEXT_PAGE_MULT', '3')))
    raw_need = int(review_target) * mult
    needed = (raw_need + _REVIEWS_PER_PAGE_ESTIMATE - 1) // _REVIEWS_PER_PAGE_ESTIMATE
    return max(1, min(needed + 2, _MAX_PAGES_CEILING))


def resolve_max_pages_for_target(
    review_target: int | None,
    *,
    max_pages_override: int | None,
) -> int:
    """Halaman API yang cukup untuk review_target; tetap di bawah _MAX_PAGES_CEILING."""
    if max_pages_override is not None:
        return max(1, min(int(max_pages_override), _MAX_PAGES_CEILING))
    if review_target is None or review_target <= 0:
        return _MAX_PAGES_CEILING
    needed = (int(review_target) + _REVIEWS_PER_PAGE_ESTIMATE - 1) // _REVIEWS_PER_PAGE_ESTIMATE
    return max(1, min(needed + 2, _MAX_PAGES_CEILING))


DEFAULT_OUTPUT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),  # root repo
    'data',
    'searchapi_reviews_snapshot.json',
)


def _load_shops(
    *,
    place_id: str | None = None,
    limit: int | None = None,
    shop_ids: list[int] | None = None,
    max_total_reviews: int | None = None,
) -> list[dict[str, Any]]:
    where_parts: list[str] = []
    params: list[Any] = []
    order = 'name ASC'

    if shop_ids:
        placeholders = ','.join(['%s'] * len(shop_ids))
        where_parts.append(f'id IN ({placeholders})')
        params.extend(int(i) for i in shop_ids)
        order = 'id ASC'
    elif place_id:
        where_parts.append('place_id = %s')
        params.append(place_id.strip())

    if max_total_reviews is not None:
        where_parts.append('COALESCE(total_reviews, 0) < %s')
        params.append(int(max_total_reviews))

    where_sql = f' WHERE {" AND ".join(where_parts)}' if where_parts else ''
    sql = f"""
        SELECT id, place_id, name, address, google_maps_url, total_reviews
        FROM coffee_shops{where_sql}
        ORDER BY {order}
    """
    if limit is not None and not shop_ids and not place_id:
        sql += ' LIMIT %s'
        params.append(int(limit))

    conn = get_connection()
    try:
        cur = conn.cursor()
        rows = cur.execute(sql, tuple(params)).fetchall()
        return [dict_from_row(cur, row) or {} for row in rows]
    finally:
        conn.close()


def plan_searchapi_fetch(
    shops: list[dict[str, Any]],
    *,
    max_reviews_override: int | None = None,
    max_pages_override: int | None = None,
) -> list[dict[str, Any]]:
    """Rencana per toko: data_id dari URL atau fallback place_id."""
    plans: list[dict[str, Any]] = []
    for shop in shops:
        pid = str(shop.get('place_id') or '').strip()
        url = str(shop.get('google_maps_url') or '').strip()
        data_id = extract_data_id_from_maps_uri(url)
        target = resolve_shop_review_fetch_target(shop, max_reviews_override=max_reviews_override)
        plans.append(
            {
                'shop_id': shop.get('id'),
                'place_id': pid,
                'name': shop.get('name'),
                'google_maps_url': url or None,
                'data_id': data_id,
                'query_via': 'data_id' if data_id else ('place_id' if pid else 'none'),
                'can_fetch': bool(data_id or pid),
                'db_total_reviews': shop.get('total_reviews'),
                'fetch_review_target': target,
                'fetch_max_pages': resolve_max_pages_for_target(
                    target,
                    max_pages_override=max_pages_override,
                ),
                'sort_by_default': DEFAULT_REVIEW_SORT,
            }
        )
    return plans


def _append_reviews_from_sort(
    *,
    reviews: list[dict[str, Any]],
    seen: set[str],
    use_place_id: bool,
    did: str | None,
    pid: str,
    max_pages: int,
    sort_by: str,
    cap: int,
    request_delay_seconds: float,
    place_result: dict[str, Any],
    capture_place: bool,
    require_text: bool = False,
) -> None:
    if len(reviews) >= cap:
        return

    def _on_first(body: dict[str, Any]) -> None:
        if not capture_place:
            return
        pr = body.get('place_result')
        if isinstance(pr, dict):
            place_result.update(pr)

    for row in iter_google_maps_reviews(
        data_id=None if use_place_id else did,
        place_id=pid if use_place_id or not did else None,
        max_pages=max_pages,
        max_reviews=None if require_text else cap - len(reviews),
        sort_by=sort_by,
        request_delay_seconds=request_delay_seconds,
        on_first_page=_on_first,
    ):
        snap = searchapi_review_to_snapshot_row(row)
        if require_text and not review_has_text(snap):
            continue
        key = _review_dedupe_key(snap)
        if key in seen:
            continue
        seen.add(key)
        reviews.append(snap)
        if len(reviews) >= cap:
            return


def fetch_shop_reviews_via_searchapi(
    shop: dict[str, Any],
    *,
    data_id: str | None = None,
    max_pages: int,
    max_reviews: int,
    sort_by: str,
    request_delay_seconds: float,
) -> dict[str, Any]:
    pid = str(shop.get('place_id') or '').strip()
    url = str(shop.get('google_maps_url') or '').strip()
    did = (data_id or extract_data_id_from_maps_uri(url) or '').strip() or None
    # ChIJ place_id lebih andal bila google_maps_url salah cabang/lokasi lain.
    use_place_id = pid.startswith('ChIJ')

    cap = max(1, int(max_reviews))
    reviews: list[dict[str, Any]] = []
    seen: set[str] = set()
    place_result: dict[str, Any] = {}
    error: str | None = None
    small_text_fetch = sort_by == SORT_FETCH_ALL_WITH_TEXT or is_small_shop_full_text_fetch(shop)
    stratified = sort_by == SORT_STRATIFIED_STAR_SAMPLE and not small_text_fetch
    if small_text_fetch:
        sort_phases = ['newest']
        raw_cap = cap
    elif stratified:
        # Fase ganda highest_rating untuk mengisi pool bintang 4–5.
        sort_phases = ['lowest_rating', 'highest_rating', 'newest', 'highest_rating']
        raw_cap = resolve_raw_pool_cap(cap)
    elif sort_by == SORT_LOWEST_THEN_HIGHEST:
        sort_phases = ['lowest_rating', 'highest_rating']
        raw_cap = cap
    else:
        sort_phases = [sort_by]
        raw_cap = cap

    star_sample_telemetry: dict[str, Any] | None = None

    try:
        for index, phase_sort in enumerate(sort_phases):
            _append_reviews_from_sort(
                reviews=reviews,
                seen=seen,
                use_place_id=use_place_id,
                did=did,
                pid=pid,
                max_pages=max_pages,
                sort_by=phase_sort,
                cap=raw_cap if not small_text_fetch else cap,
                request_delay_seconds=request_delay_seconds,
                place_result=place_result,
                capture_place=index == 0,
                require_text=small_text_fetch,
            )
            if not stratified and len(reviews) >= cap:
                break
        if stratified and reviews:
            reviews = [r for r in reviews if review_has_text(r)]
            reviews, star_sample_telemetry = sample_reviews_stratified_by_rating(
                reviews,
                cap=cap,
            )
        elif small_text_fetch and len(reviews) > cap:
            reviews = reviews[:cap]
    except Exception as err:
        error = str(err)[:400]
        logger.warning(
            'SearchApi gagal place=%s: %s', pid or did, error.split(' for url:')[0][:120]
        )

    expected = place_result.get('reviews')
    try:
        expected_int = int(expected) if expected is not None else None
    except (TypeError, ValueError):
        expected_int = None

    return {
        'db_place_id': pid,
        'db_name': shop.get('name'),
        'google_place_id': place_result.get('place_id') or pid,
        'google_data_id': place_result.get('data_id') or did,
        'google_rating': place_result.get('rating'),
        'google_user_rating_count': expected_int,
        'google_maps_uri': url or None,
        'matched_display_name': place_result.get('title') or shop.get('name'),
        'matched_formatted_address': place_result.get('address') or shop.get('address'),
        'reviews_count_returned': len(reviews),
        'reviews': reviews,
        'review_collection': {
            'status': 'partial' if expected_int and len(reviews) < expected_int else 'full',
            'method': 'searchapi_google_maps_reviews',
            'collected': len(reviews),
            'expected': expected_int,
            'reason': None if not error else 'api_error',
        },
        'error': error,
        'searchapi': {
            'sort_by': sort_by,
            'sort_phases': sort_phases,
            'max_pages': max_pages,
            'max_reviews_cap': cap,
            'raw_pool_cap': raw_cap if stratified else cap,
            'star_stratified_sample': star_sample_telemetry,
            'small_shop_text_only_fetch': small_text_fetch,
            'db_total_reviews': shop.get('total_reviews'),
        },
    }


def build_searchapi_snapshot(
    shops: list[dict[str, Any]],
    *,
    max_pages: int | None = None,
    max_reviews_per_shop: int | None = None,
    sort_by: str = DEFAULT_REVIEW_SORT,
    request_delay_seconds: float = 1.0,
) -> dict[str, Any]:
    shop_delay = max(0.0, float(os.getenv('COFIND_SEARCHAPI_SHOP_DELAY', '8')))
    shop_blocks: list[dict[str, Any]] = []
    errors = 0
    for index, shop in enumerate(shops):
        if index > 0 and shop_delay > 0:
            time.sleep(shop_delay)
        review_target = resolve_shop_review_fetch_target(
            shop,
            max_reviews_override=max_reviews_per_shop,
        )
        use_small = is_small_shop_full_text_fetch(shop)
        effective_sort = SORT_FETCH_ALL_WITH_TEXT if use_small else sort_by
        if use_small:
            raw_target = review_target
            pages = resolve_max_pages_for_small_text_fetch(
                review_target,
                max_pages_override=max_pages,
            )
        else:
            raw_target = (
                resolve_raw_pool_cap(review_target)
                if sort_by == SORT_STRATIFIED_STAR_SAMPLE
                else review_target
            )
            pages = resolve_max_pages_for_target(
                raw_target,
                max_pages_override=max_pages,
            )
        block = fetch_shop_reviews_via_searchapi(
            shop,
            max_pages=pages,
            max_reviews=review_target,
            sort_by=effective_sort,
            request_delay_seconds=request_delay_seconds,
        )
        if block.get('error'):
            errors += 1
        shop_blocks.append(block)
        logger.info(
            'SearchApi %s/%s %s: %s ulasan%s',
            index + 1,
            len(shops),
            shop.get('name'),
            block.get('reviews_count_returned'),
            ' ERROR' if block.get('error') else '',
        )

    return {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'source': 'searchapi.io/google_maps_reviews',
        'reviews_sort': sort_by,
        'note': (
            'Ulasan via SearchApi; default cap '
            f'{DEFAULT_MAX_REVIEWS_PER_SHOP}/toko, sampling per bintang ({SORT_STRATIFIED_STAR_SAMPLE}).'
        ),
        'shop_count': len(shop_blocks),
        'error_count': errors,
        'shops': shop_blocks,
    }
