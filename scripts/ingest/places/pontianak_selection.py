"""Heuristik pemilihan kandidat coffee shop Pontianak untuk korpus penelitian."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Sequence, Set, Tuple

GOOGLE_PLACE_ID_RE = re.compile(r'^ChI[A-Za-z0-9_-]+$')

PONTIANAK_LAT_MIN = -0.08
PONTIANAK_LAT_MAX = 0.02
PONTIANAK_LNG_MIN = 109.28
PONTIANAK_LNG_MAX = 109.42

SPECIALTY_NAME_TOKENS = frozenset(
    {
        'coffee',
        'kopi',
        'cafe',
        'café',
        'roastery',
        'roaster',
        'brew',
        'espresso',
        'barista',
        'beans',
        'bean',
        'specialty',
        'spesialti',
        'third',
        'wave',
    }
)

COFFEE_TYPES = frozenset(
    {
        'cafe',
        'coffee_shop',
        'bakery',
        'restaurant',
        'food',
        'store',
    }
)

DEFAULT_DISCOVERY_QUERIES = (
    'coffee shop Pontianak',
    'specialty coffee Pontianak',
    'coffee roastery Pontianak',
    'café Pontianak Kalimantan Barat',
    'kopi Pontianak',
    'coffee shop Kota Pontianak',
    'café Pontianak Selatan',
    'coffee Pontianak Barat',
)


def brand_key(name: str) -> str:
    """Kunci brand kasar untuk cap cabang (mis. aming coffee)."""
    cleaned = re.sub(r"[^\w\s&'-]", ' ', (name or '').lower())
    tokens = [t for t in cleaned.split() if t]
    if not tokens:
        return ''
    if len(tokens) >= 2 and tokens[1] in ('coffee', 'kopi', 'cafe', 'café', 'eatery'):
        return f'{tokens[0]} {tokens[1]}'
    return tokens[0]


def is_specialty_name(name: str) -> bool:
    lower = (name or '').lower()
    return any(tok in lower for tok in SPECIALTY_NAME_TOKENS)


def in_pontianak_bbox(lat: float | None, lng: float | None) -> bool:
    if lat is None or lng is None:
        return False
    return (
        PONTIANAK_LAT_MIN <= lat <= PONTIANAK_LAT_MAX
        and PONTIANAK_LNG_MIN <= lng <= PONTIANAK_LNG_MAX
    )


def address_in_pontianak(address: str | None) -> bool:
    return 'pontianak' in (address or '').lower()


def candidate_from_search_hit(hit: dict[str, Any]) -> dict[str, Any] | None:
    pid = str(hit.get('place_id') or '').strip()
    if not GOOGLE_PLACE_ID_RE.match(pid):
        return None
    name = str(hit.get('name') or '').strip()
    if not name:
        return None
    geom = hit.get('geometry') or {}
    loc = geom.get('location') or {}
    try:
        lat = float(loc.get('lat'))
        lng = float(loc.get('lng'))
    except (TypeError, ValueError):
        lat, lng = None, None
    address = str(hit.get('formatted_address') or hit.get('vicinity') or '')
    types = list(hit.get('types') or [])
    return {
        'place_id': pid,
        'name': name,
        'address': address,
        'latitude': lat,
        'longitude': lng,
        'types': types,
        'rating': hit.get('rating'),
        'total_reviews': hit.get('user_ratings_total'),
        'business_status': hit.get('business_status'),
        'source': 'text_search',
    }


def candidate_from_details(details: dict[str, Any]) -> dict[str, Any]:
    pid = str(details.get('place_id') or '').strip()
    try:
        lat = float((details.get('geometry') or {}).get('location', {}).get('lat'))
        lng = float((details.get('geometry') or {}).get('location', {}).get('lng'))
    except (TypeError, ValueError):
        lat, lng = None, None
    return {
        'place_id': pid,
        'name': str(details.get('name') or '').strip(),
        'address': str(details.get('formatted_address') or ''),
        'latitude': lat,
        'longitude': lng,
        'types': list(details.get('types') or []),
        'rating': details.get('rating'),
        'total_reviews': details.get('user_ratings_total'),
        'business_status': details.get('business_status'),
        'price_level': details.get('price_level'),
        'google_maps_url': details.get('url'),
    }


def passes_location_filter(candidate: dict[str, Any]) -> bool:
    if address_in_pontianak(candidate.get('address')):
        return True
    return in_pontianak_bbox(candidate.get('latitude'), candidate.get('longitude'))


def passes_coffee_filter(candidate: dict[str, Any]) -> bool:
    types = {str(t).lower() for t in (candidate.get('types') or [])}
    if types & COFFEE_TYPES:
        return True
    return is_specialty_name(str(candidate.get('name') or ''))


def is_operational(candidate: dict[str, Any]) -> bool:
    status = (candidate.get('business_status') or 'OPERATIONAL').upper()
    return status == 'OPERATIONAL'


def tier_hidden_gem(candidate: dict[str, Any], *, min_reviews: int = 50) -> bool:
    """Rating tinggi, sudah cukup ulasan (bukan micro-review)."""
    try:
        rating = float(candidate.get('rating') or 0)
        reviews = int(candidate.get('total_reviews') or 0)
    except (TypeError, ValueError):
        return False
    return rating >= 4.9 and min_reviews <= reviews < 200


def tier_modern_specialty(candidate: dict[str, Any], *, min_reviews: int = 50) -> bool:
    try:
        rating = float(candidate.get('rating') or 0)
        reviews = int(candidate.get('total_reviews') or 0)
    except (TypeError, ValueError):
        return False
    if rating < 4.5 or reviews >= 400 or reviews < min_reviews:
        return False
    return is_specialty_name(str(candidate.get('name') or ''))


def tier_research_diverse(candidate: dict[str, Any], *, min_reviews: int = 50) -> bool:
    try:
        rating = float(candidate.get('rating') or 0)
        reviews = int(candidate.get('total_reviews') or 0)
    except (TypeError, ValueError):
        return False
    return rating >= 4.3 and reviews >= min_reviews


def meets_min_reviews(candidate: dict[str, Any], min_reviews: int) -> bool:
    try:
        return int(candidate.get('total_reviews') or 0) >= min_reviews
    except (TypeError, ValueError):
        return False


def selection_score(candidate: dict[str, Any], tier: str) -> float:
    try:
        rating = float(candidate.get('rating') or 0)
        reviews = int(candidate.get('total_reviews') or 0)
    except (TypeError, ValueError):
        rating, reviews = 0.0, 0
    specialty = 1.0 if is_specialty_name(str(candidate.get('name') or '')) else 0.0
    tier_bonus = {'hidden_gem': 3.0, 'modern_specialty': 2.0, 'research_diverse': 1.0}.get(tier, 0)
    return tier_bonus + rating + specialty * 0.5 - min(reviews, 500) / 500.0


def select_candidates(
    candidates: Sequence[dict[str, Any]],
    *,
    existing_place_ids: Set[str],
    target: int = 35,
    max_per_brand: int = 2,
    min_reviews: int = 50,
    quotas: Tuple[int, int, int] = (12, 13, 10),
) -> Tuple[List[dict[str, Any]], List[dict[str, Any]], dict[str, Any]]:
    """Return (selected, near_miss, summary)."""
    pool: Dict[str, dict[str, Any]] = {}
    for raw in candidates:
        pid = str(raw.get('place_id') or '')
        if not pid or pid in existing_place_ids:
            continue
        if not passes_location_filter(raw) or not passes_coffee_filter(raw):
            continue
        if not is_operational(raw):
            continue
        if not meets_min_reviews(raw, min_reviews):
            continue
        prev = pool.get(pid)
        if prev is None or (raw.get('total_reviews') or 0) > (prev.get('total_reviews') or 0):
            pool[pid] = dict(raw)

    all_list = list(pool.values())
    brand_counts: Dict[str, int] = {}

    def can_add_brand(name: str) -> bool:
        key = brand_key(name)
        if not key:
            return True
        return brand_counts.get(key, 0) < max_per_brand

    def mark_brand(name: str) -> None:
        key = brand_key(name)
        if key:
            brand_counts[key] = brand_counts.get(key, 0) + 1

    selected: List[dict[str, Any]] = []
    selected_ids: Set[str] = set()

    def pick_from(tier_name: str, predicate, quota: int) -> None:
        nonlocal selected
        tier_pool = [
            c
            for c in all_list
            if c['place_id'] not in selected_ids and predicate(c, min_reviews=min_reviews)
        ]
        tier_pool.sort(
            key=lambda c: selection_score(c, tier_name),
            reverse=True,
        )
        for cand in tier_pool:
            if sum(1 for s in selected if s.get('selection_tier') == tier_name) >= quota:
                break
            if len(selected) >= target:
                break
            if not can_add_brand(str(cand.get('name') or '')):
                continue
            entry = dict(cand)
            entry['selection_tier'] = tier_name
            entry['selection_score'] = round(selection_score(cand, tier_name), 4)
            entry['selection_notes'] = f'Auto {tier_name}'
            selected.append(entry)
            selected_ids.add(cand['place_id'])
            mark_brand(str(cand.get('name') or ''))

    q1, q2, q3 = quotas
    pick_from('hidden_gem', tier_hidden_gem, q1)
    pick_from('modern_specialty', tier_modern_specialty, q2)
    pick_from('research_diverse', tier_research_diverse, q3)

    if len(selected) < target:
        remainder = [c for c in all_list if c['place_id'] not in selected_ids]
        remainder.sort(
            key=lambda c: selection_score(c, 'research_diverse'),
            reverse=True,
        )
        for cand in remainder:
            if len(selected) >= target:
                break
            if not can_add_brand(str(cand.get('name') or '')):
                continue
            entry = dict(cand)
            entry['selection_tier'] = 'research_diverse'
            entry['selection_score'] = round(selection_score(cand, 'research_diverse'), 4)
            entry['selection_notes'] = 'Auto fill remainder'
            selected.append(entry)
            selected_ids.add(cand['place_id'])
            mark_brand(str(cand.get('name') or ''))

    near_miss = [c for c in all_list if c['place_id'] not in selected_ids][:50]
    summary = {
        'pool_size': len(all_list),
        'min_reviews': min_reviews,
        'selected_count': len(selected),
        'target': target,
        'shortfall': max(0, target - len(selected)),
        'by_tier': {
            'hidden_gem': sum(1 for s in selected if s.get('selection_tier') == 'hidden_gem'),
            'modern_specialty': sum(
                1 for s in selected if s.get('selection_tier') == 'modern_specialty'
            ),
            'research_diverse': sum(
                1 for s in selected if s.get('selection_tier') == 'research_diverse'
            ),
        },
        'brand_counts': dict(brand_counts),
    }
    return selected, near_miss, summary
