"""Heuristic filter for modern coffee shop discovery (no DB)."""

from __future__ import annotations

import re
from typing import Any

NAME_BLACKLIST_PATTERNS = [
    re.compile(r'\bwarkop\b', re.I),
    re.compile(r'\bwarung\s+kopi\b', re.I),
    re.compile(r'\bkopitiam\b', re.I),
    re.compile(r'\bangkringan\b', re.I),
    re.compile(r'\bkedai\s+kopi\s+tradisional\b', re.I),
]

SCORE_KEYWORDS = [
    'estetik',
    'aesthetic',
    'modern',
    'minimalis',
    'interior',
    'wfc',
    'work from cafe',
    'pastry',
    'croissant',
    'manual brew',
    'v60',
    'specialty',
    'luas',
    'instagramable',
    'instagrammable',
    'ambience',
    'ambiance',
]

DEFAULT_MIN_RATING = 4.3
DEFAULT_MIN_USER_RATINGS = 20

ACCEPTABLE_PRICE_LEVELS = frozenset(
    {
        'PRICE_LEVEL_MODERATE',
        'PRICE_LEVEL_EXPENSIVE',
        'PRICE_LEVEL_VERY_EXPENSIVE',
        # Legacy numeric (Places Details)
        '2',
        '3',
        '4',
    }
)


def _display_name(place: dict[str, Any]) -> str:
    display = place.get('displayName') or {}
    if isinstance(display, dict):
        return str(display.get('text') or '')
    return str(display or '')


def _editorial_text(place: dict[str, Any]) -> str:
    summary = place.get('editorialSummary') or {}
    if isinstance(summary, dict):
        return str(summary.get('text') or '')
    return str(summary or '')


def _review_texts(place: dict[str, Any], limit: int = 5) -> list[str]:
    texts: list[str] = []
    for rev in (place.get('reviews') or [])[:limit]:
        text_obj = rev.get('text') or rev.get('originalText') or {}
        if isinstance(text_obj, dict):
            t = text_obj.get('text')
        else:
            t = text_obj
        if t:
            texts.append(str(t))
    return texts


def name_blacklisted(name: str) -> bool:
    normalized = (name or '').strip()
    if not normalized:
        return False
    return any(p.search(normalized) for p in NAME_BLACKLIST_PATTERNS)


def keyword_hits(text: str) -> list[str]:
    blob = (text or '').lower()
    if not blob:
        return []
    return [kw for kw in SCORE_KEYWORDS if kw in blob]


def score_modern_signals(place: dict[str, Any]) -> tuple[int, list[str]]:
    hits: list[str] = []
    editorial = _editorial_text(place)
    hits.extend(keyword_hits(editorial))
    for rt in _review_texts(place):
        hits.extend(keyword_hits(rt))
    unique = sorted(set(hits))
    return len(unique), unique


def passes_rating_gate(
    place: dict[str, Any],
    *,
    min_rating: float = DEFAULT_MIN_RATING,
    min_user_ratings: int = DEFAULT_MIN_USER_RATINGS,
) -> tuple[bool, str | None]:
    try:
        rating = float(place.get('rating'))
    except (TypeError, ValueError):
        rating = None
    try:
        count = int(place.get('userRatingCount'))
    except (TypeError, ValueError):
        count = None

    if rating is None or rating < min_rating:
        return False, f'rating_below_{min_rating}'
    if count is None or count < min_user_ratings:
        return False, f'user_ratings_below_{min_user_ratings}'
    return True, None


def price_level_acceptable(place: dict[str, Any]) -> tuple[bool, str | None]:
    pl = place.get('priceLevel')
    if pl is None or pl == '':
        return True, 'price_level_missing'
    pl_str = str(pl).strip()
    if pl_str in ACCEPTABLE_PRICE_LEVELS:
        return True, None
    if pl_str in ('PRICE_LEVEL_INEXPENSIVE', 'PRICE_LEVEL_FREE', '0', '1'):
        return False, 'price_level_too_low'
    return True, None


def evaluate_place(
    place: dict[str, Any],
    *,
    min_rating: float = DEFAULT_MIN_RATING,
    min_user_ratings: int = DEFAULT_MIN_USER_RATINGS,
) -> dict[str, Any]:
    name = _display_name(place)
    ok_rating, rating_reason = passes_rating_gate(
        place, min_rating=min_rating, min_user_ratings=min_user_ratings
    )
    if name_blacklisted(name):
        return {
            'keep': False,
            'reject_reason': 'name_blacklist',
            'aesthetic_score': 0,
            'keyword_hits': [],
        }
    if not ok_rating:
        return {
            'keep': False,
            'reject_reason': rating_reason,
            'aesthetic_score': 0,
            'keyword_hits': [],
        }
    ok_price, price_note = price_level_acceptable(place)
    if not ok_price:
        return {
            'keep': False,
            'reject_reason': price_note,
            'aesthetic_score': 0,
            'keyword_hits': [],
        }
    score, hits = score_modern_signals(place)
    return {
        'keep': True,
        'reject_reason': None,
        'aesthetic_score': score,
        'keyword_hits': hits,
        'price_level_note': price_note,
    }
