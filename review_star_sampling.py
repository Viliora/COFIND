"""Sampling ulasan per bintang (SearchApi fetch + trim DB)."""

from __future__ import annotations

import os
from typing import Any

DEFAULT_MAX_REVIEWS_PER_SHOP = max(
    1,
    int(os.getenv('COFIND_SEARCHAPI_MAX_REVIEWS_PER_SHOP', '100')),
)


def per_star_take_count(n: int, star: int | None = None) -> int:
    """
    Kuota ambil per bintang (pool size ``n``).

    Tidak ada batas per bucket; batas hanya total ``cap`` per toko. Prioritas
    pengisian bintang 5 → 1 diatur di ``sample_reviews_stratified_by_rating``.
    """
    return max(0, int(n))


def review_has_text(row: dict[str, Any]) -> bool:
    text = str(row.get('text') or row.get('review_text') or '').strip()
    return len(text) > 0


def _review_star(row: dict[str, Any]) -> int | None:
    rating = row.get('rating')
    try:
        star = int(round(float(rating)))
    except (TypeError, ValueError):
        return None
    if 1 <= star <= 5:
        return star
    return None


def _review_dedupe_key(row: dict[str, Any]) -> str:
    if row.get('id') is not None:
        return f'db:{row["id"]}'
    rid = str(row.get('review_id') or '').strip()
    if rid:
        return f'id:{rid}'
    text = str(row.get('text') or row.get('review_text') or '').strip()[:120]
    author = str(row.get('author_display_name') or '')
    pt = row.get('publish_time') or row.get('external_publish_time')
    return f'fb:{author}|{pt}|{text}'


def _sort_key_prefer_text(row: dict[str, Any]) -> tuple:
    text = str(row.get('text') or row.get('review_text') or '').strip()
    has_text = 1 if text else 0
    try:
        pt = int(row.get('publish_time') or row.get('external_publish_time') or 0)
    except (TypeError, ValueError):
        pt = 0
    stable = str(row.get('id') or row.get('review_id') or '')
    return (-has_text, -len(text), -pt, stable)


def sort_reviews_prefer_text(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ulasan berisi teks di depan; rating kosong hanya jika slot masih perlu."""
    return sorted(list(rows or []), key=_sort_key_prefer_text)


def sample_reviews_stratified_by_rating(
    reviews: list[dict[str, Any]],
    *,
    cap: int,
    fill_to_cap: bool = True,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """
    Susun hingga ``cap`` ulasan (default 100). Tanpa kuota per bintang: bintang 5
    diisi dulu, lalu 4, 3, 2, 1 sampai total mencapai ``cap``.
    """
    cap = max(1, int(cap))
    buckets: dict[int, list[dict[str, Any]]] = {s: [] for s in range(1, 6)}
    for row in reviews:
        star = _review_star(row)
        if star is None:
            continue
        buckets[star].append(row)

    for star in buckets:
        buckets[star] = sort_reviews_prefer_text(buckets[star])

    telemetry: dict[str, Any] = {
        'per_star_pool': {str(s): len(buckets[s]) for s in range(1, 6)},
        'per_star_selected': {str(s): 0 for s in range(1, 6)},
    }
    out: list[dict[str, Any]] = []
    seen: set[str] = set()

    for star in range(5, 0, -1):
        pool = buckets[star]
        n = len(pool)
        telemetry['per_star_pool'][str(star)] = n
        want = min(per_star_take_count(n, star), max(0, cap - len(out)))
        taken = 0
        for row in pool:
            if len(out) >= cap:
                break
            key = _review_dedupe_key(row)
            if key in seen:
                continue
            seen.add(key)
            out.append(row)
            taken += 1
            if taken >= want:
                break
        telemetry['per_star_selected'][str(star)] = taken
        if len(out) >= cap:
            break

    if fill_to_cap and len(out) < cap:
        deficits: dict[int, int] = {}
        selected_by_star = {s: 0 for s in range(1, 6)}
        for row in out:
            st = _review_star(row)
            if st is not None:
                selected_by_star[st] += 1
        for star in range(1, 6):
            pool_n = len(buckets[star])
            target = per_star_take_count(pool_n, star)
            deficits[star] = max(0, target - selected_by_star[star])
        for star in range(5, 0, -1):
            if deficits[star] <= 0:
                continue
            taken_extra = 0
            for row in buckets[star]:
                if len(out) >= cap or taken_extra >= deficits[star]:
                    break
                key = _review_dedupe_key(row)
                if key in seen:
                    continue
                seen.add(key)
                out.append(row)
                taken_extra += 1

    telemetry['final_count'] = len(out)
    telemetry['cap'] = cap
    return out, telemetry


def resolve_raw_pool_cap(final_cap: int) -> int:
    """Banyaknya ulasan mentah dikumpulkan SearchApi sebelum sampling per bintang."""
    mult = max(2, int(os.getenv('COFIND_SEARCHAPI_RAW_POOL_MULT', '6')))
    ceiling = max(final_cap, int(os.getenv('COFIND_SEARCHAPI_RAW_POOL_MAX', '600')))
    return min(ceiling, max(final_cap, int(final_cap) * mult))


def select_review_ids_to_keep(
    db_rows: list[dict[str, Any]],
    *,
    cap: int | None = None,
) -> tuple[set[int], dict[str, Any]]:
    """Baris DB → id yang tetap disimpan setelah sampling."""
    cap_val = DEFAULT_MAX_REVIEWS_PER_SHOP if cap is None else max(1, int(cap))
    rows = [
        {
            'id': row['id'],
            'rating': row.get('rating'),
            'text': row.get('review_text') or '',
            'review_text': row.get('review_text') or '',
            'author_display_name': row.get('author_display_name'),
            'external_publish_time': row.get('external_publish_time'),
            'publish_time': row.get('external_publish_time'),
        }
        for row in (db_rows or [])
        if row.get('id') is not None
    ]
    kept, telem = sample_reviews_stratified_by_rating(rows, cap=cap_val, fill_to_cap=False)
    ids = {int(r['id']) for r in kept if r.get('id') is not None}
    telem['kept_with_text'] = sum(1 for r in kept if review_has_text(r))
    telem['kept_total'] = len(kept)
    return ids, telem
