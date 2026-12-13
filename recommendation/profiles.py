"""Fase 1: memuat profil toko (ulasan, rating, fasilitas) dan baris profil untuk prompt."""

from __future__ import annotations

from typing import Optional

from core.db import dict_from_row, get_connection
from features.facilities import load_facilities_index
from features.rating import bayesian_rating_unit_score
from features.reviews import get_reviews_for_recommendation_batch
from features.votes import get_vote_summaries_batch
from query.pills import PILL_LABELS, PILL_MAPPING
from recommendation.config import (
    LOG_RECOMMEND,
    PILL_TO_REVIEW_CATEGORY,
    RATING_VOTE_WEIGHTS,
    REVIEW_BASED_MIN_REVIEWS,
)
from recommendation.text import (
    _avg_or_none,
    _safe_float,
)

_FACILITY_POPULAR_FOR_LABELS = {
    'breakfast': 'sarapan',
    'lunch': 'makan siang',
    'dinner': 'makan malam',
    'brunch': 'brunch',
    'solo_dining': 'makan sendiri',
    'good_for_working_on_laptop': 'wfc / kerja laptop',
    'good_for_kids': 'ramah anak',
    'good_for_groups': 'berkelompok',
}

_FACILITY_HIGHLIGHT_LABELS = {
    'good_coffee': 'kopi enak',
    'good_desserts': 'dessert enak',
    'good_tea_selection': 'pilihan teh beragam',
    'sports': 'cocok nonton olahraga',
    'live_music': 'live music',
    'fast_service': 'layanan cepat',
    'great_cocktails': 'cocktail recommended',
}

_FACILITY_POPULAR_FOR_ORDER = [
    'breakfast',
    'brunch',
    'lunch',
    'dinner',
    'solo_dining',
    'good_for_working_on_laptop',
    'good_for_groups',
    'good_for_kids',
]

_FACILITY_HIGHLIGHT_ORDER = [
    'good_coffee',
    'good_desserts',
    'good_tea_selection',
    'live_music',
    'sports',
]


def _ordered_true_facility_keys(source_obj, preferred_order=None):
    if not isinstance(source_obj, dict):
        return []
    preferred_order = preferred_order or []
    keys = [k for k, v in source_obj.items() if v is True]
    if not keys:
        return []
    order_idx = {k: i for i, k in enumerate(preferred_order)}
    return sorted(keys, key=lambda k: (order_idx.get(k, len(preferred_order)), k))


def _format_facilities_tab_signals(shop_facilities):
    """
    Format subset facilities yang dipakai FacilitiesTab:
    - popular_for
    - highlights
    - atmosphere
    """
    facilities = (shop_facilities or {}).get('facilities') or {}
    popular_keys = _ordered_true_facility_keys(
        facilities.get('popular_for'),
        _FACILITY_POPULAR_FOR_ORDER,
    )
    highlight_keys = _ordered_true_facility_keys(
        facilities.get('highlights'),
        _FACILITY_HIGHLIGHT_ORDER,
    )
    atmosphere_items = [
        str(item).strip().replace('_', ' ')
        for item in (facilities.get('atmosphere') or [])
        if str(item).strip()
    ]

    popular_labels = [
        _FACILITY_POPULAR_FOR_LABELS.get(k, k.replace('_', ' ')) for k in popular_keys
    ]
    highlight_labels = [
        _FACILITY_HIGHLIGHT_LABELS.get(k, k.replace('_', ' ')) for k in highlight_keys
    ]

    parts = []
    if popular_labels:
        parts.append(f'Populer untuk: {", ".join(popular_labels)}.')
    if highlight_labels:
        parts.append(f'Keunggulan: {", ".join(highlight_labels)}.')
    if atmosphere_items:
        parts.append(f'Suasana: {", ".join(atmosphere_items)}.')

    return {
        'popular_for': popular_labels,
        'highlights': highlight_labels,
        'atmosphere': atmosphere_items,
        'text': ' '.join(parts).strip(),
    }


def _collect_intent_strings_for_facilities(pills, search_keywords):
    """Teks gabungan preferensi (pill + keyword review + search_keywords) untuk cocokkan ke label fasilitas."""
    parts = []
    for p in pills or []:
        parts.append(str(PILL_LABELS.get(p, p) or ''))
        mapping = PILL_MAPPING.get(p, {}) or {}
        for kw in mapping.get('review_keywords', []) or []:
            parts.append(str(kw))
    for kw in search_keywords or []:
        parts.append(str(kw))
    return ' '.join(x for x in parts if x).lower()


def _profile_from_shop_and_reviews(shop_data, reviews, facilities_index=None):
    """Bangun satu profil rekomendasi dari baris coffee_shops + list review lean."""
    place_id = shop_data.get('place_id')
    if not place_id:
        return None
    if facilities_index is None:
        facilities_index = {}
    facility_entry = facilities_index.get(place_id) or {}
    facilities_tab = _format_facilities_tab_signals(facility_entry)

    user_ratings = []
    for r in reviews or []:
        if r.get('rating') is not None:
            user_ratings.append(float(r['rating']))

    return {
        'place_id': place_id,
        'name': shop_data.get('name') or '',
        'reviews': reviews or [],
        'review_count': len(reviews or []),
        'avg_user_rating': (
            round(sum(user_ratings) / len(user_ratings), 2) if user_ratings else None
        ),
        'facilities_tab': facilities_tab,
        'facilities_tab_text': facilities_tab.get('text') or '',
        'facilities_raw': facility_entry.get('facilities') or {},
        'google_rating': float(shop_data.get('rating') or 0),
        'google_total_reviews': int(shop_data.get('total_reviews') or 0),
        'opening_hours_display': str(shop_data.get('opening_hours_display') or '').strip(),
    }


def _build_profiles_for_recommendation(place_ids, facilities_index=None, excluded_place_ids=None):
    """
    Batch-load profil rekomendasi:
      1 query coffee_shops + 1 query reviews lean (tanpa foto/like).
    Return: (profiles, shops_without_reviews)

    `excluded_place_ids` opsional (hook generik). Pipeline rekomendasi tidak
    mengisi daftar ini dari vote not_helpful; toko tetap masuk korpus Fase 1.
    """
    excluded = set(excluded_place_ids or set())
    target_ids = [pid for pid in (place_ids or []) if pid and pid not in excluded]
    if not target_ids:
        return [], []

    if facilities_index is None:
        facilities_index = load_facilities_index()

    shops_by_id = {}
    conn = get_connection()
    try:
        cur = conn.cursor()
        placeholders = ','.join(['%s'] * len(target_ids))
        rows = cur.execute(
            f'SELECT place_id, name, rating, total_reviews, opening_hours_display '
            f'FROM coffee_shops WHERE place_id IN ({placeholders})',
            target_ids,
        ).fetchall()
        for row in rows:
            shop = dict_from_row(cur, row)
            if shop and shop.get('place_id'):
                shops_by_id[shop['place_id']] = shop
    finally:
        conn.close()

    reviews_result = get_reviews_for_recommendation_batch(list(shops_by_id.keys()))
    reviews_by_place = reviews_result.get('by_place') or {}
    if not reviews_result.get('success'):
        LOG_RECOMMEND.warning(
            f'Batch reviews gagal: {reviews_result.get("error")}; '
            'fallback per-shop get_reviews_for_recommendation_batch'
        )
        reviews_by_place = {}
        for pid in shops_by_id:
            one = get_reviews_for_recommendation_batch([pid])
            reviews_by_place[pid] = (one.get('by_place') or {}).get(pid) or []

    profiles = []
    shops_without_reviews = []
    for pid in target_ids:
        shop_data = shops_by_id.get(pid)
        if not shop_data:
            continue
        reviews = reviews_by_place.get(pid) or []
        profile = _profile_from_shop_and_reviews(
            shop_data, reviews, facilities_index=facilities_index
        )
        if not profile:
            continue
        if profile['review_count'] < REVIEW_BASED_MIN_REVIEWS:
            shops_without_reviews.append(pid)
            continue
        profiles.append(profile)

    if profiles:
        community_ids = [p.get('place_id') for p in profiles if p.get('place_id')]
        vote_by_place = get_vote_summaries_batch(community_ids, include_review_stars=False)
        for profile in profiles:
            pid = profile.get('place_id')
            vote = vote_by_place.get(pid) or {}
            rating_counts = vote.get('rating_counts') or {}
            profile['community_signals'] = {
                'vote': {
                    'total_votes': vote.get('total_votes') or 0,
                    'rating_counts': rating_counts,
                },
            }
    return profiles, shops_without_reviews


def _load_all_place_ids():
    """Return list of all place_ids dari database (tabel coffee_shops)."""
    place_ids = []
    try:
        conn = get_connection()
        rows = conn.execute('SELECT place_id FROM coffee_shops').fetchall()
        conn.close()
        place_ids = [r[0] for r in rows if r[0]]
    except Exception as err:
        # Daftar kosong membuat pipeline berhenti tanpa kandidat, jadi kegagalan
        # di sini harus terlihat di log.
        LOG_RECOMMEND.error(f'Gagal memuat place_id dari database: {err}')
    return place_ids


def _review_rating_value(review):
    try:
        return float((review or {}).get('rating') or 0)
    except (TypeError, ValueError):
        return 0.0


def _coffee_shop_rating_score(profile):
    """
    Skor 0..1 dari rating toko dengan Bayesian smoothing (prior 4.0 / 10 ulasan).
    Google diprioritaskan; fallback avg_user_rating + review_count Cofind.
    """
    profile = profile or {}
    google = profile.get('google_rating')
    try:
        if google is not None and float(google) > 0:
            n = int(profile.get('google_total_reviews') or 0)
            return bayesian_rating_unit_score(float(google), n)
    except (TypeError, ValueError):
        pass
    avg_user = profile.get('avg_user_rating')
    try:
        if avg_user is not None:
            n = int(profile.get('review_count') or 0)
            return bayesian_rating_unit_score(float(avg_user), n)
    except (TypeError, ValueError):
        pass
    return None


def _vote_reaction_unit_score(rating_counts) -> Optional[float]:
    """Skor 0..1 dari reaksi love/like/ok/dislike/hate (bobot RATING_VOTE_WEIGHTS)."""
    counts = rating_counts or {}
    total = sum(int(counts.get(label) or 0) for label in RATING_VOTE_WEIGHTS)
    if total <= 0:
        return None
    weighted = sum(
        float(RATING_VOTE_WEIGHTS[label]) * int(counts.get(label) or 0)
        for label in RATING_VOTE_WEIGHTS
    )
    return round(weighted / total, 4)


def _combined_shop_rating_signal(profile) -> Optional[float]:
    """Skor 0..1 dari rating bintang toko (Bayesian); vote komunitas tidak dipakai."""
    return _coffee_shop_rating_score(profile)


def _quality_score_for_profile(profile):
    """Skor kualitas opsional (ablation); sama dengan rating bintang toko saja."""
    return _coffee_shop_rating_score(profile)


def _category_ratings_from_reviews(reviews):
    """Ringkasan rating per kategori dari baris review (bukan field profil)."""
    buckets = {'makanan': [], 'layanan': [], 'suasana': []}
    field_map = {
        'rating_makanan': 'makanan',
        'rating_layanan': 'layanan',
        'rating_suasana': 'suasana',
    }
    for review in reviews or []:
        for field, key in field_map.items():
            val = review.get(field)
            if val is not None:
                buckets[key].append(float(val))
    return {key: _avg_or_none(vals) for key, vals in buckets.items()}


def _community_prompt_lines(signals, pills=None, indent='  - '):
    """Baris fakta komunitas yang ringkas untuk prompt, tanpa mengubah gaya output."""
    data = signals or {}
    vote = data.get('vote') or {}
    lines = []

    rating_counts = vote.get('rating_counts') or {}
    total_rating = sum(int(rating_counts.get(k) or 0) for k in RATING_VOTE_WEIGHTS)
    if total_rating > 0:
        bits = []
        for key, label in (
            ('love', 'sangat suka'),
            ('like', 'suka'),
            ('ok', 'biasa'),
            ('dislike', 'kurang suka'),
            ('hate', 'tidak suka'),
        ):
            count = int(rating_counts.get(key) or 0)
            if count:
                bits.append(f'{label} {count}')
        if bits:
            lines.append(
                f'{indent}Penilaian pengunjung: {", ".join(bits[:4])} (dari {total_rating} penilaian)'
            )

    return lines


def _shop_profile_lines_for_prompt(profile, evidence, pills=None):
    """Konteks profil toko dari database (rating pengguna, rating Google, rating kategori, sinyal komunitas)."""
    prof = profile or {}
    ev = evidence or {}
    lines = []

    review_count = _safe_float(ev.get('review_count')) or _safe_float(prof.get('review_count')) or 0
    avg_user = ev.get('avg_user_rating')
    if avg_user is None:
        avg_user = prof.get('avg_user_rating')
    if avg_user is not None:
        lines.append(
            f'  - Rating pengguna Cofind: {float(avg_user):.1f}/5 dari {int(review_count)} ulasan'
        )
    else:
        lines.append(f'  - Jumlah ulasan pengguna Cofind: {int(review_count)}')

    google_rating = _safe_float(prof.get('google_rating') or ev.get('google_rating'))
    google_total = (
        _safe_float(prof.get('google_total_reviews') or ev.get('google_total_reviews')) or 0
    )
    if google_rating:
        lines.append(f'  - Rating Google: {google_rating:.1f}/5 dari {int(google_total)} ulasan')

    category_ratings = ev.get('category_ratings') or _category_ratings_from_reviews(
        prof.get('reviews') or [],
    )
    category_bits = [
        f'{label} {float(category_ratings[key]):.1f}/5'
        for key, label in (('suasana', 'suasana'), ('layanan', 'layanan'), ('makanan', 'makanan'))
        if category_ratings.get(key) is not None
    ]
    if category_bits:
        lines.append('  - Rating kategori dari pengguna: ' + ', '.join(category_bits))

    community = ev.get('community_signals') or prof.get('community_signals') or {}
    lines.extend(_community_prompt_lines(community, pills=pills, indent='  - '))
    return lines


def _review_rating_category_scores(reviews, pills):
    """
    Sinyal kategori rating (makanan/layanan/suasana) per pill.
    Return: (avg_score_0to1, per_pill_detail).
    Hanya pill yang punya mapping kategori yang dihitung; kalau tidak ada data
    kategori sama sekali, return (0.0, {}).
    """
    per_pill = {}
    contributing = []
    for pill in pills:
        field = PILL_TO_REVIEW_CATEGORY.get(pill)
        if not field:
            continue
        vals = [r.get(field) for r in reviews if r.get(field) is not None]
        if not vals:
            continue
        avg = sum(float(v) for v in vals) / len(vals)
        norm = max(0.0, min(1.0, (avg - 3.0) / 2.0))  # map 3.0..5.0 -> 0..1
        per_pill[pill] = {
            'field': field,
            'avg': round(avg, 2),
            'sample_size': len(vals),
            'score': round(norm, 4),
        }
        contributing.append(norm)
    if not contributing:
        return 0.0, per_pill
    return sum(contributing) / len(contributing), per_pill
