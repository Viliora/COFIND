"""Bukti Fase 2: kutipan keyword/semantik/fasilitas per toko, Evidence Verifier, coverage pill."""

from __future__ import annotations

import re

from generation.aspect_sentiment import aggregate_reviews_sentiment
from generation.coverage import merge_pill_coverage
from generation.evidence_verifier import candidate_pool as evidence_verifier_pool
from generation.evidence_verifier import collect_keywords as evidence_keywords
from generation.evidence_verifier import evidence_verifier_enabled
from generation.evidence_verifier import need_text_for as evidence_need_text
from generation.evidence_verifier import quote_key as clause_quote_key
from generation.evidence_verifier import verify_quotes as verify_evidence_quotes
from query.pills import FACILITY_ATTRIBUTE_PILLS, PILL_LABELS, PILL_MAPPING
from recommendation.profiles import (
    _category_ratings_from_reviews,
    _collect_intent_strings_for_facilities,
    _review_rating_value,
)
from recommendation.quote_snippet import MODAL_QUOTE_CHAR_LIMIT, snippet_for_modal_quote
from recommendation.quotes import (
    _build_facilities_evidence_summary,
    _facilities_tab_display_for_intent,
    _iter_shop_quote_texts,
    _merge_quote_rows,
    _quote_has_unsuitability_phrase,
    _quote_texts_for_coverage,
    _quote_ui_extras,
    _review_quote_detail_fields,
)
from recommendation.text import (
    _expand_pill_to_keywords,
    _light_keyword_phrase_list,
    _matches_keyword_phrase,
    _normalize_keyword_phrase,
    _normalize_match_text,
    _normalize_whitespace,
    _quote_too_short,
    _split_preference_pills,
    _truncate_evidence_text,
)
from retrieval.dense import match_reviews as semantic_match_reviews
from retrieval.dense import semantic_gate_enabled
from retrieval.hybrid import (
    build_sparse_query_tokens,
    compute_pill_coverage,
    extract_activity_support_text,
    rank_reviews_for_query,
    review_text,
    text_has_activity_signal,
    text_matches_tokens,
    text_rejects_requested_activity,
)

_PROMPT_EVIDENCE_CHAR_LIMIT = 600

_SENTIMENT_QUOTES_PER_CANDIDATE = 6


def _build_empty_supporting_evidence():
    return {
        'facilities': [],
        'facilities_tab': {'popular_for': [], 'highlights': [], 'atmosphere': []},
        'facilities_tab_intent': {'popular_for': [], 'highlights': [], 'atmosphere': []},
        'facilities_intent_aligned': False,
        'facilities_evidence_summary': '',
        'metadata_gate': {},
        'matched_facility_pills': [],
        'matched_facility_labels': [],
        'metadata_support': [],
        'metadata_contradiction_quotes': [],
        'review_quotes': [],
        'positive_review_quotes': [],
        'negative_review_quotes': [],
        'search_keywords': [],
        'search_keyword_matches': [],
        'pill_stats': [],
        'category_ratings': {'makanan': None, 'layanan': None, 'suasana': None},
        'avg_user_rating': None,
        'review_count': 0,
        'is_low_confidence': False,
        'modal_display_quotes': [],
        'modal_caveat_quotes': [],
        'modal_quote_summary': '',
    }


def _has_semantic_family_signal(review_text):
    """
    Detect family-friendly intent from natural phrasing, not just exact keywords.
    Example: 'berkumpul bersama orang sayang' should count as family/family-friendly.
    """
    normalized = _normalize_match_text(review_text)
    if not normalized:
        return False, None

    direct_patterns = [
        'orang sayang',
        'orang tersayang',
        'family friendly',
        'ramah keluarga',
        'cocok keluarga',
        'bawa anak',
        'anak-anak',
        'quality time',
    ]
    for pattern in direct_patterns:
        if _matches_keyword_phrase(normalized, pattern):
            return True, pattern

    together_patterns = ['berkumpul', 'kumpul', 'kebersamaan', 'quality time', 'bersama']
    close_people_patterns = [
        'orang sayang',
        'orang tersayang',
        'keluarga',
        'family',
        'anak',
        'pasangan',
    ]

    if any(_matches_keyword_phrase(normalized, a) for a in together_patterns) and any(
        _matches_keyword_phrase(normalized, b) for b in close_people_patterns
    ):
        return True, 'kebersamaan dengan orang terdekat'

    return False, None


def _facility_pill_review_sentiment(reviews, pill, *, score_detail=None):
    """
    Sentimen ulasan terhadap pill fasilitas — delegasi ke generation.aspect_sentiment.
    """
    extra = []
    detail = score_detail if isinstance(score_detail, dict) else {}
    stats = (detail.get('per_pill_stats') or {}).get(pill) or {}
    for row in stats.get('sample_quotes') or []:
        if isinstance(row, dict) and row.get('quote'):
            extra.append(str(row.get('quote')))
    return aggregate_reviews_sentiment(
        reviews,
        pill,
        PILL_MAPPING,
        extra_texts=extra,
    )


def _pill_eligible_for_facility_badge(
    pill,
    gate,
    score_detail,
    reviews,
    *,
    attribute_selected=None,
):
    if pill not in FACILITY_ATTRIBUTE_PILLS:
        return False
    gate = gate if isinstance(gate, dict) else {}
    score_detail = score_detail if isinstance(score_detail, dict) else {}
    selected = set(attribute_selected or [])
    if selected and pill not in selected:
        return False

    contradicted = set(
        gate.get('contradicted_pills') or score_detail.get('metadata_contradicted_pills') or []
    )
    if pill in contradicted:
        return False

    sentiment = _facility_pill_review_sentiment(reviews, pill, score_detail=score_detail)
    if sentiment == 'negative':
        return False

    metadata_matched = pill in (gate.get('matched_attribute_pills') or []) or pill in (
        score_detail.get('metadata_matched_attribute_pills') or []
    )
    claimed = pill in (gate.get('claimed_pills') or []) or pill in (
        score_detail.get('metadata_claimed_pills') or []
    )
    covered = pill in (score_detail.get('covered_pills') or [])

    if sentiment == 'positive':
        return metadata_matched or claimed or covered
    # neutral: hanya klaim profil/jam buka — bukan hit keyword tanpa sentimen positif
    return metadata_matched or claimed


def _matched_facility_from_gate(gate, score_detail=None, reviews=None):
    """
    Fasilitas tambahan (lapis 2) untuk badge di modal rekomendasi.

    Badge wajib selaras intent user dengan sentimen positif (ulasan mendukung
    atau belum ada mention), bukan keluhan atau kontradiksi metadata.
    """
    gate = gate if isinstance(gate, dict) else {}
    score_detail = score_detail if isinstance(score_detail, dict) else {}
    attribute_selected = [
        p for p in (score_detail.get('attribute_pills') or []) if p in FACILITY_ATTRIBUTE_PILLS
    ]

    candidates = []
    seen = set()
    for source in (
        gate.get('matched_attribute_pills')
        or score_detail.get('metadata_matched_attribute_pills')
        or [],
        gate.get('claimed_pills') or score_detail.get('metadata_claimed_pills') or [],
        score_detail.get('covered_pills') or [],
    ):
        for pill in source:
            pill = str(pill)
            if pill in seen:
                continue
            seen.add(pill)
            candidates.append(pill)

    pills = [
        p
        for p in candidates
        if _pill_eligible_for_facility_badge(
            p,
            gate,
            score_detail,
            reviews,
            attribute_selected=attribute_selected,
        )
    ]
    labels = [PILL_LABELS.get(p, p) for p in pills]
    return pills, labels


def _shop_reviews_for_facility_badge(shop):
    if not isinstance(shop, dict):
        return []
    profile = shop.get('profile') if isinstance(shop.get('profile'), dict) else shop
    return list(profile.get('reviews') or [])


def _pick_sentiment_review_quotes(
    reviews, pills=None, search_keywords=None, *, positive_limit=3, negative_limit=2
):
    """
    Pilih kutipan positif dan catatan kurang positif dari review asli.
    Positive selalu diprioritaskan; negative hanya dipakai sebagai catatan jujur bila ada.
    Pembagian positif/negatif di sini hanya memakai rating bintang ulasan (>= 4 positif,
    <= 3 negatif). Caveat per aspek (keluhan terhadap kebutuhan user) ditentukan terpisah oleh
    Evidence Verifier (generation/evidence_verifier.py) di Fase 2.
    """
    if not reviews:
        return [], []

    preference_keywords = []
    for pill in pills or []:
        preference_keywords.extend(_expand_pill_to_keywords(pill))
    preference_keywords.extend(_light_keyword_phrase_list(search_keywords or []))
    preference_keywords = list(dict.fromkeys(preference_keywords))

    positive = []
    negative = []
    seen = set()
    for review in reviews:
        if not isinstance(review, dict):
            continue
        text = _normalize_whitespace(review.get('text') or '')
        if len(text) < 15:
            continue
        key = text.lower()[:160]
        if key in seen:
            continue
        seen.add(key)

        rating = _review_rating_value(review)
        matched_terms = [kw for kw in preference_keywords if _matches_keyword_phrase(text, kw)][:6]
        quote = {
            'quote': snippet_for_modal_quote(text, preference_keywords=preference_keywords),
            'rating': review.get('rating'),
            'username': review.get('username') or review.get('full_name'),
            'matched_terms': matched_terms,
            **_review_quote_detail_fields(review),
        }
        relevance_bonus = 2.0 if matched_terms else 0.0
        length_bonus = min(1.0, len(text) / 300.0)

        if rating >= 4:
            quote['score'] = relevance_bonus + rating + length_bonus
            positive.append(quote)
        elif rating <= 3:
            quote['score'] = relevance_bonus + (5 - rating if rating else 1.0) + length_bonus
            negative.append(quote)

    positive.sort(key=lambda item: item.get('score', 0), reverse=True)
    negative.sort(key=lambda item: item.get('score', 0), reverse=True)

    def _strip_score(items):
        cleaned = []
        for item in items:
            next_item = dict(item)
            next_item.pop('score', None)
            cleaned.append(next_item)
        return cleaned

    return _strip_score(positive[:positive_limit]), _strip_score(negative[:negative_limit])


def _pick_keyword_matched_reviews(reviews, search_keywords, limit=3):
    """Pilih review paling kuat berdasarkan search_keywords."""
    keywords = _light_keyword_phrase_list(search_keywords or [])
    if not reviews or not keywords:
        return []

    scored_reviews = []
    seen_quotes = set()
    for review in reviews:
        text = (
            (review.get('text') or '').strip()
            if isinstance(review, dict)
            else str(review or '').strip()
        )
        if len(text) < 15:
            continue
        matched_terms = [kw for kw in keywords if _matches_keyword_phrase(text, kw)]
        if not matched_terms:
            continue
        quote_key = _normalize_whitespace(text).lower()
        if quote_key in seen_quotes:
            continue
        seen_quotes.add(quote_key)
        try:
            rating_value = (
                float((review or {}).get('rating') or 0) if isinstance(review, dict) else 0.0
            )
        except (TypeError, ValueError):
            rating_value = 0.0
        row = {
            'quote': snippet_for_modal_quote(text, preference_keywords=keywords),
            'rating': (review or {}).get('rating') if isinstance(review, dict) else None,
            'username': (review or {}).get('username') or (review or {}).get('full_name')
            if isinstance(review, dict)
            else None,
            'matched_terms': matched_terms[:6],
            'score': len(matched_terms) * 3.0
            + min(1.5, len(text) / 240.0)
            + (max(0.0, rating_value) / 5.0),
        }
        if isinstance(review, dict):
            row.update(_review_quote_detail_fields(review))
        scored_reviews.append(row)

    scored_reviews.sort(key=lambda item: -item['score'])
    return scored_reviews[:limit]


def _semantic_reference_terms(pills, search_keywords=None, limit=24):
    """
    Frasa acuan untuk gerbang makna: label pill + keyword pill + search_keywords.
    Underscore diubah jadi spasi supaya frasa acuan tetap kalimat wajar saat di-encode.
    """
    terms = []
    seen = set()

    def push(value):
        # Underscore dan garis miring diubah jadi spasi ("Kerja/WFC",
        # "Area outdoor/smoking") supaya frasa acuan tetap kalimat wajar saat di-encode.
        text = re.sub(r'[_/]+', ' ', str(value or '')).strip().lower()
        text = re.sub(r'\s+', ' ', text)
        if len(text) < 3 or text in seen:
            return
        seen.add(text)
        terms.append(text)

    for pill in pills or []:
        push(PILL_LABELS.get(pill, pill))
        for keyword in (PILL_MAPPING.get(pill, {}) or {}).get('review_keywords', [])[:8]:
            push(keyword)
    for keyword in _light_keyword_phrase_list(search_keywords or [])[:12]:
        push(keyword)
    return terms[:limit]


def _semantic_term_owner_pills(pills):
    """
    Peta frasa acuan -> pill pemiliknya, memakai normalisasi yang sama seperti
    _semantic_reference_terms. Dipakai agar kecocokan makna bisa dihitung sebagai
    cakupan pill tertentu, bukan sekadar "ada bukti".
    """
    owners = {}

    def norm(value):
        text = re.sub(r'[_/]+', ' ', str(value or '')).strip().lower()
        return re.sub(r'\s+', ' ', text)

    for pill in pills or []:
        # Sengaja memakai leksikon PENUH, bukan 8 teratas seperti
        # _semantic_reference_terms: frasa acuan juga bisa datang dari
        # search_keywords, dan semuanya harus bisa dilacak balik ke pill-nya.
        for value in [PILL_LABELS.get(pill, pill)] + list(_expand_pill_to_keywords(pill)):
            # Daftarkan bentuk asli DAN bentuk ternormalisasi slang, karena
            # search_keywords sudah lewat normalisasi (mis. "sholat" -> "salat").
            for key in {norm(value), norm(_normalize_keyword_phrase(value))}:
                if len(key) >= 3:
                    owners.setdefault(key, pill)
    return owners


def _pick_semantic_matched_reviews(reviews, reference_terms, limit=3):
    """
    Jaring kedua setelah pencocokan kata: review yang maknanya dekat dengan
    frasa acuan pill walau tidak memuat katanya (mis. "koneksinya ngebut").

    Return (rows, telemetry). Rows berformat sama seperti _pick_keyword_matched_reviews
    supaya bisa langsung dipakai sebagai evidence.
    """
    if not reviews or not reference_terms or not semantic_gate_enabled():
        return [], {'skipped': 'disabled_or_empty'}

    matches, telemetry = semantic_match_reviews(reviews, reference_terms)
    rows = []
    for idx, info in matches.items():
        try:
            review = reviews[idx]
        except (IndexError, TypeError):
            continue
        text = _normalize_whitespace(
            (review.get('text') or '') if isinstance(review, dict) else str(review or '')
        )
        if len(text) < 15:
            continue
        row = {
            'quote': _truncate_evidence_text(text, _PROMPT_EVIDENCE_CHAR_LIMIT),
            'rating': review.get('rating') if isinstance(review, dict) else None,
            'username': (review.get('username') or review.get('full_name'))
            if isinstance(review, dict)
            else None,
            # Frasa acuan yang paling dekat maknanya dipakai sebagai "alasan" kutipan,
            # jadi UI tetap menampilkan konteks yang dicari user.
            'matched_terms': [info.get('term')] if info.get('term') else [],
            'match_source': 'semantic',
            'semantic_score': info.get('score'),
            'semantic_clause': info.get('clause'),
            'score': float(info.get('score') or 0.0) * 3.0,
        }
        if isinstance(review, dict):
            row.update(_review_quote_detail_fields(review))
        rows.append(row)

    rows.sort(key=lambda item: -item.get('score', 0.0))
    return rows[:limit], telemetry


class _QuoteCollector:
    """Kutipan ulasan untuk satu toko, tanpa duplikat (kunci: 120 karakter awal)."""

    def __init__(self):
        self.quotes = []
        self._seen_keys = set()

    def add(self, quote_text, row):
        key = _normalize_whitespace(quote_text).lower()[:120]
        if key in self._seen_keys:
            return
        self._seen_keys.add(key)
        self.quotes.append(row)


def _pill_stats_row(pill, stats, category_detail):
    """Statistik satu pill: jumlah ulasan yang menyebut keyword pill dan rasionya."""
    keyword_hits = stats['keyword_review_hits']
    total_reviews = stats['review_count']
    return {
        'pill': pill,
        'pill_label': stats['pill_label'],
        'keyword_review_hits': keyword_hits,
        'review_count': total_reviews,
        'keyword_ratio': round(keyword_hits / total_reviews, 3) if total_reviews else 0,
        'category_avg': (category_detail.get(pill) or {}).get('avg'),
        'category_field': (category_detail.get(pill) or {}).get('field'),
        'sample_quote': (stats.get('sample_quotes') or [{}])[0].get('quote')
        if stats.get('sample_quotes')
        else None,
    }


def _pill_evidence(pills, per_pill_stats, category_detail, quotes):
    """Statistik per pill dan kutipan contohnya (dimasukkan ke `quotes`)."""
    pill_stats_out = []
    for pill in pills:
        stats = per_pill_stats.get(pill)
        if not stats:
            continue
        pill_label = stats['pill_label']
        pill_stats_out.append(_pill_stats_row(pill, stats, category_detail))

        for sq in stats.get('sample_quotes') or []:
            quote_text = sq.get('quote')
            if not quote_text:
                continue
            if sq.get('matched_terms'):
                reason = ', '.join(
                    str(t).strip() for t in sq['matched_terms'][:3] if str(t).strip()
                )
            else:
                reason = f'terkait {pill_label.lower()}'
            quotes.add(
                quote_text,
                {
                    'pill': pill,
                    'pill_label': pill_label,
                    'quote': quote_text,
                    'reason': reason,
                    'rating': sq.get('rating'),
                    'username': sq.get('username'),
                    **_quote_ui_extras(sq),
                },
            )
    return pill_stats_out


def _clean_matched_terms(match):
    return [str(t).strip() for t in (match.get('matched_terms') or []) if str(t).strip()]


def _keyword_match_evidence(expanded_keyword_matches, quotes):
    """Kutipan yang memuat kata kunci pencarian (termasuk hasil expansion)."""
    search_keyword_matches_out = []
    for match in expanded_keyword_matches[:3]:
        quote_text = match.get('quote')
        matched_terms = _clean_matched_terms(match)
        if not quote_text or not matched_terms:
            continue
        quotes.add(
            quote_text,
            {
                'pill': 'search_keywords',
                'pill_label': 'kata kunci target',
                'quote': quote_text,
                'reason': ', '.join(matched_terms[:3]),
                'rating': match.get('rating'),
                'username': match.get('username'),
                **_quote_ui_extras(match),
            },
        )
        search_keyword_matches_out.append(
            {
                'matched_terms': matched_terms[:6],
                'quote': quote_text,
                'rating': match.get('rating'),
                'username': match.get('username'),
                **_quote_ui_extras(match),
            }
        )
    return search_keyword_matches_out


def _semantic_match_evidence(semantic_matches, quotes):
    """Kutipan hasil gerbang makna (mirip makna, tanpa kata kunci persis)."""
    # Tidak memuat kata kunci persis, tapi maknanya dekat dengan preferensi. Ditandai
    # supaya bisa dibedakan di UI/telemetry.
    semantic_matches_out = []
    for match in semantic_matches[:3]:
        quote_text = match.get('quote')
        matched_terms = _clean_matched_terms(match)
        if not quote_text or not matched_terms:
            continue
        quotes.add(
            quote_text,
            {
                'pill': 'semantic_match',
                'pill_label': 'Makna serupa',
                'quote': quote_text,
                'reason': f'mirip makna: {matched_terms[0]}',
                'rating': match.get('rating'),
                'username': match.get('username'),
                'match_source': 'semantic',
                'semantic_score': match.get('semantic_score'),
                **_quote_ui_extras(match),
            },
        )
        semantic_matches_out.append(
            {
                'matched_terms': matched_terms[:4],
                'quote': quote_text,
                'rating': match.get('rating'),
                'username': match.get('username'),
                'semantic_score': match.get('semantic_score'),
                'semantic_clause': match.get('semantic_clause'),
                **_quote_ui_extras(match),
            }
        )
    return semantic_matches_out


def _facilities_evidence(profile, pills, search_keywords):
    """Tab fasilitas Google: versi lengkap, versi yang selaras intent, dan ringkasannya."""
    facilities_tab_full = profile.get('facilities_tab') or {
        'popular_for': [],
        'highlights': [],
        'atmosphere': [],
    }
    intent_blob = _collect_intent_strings_for_facilities(pills, search_keywords)
    facilities_tab_display, facilities_intent_aligned = _facilities_tab_display_for_intent(
        facilities_tab_full, intent_blob
    )
    return {
        'facilities_tab': facilities_tab_full,
        'facilities_tab_intent': facilities_tab_display,
        'facilities_intent_aligned': facilities_intent_aligned,
        'facilities_evidence_summary': _build_facilities_evidence_summary(
            facilities_tab_display, facilities_intent_aligned
        ),
    }


def _build_review_based_evidence(profile, score_detail, pills, search_keywords=None):
    """
    Bangun supporting_evidence hanya dari review user.
    Key utama: review_quotes, pill_stats, category_ratings,
    avg_user_rating, review_count.
    """
    score_detail = score_detail or {}
    search_keywords = _light_keyword_phrase_list(
        search_keywords or score_detail.get('search_keywords') or [],
    )

    # Urutan kutipan: contoh per pill → kata kunci pencarian → mirip makna.
    quotes = _QuoteCollector()
    pill_stats_out = _pill_evidence(
        pills,
        score_detail.get('per_pill_stats') or {},
        score_detail.get('category_detail') or {},
        quotes,
    )
    search_keyword_matches_out = _keyword_match_evidence(
        score_detail.get('expanded_keyword_matches') or [], quotes
    )
    semantic_matches_out = _semantic_match_evidence(
        score_detail.get('semantic_matches') or [], quotes
    )

    facilities = _facilities_evidence(profile, pills, search_keywords)
    positive_quotes, negative_quotes = _pick_sentiment_review_quotes(
        profile.get('reviews') or [],
        pills,
        search_keywords=search_keywords,
        positive_limit=3,
        negative_limit=2,
    )

    return {
        'facilities': [],  # tidak dipakai: ranking hanya dari review user
        **facilities,
        'review_quotes': quotes.quotes[:12],
        'positive_review_quotes': positive_quotes,
        'negative_review_quotes': negative_quotes,
        'search_keywords': search_keywords,
        'search_keyword_matches': search_keyword_matches_out,
        'semantic_matches': semantic_matches_out,
        'semantic_score': score_detail.get('semantic_score', 0.0),
        'pill_stats': pill_stats_out,
        'category_ratings': _category_ratings_from_reviews(profile.get('reviews') or []),
        'avg_user_rating': profile.get('avg_user_rating'),
        'review_count': profile.get('review_count', 0),
        'google_rating': profile.get('google_rating'),
        'google_total_reviews': profile.get('google_total_reviews'),
        'community_signals': profile.get('community_signals') or {},
        'is_low_confidence': False,
    }


def _pills_matching_review_text(text, pills):
    """Pill dari daftar pills yang punya minimal satu keyword cocok dengan teks review."""
    if not text or not pills:
        return set()
    matched = set()
    for pill in pills:
        keywords = _expand_pill_to_keywords(pill)
        if any(_matches_keyword_phrase(text, kw) for kw in keywords):
            matched.add(pill)
    return matched


def _run_evidence_verification(candidates, pills, *, free_text='', keywords=()):
    """
    Evidence Verifier (pengganti clause aspect sentiment): nilai kutipan kandidat
    teratas dengan embedding (relevansi) + aturan leksikal (polaritas).
    Return (verdicts per quote_key, telemetry). Berlaku untuk jalur pill dan teks bebas.
    """
    telemetry = {'skipped': None, 'quotes': 0, 'verdicts': 0}
    if not evidence_verifier_enabled():
        telemetry['skipped'] = 'disabled'
        return {}, telemetry
    pool = list(candidates or [])[: evidence_verifier_pool()]
    quotes = []
    seen = set()
    for shop in pool:
        for text in _candidate_quotes_for_sentiment(shop.get('evidence') or {}):
            marker = clause_quote_key(text)
            if not marker or marker in seen:
                continue
            seen.add(marker)
            quotes.append(text)
    telemetry['quotes'] = len(quotes)
    if not quotes:
        telemetry['skipped'] = 'no_quotes'
        return {}, telemetry
    verdicts, verify_telemetry = verify_evidence_quotes(
        quotes,
        need_text=evidence_need_text(pills, free_text),
        pills=list(pills or []),
        keywords=evidence_keywords(pills, keywords),
    )
    telemetry.update(verify_telemetry or {})
    telemetry['verdicts'] = len(verdicts or {})
    return verdicts or {}, telemetry


def _candidate_quotes_for_sentiment(evidence, limit=_SENTIMENT_QUOTES_PER_CANDIDATE):
    """Kutipan kandidat yang perlu diverifikasi sentimennya oleh LLM."""
    ordered_keys = (
        'review_quotes',
        'search_keyword_matches',
        'semantic_matches',
        'positive_review_quotes',
        'negative_review_quotes',
    )
    quotes = []
    seen = set()
    for key in ordered_keys:
        for row in (evidence or {}).get(key) or []:
            if len(quotes) >= limit:
                return quotes
            text = _normalize_whitespace((row or {}).get('quote') or '')
            if _quote_too_short(text):
                continue
            marker = clause_quote_key(text)
            if marker in seen:
                continue
            seen.add(marker)
            quotes.append(text)
    return quotes


def _enrich_evidence_with_profile_context(evidence, profile):
    """Salin jam buka profil ke evidence agar prompt/coverage konsisten."""
    ev = dict(evidence or {})
    prof = profile if isinstance(profile, dict) else {}
    hours = str(prof.get('opening_hours_display') or '').strip()
    if hours:
        ev['opening_hours_display'] = hours
    return ev


def _attach_pill_coverage(shop, pills):
    """Set covered/uncovered: kutipan + keyword hits + metadata + jam buka."""
    covered, uncovered = compute_pill_coverage(
        _quote_texts_for_coverage(shop),
        pills,
        pill_labels=PILL_LABELS,
        pill_mapping=PILL_MAPPING,
        activity_pills=[p for p in (pills or []) if p not in FACILITY_ATTRIBUTE_PILLS],
    )
    covered, uncovered = merge_pill_coverage(
        shop,
        pills,
        covered,
        uncovered,
        facility_attribute_pills=FACILITY_ATTRIBUTE_PILLS,
    )
    activity_pills, attribute_pills = _split_preference_pills(pills)
    covered_set = set(covered)

    def _layer_ratio(layer):
        if not layer:
            return 1.0
        return sum(1 for p in layer if p in covered_set) / len(layer)

    detail = dict(shop.get('score_detail') or {})
    detail['covered_pills'] = covered
    detail['uncovered_pills'] = uncovered
    detail['activity_pills'] = activity_pills
    detail['attribute_pills'] = attribute_pills
    detail['activity_coverage'] = round(_layer_ratio(activity_pills), 4)
    detail['attribute_coverage'] = round(_layer_ratio(attribute_pills), 4)
    shop['score_detail'] = detail
    return shop


def _activity_support_span(text, activity_matcher=None, activity_tokens=None):
    """Klausul pendukung aktivitas; caveat keluarga di kalimat lain dibuang."""
    return extract_activity_support_text(
        text,
        activity_matcher,
        activity_tokens,
    )


def _shop_has_activity_contradiction(
    shop,
    activity_pills,
    activity_tokens,
    activity_matcher=None,
):
    """
    True hanya jika toko menolak aktivitas tanpa klausa pendukung.
    'Main game, keluarga kurang disarankan' tetap lolos.
    """
    has_support = False
    has_reject = False

    def _note(text):
        nonlocal has_support, has_reject
        if _activity_support_span(text, activity_matcher, activity_tokens):
            has_support = True
        if text_rejects_requested_activity(text, activity_matcher, activity_tokens):
            has_reject = True

    for text in _iter_shop_quote_texts(shop):
        _note(text)
        if has_support:
            return False
    for row in (shop.get('profile') or {}).get('reviews') or []:
        _note(review_text(row))
        if has_support:
            return False
    return has_reject and not has_support


def _supporting_quotes_without_activity_contradiction(
    quotes,
    activity_pills,
    activity_tokens,
    activity_matcher=None,
):
    """Sisakan klausa pendukung; jangan buang ulasan campuran utuh."""
    out = []
    for row in quotes or []:
        quote = row.get('quote') if isinstance(row, dict) else str(row or '')
        span = _activity_support_span(quote, activity_matcher, activity_tokens)
        if not span:
            if text_rejects_requested_activity(quote, activity_matcher, activity_tokens):
                continue
            if _quote_has_unsuitability_phrase(quote):
                continue
            continue
        if isinstance(row, dict):
            item = dict(row)
            item['quote'] = span
            out.append(item)
        else:
            out.append(span)
    return out


def _activity_quote_rows(evidence, pills, activity_tokens, *, limit=3, activity_matcher=None):
    """Kutipan yang membahas aktivitas, urutan sudah dari rank_reviews_for_query."""
    pill = pills[0] if pills else ''
    rows = []
    seen = set()
    for row in (evidence or {}).get('review_quotes') or []:
        if not isinstance(row, dict):
            continue
        quote = (row.get('quote') or '').strip()
        if _quote_too_short(quote):
            continue
        span = _activity_support_span(quote, activity_matcher, activity_tokens)
        if span:
            from recommendation.quote_snippet import expand_short_snippet

            quote = expand_short_snippet(quote, span)
        elif text_rejects_requested_activity(quote, activity_matcher, activity_tokens):
            continue
        elif _quote_has_unsuitability_phrase(quote):
            continue
        elif activity_matcher and activity_matcher.get('pills'):
            if not text_has_activity_signal(quote, activity_matcher):
                continue
        elif activity_tokens and not text_matches_tokens(quote, activity_tokens):
            continue
        if _quote_too_short(quote):
            continue
        marker = clause_quote_key(quote)
        if not marker or marker in seen:
            continue
        seen.add(marker)
        item = dict(row)
        item['quote'] = quote
        item['pill'] = pill
        item['pill_label'] = PILL_LABELS.get(pill, pill) if pill else 'Ulasan pengunjung'
        rows.append(item)
        if len(rows) >= limit:
            break
    return rows


def _matched_terms_for_pill(text, pill):
    """Kata kunci pill yang muncul di teks ulasan."""
    terms = []
    for kw in _expand_pill_to_keywords(pill):
        if _matches_keyword_phrase(text, kw):
            terms.append(kw)
    return list(dict.fromkeys(terms))


def _tag_pill_for_review_excerpt(
    text,
    pills,
    *,
    activity_pills,
    activity_matcher=None,
):
    """Label pill + alasan untuk kutipan: fasilitas jika match keyword, else aktivitas."""
    for pill in [p for p in (pills or []) if p in FACILITY_ATTRIBUTE_PILLS]:
        terms = _matched_terms_for_pill(text, pill)
        if terms:
            return pill, ', '.join(terms[:4])
    for pill in activity_pills or []:
        if activity_matcher and activity_matcher.get('pills'):
            if text_has_activity_signal(text, activity_matcher):
                return pill, PILL_LABELS.get(pill, pill).lower()
        else:
            tokens = build_sparse_query_tokens(
                [pill],
                pill_labels=PILL_LABELS,
                pill_mapping=PILL_MAPPING,
            )
            if text_matches_tokens(text, tokens):
                return pill, PILL_LABELS.get(pill, pill).lower()
    fallback = (activity_pills or pills or [''])[0]
    return fallback, 'ulasan relevan'


def _attribute_quotes_from_reviews(
    reviews,
    attribute_pills,
    *,
    limit_per_pill=2,
    quote_chars=MODAL_QUOTE_CHAR_LIMIT,
):
    """Kutipan fasilitas dari seluruh korpus (di luar top-N ranking aktivitas)."""
    attribute_pills = [p for p in (attribute_pills or []) if p in FACILITY_ATTRIBUTE_PILLS]
    if not attribute_pills:
        return [], []
    review_quotes = []
    keyword_matches = []
    seen = set()
    for pill in attribute_pills:
        added = 0
        for review in reviews or []:
            if not isinstance(review, dict):
                continue
            text = _normalize_whitespace(review.get('text') or '')
            if _quote_too_short(text):
                continue
            terms = _matched_terms_for_pill(text, pill)
            if not terms:
                continue
            quote = snippet_for_modal_quote(text, preference_keywords=terms)
            marker = clause_quote_key(quote)
            dedupe = (marker, pill)
            if not marker or dedupe in seen:
                continue
            seen.add(dedupe)
            reason = ', '.join(terms[:4])
            row = {
                'pill': pill,
                'pill_label': PILL_LABELS.get(pill, pill),
                'quote': quote,
                'reason': reason,
                'rating': review.get('rating'),
                'username': review.get('username') or review.get('full_name'),
                'matched_terms': terms[:6],
                **_review_quote_detail_fields(review),
            }
            review_quotes.append(row)
            keyword_matches.append(
                {
                    'matched_terms': terms[:6],
                    'quote': quote,
                    'rating': review.get('rating'),
                    'username': review.get('username') or review.get('full_name'),
                    **_review_quote_detail_fields(review),
                }
            )
            added += 1
            if added >= limit_per_pill:
                break
    return review_quotes, keyword_matches


def _attribute_quote_rows(evidence, attribute_pills, *, limit=4):
    """Kutipan fasilitas dari evidence yang sudah dibangun."""
    attribute_pills = {p for p in (attribute_pills or []) if p in FACILITY_ATTRIBUTE_PILLS}
    if not attribute_pills:
        return []
    rows = []
    seen = set()
    for key in (
        'search_keyword_matches',
        'positive_review_quotes',
        'review_quotes',
    ):
        for item in (evidence or {}).get(key) or []:
            if not isinstance(item, dict):
                continue
            pill = str(item.get('pill') or '').strip().lower()
            if pill not in attribute_pills:
                if not any(
                    _matches_keyword_phrase(
                        str(item.get('quote') or ''),
                        kw,
                    )
                    for p in attribute_pills
                    for kw in _expand_pill_to_keywords(p)[:12]
                ):
                    continue
            quote = str(item.get('quote') or '').strip()
            marker = clause_quote_key(quote)
            if not marker or marker in seen:
                continue
            seen.add(marker)
            rows.append(dict(item))
            if len(rows) >= limit:
                return rows
    return rows


def _build_retrieval_evidence(
    profile,
    pills,
    query_text='',
    query_tokens=None,
    activity_tokens=None,
    activity_query_text='',
    attribute_tokens=None,
    activity_matcher=None,
    activity_pills=None,
    attribute_pills=None,
):
    """
    Cuplikan review: ranking aktivitas + kutipan fasilitas dari seluruh korpus.
    """
    activity_pills = list(activity_pills or [])
    attribute_pills = list(attribute_pills or [])
    if not activity_pills and not attribute_pills:
        activity_pills, attribute_pills = _split_preference_pills(pills)
    reviews = profile.get('reviews') or []
    ranked = rank_reviews_for_query(
        reviews,
        query_text=query_text or '',
        query_tokens=query_tokens or [],
        activity_tokens=activity_tokens or [],
        activity_query_text=activity_query_text or '',
        attribute_tokens=attribute_tokens or [],
        activity_matcher=activity_matcher,
    )
    excerpt_pref_kw = []
    for pill_id in pills or []:
        excerpt_pref_kw.extend(_expand_pill_to_keywords(pill_id))
    excerpt_pref_kw = list(dict.fromkeys(excerpt_pref_kw))
    ranked_excerpts = []
    for review in ranked:
        if not isinstance(review, dict):
            continue
        text = _normalize_whitespace(review.get('text') or '')
        if _quote_too_short(text):
            continue
        pill, reason = _tag_pill_for_review_excerpt(
            text,
            pills,
            activity_pills=activity_pills,
            activity_matcher=activity_matcher,
        )
        pill_terms = _matched_terms_for_pill(text, pill) if pill else []
        ranked_excerpts.append(
            {
                'pill': pill,
                'pill_label': PILL_LABELS.get(pill, pill) if pill else 'Ulasan pengunjung',
                'quote': snippet_for_modal_quote(
                    text,
                    activity_matcher=activity_matcher,
                    activity_tokens=activity_tokens,
                    preference_keywords=excerpt_pref_kw or pill_terms,
                ),
                'reason': reason,
                'rating': review.get('rating'),
                'username': review.get('username') or review.get('full_name'),
                **_review_quote_detail_fields(review),
            }
        )
    attr_rows, attr_keyword = _attribute_quotes_from_reviews(
        reviews,
        attribute_pills,
        limit_per_pill=2,
    )
    review_quotes = _merge_quote_rows(ranked_excerpts, attr_rows)
    search_keyword_matches = list(attr_keyword)
    ev = _build_empty_supporting_evidence()
    ev.update(
        {
            'review_quotes': review_quotes,
            'search_keyword_matches': search_keyword_matches,
            'category_ratings': _category_ratings_from_reviews(profile.get('reviews') or [])
            or ev['category_ratings'],
            'avg_user_rating': profile.get('avg_user_rating'),
            'review_count': profile.get('review_count', 0),
            'google_rating': profile.get('google_rating'),
            'google_total_reviews': profile.get('google_total_reviews'),
            'community_signals': profile.get('community_signals') or {},
            'facilities_tab': profile.get('facilities_tab') or ev['facilities_tab'],
        }
    )
    return ev


def _activity_quotes_from_reviews(shop, activity_matcher=None, activity_tokens=None, *, limit=3):
    """Cadangan kutipan aktivitas dari korpus ulasan, tanpa syarat fasilitas."""
    detail = shop.get('score_detail') if isinstance(shop.get('score_detail'), dict) else {}
    pills = list(detail.get('activity_pills') or [])
    pill = pills[0] if pills else ''
    rows = []
    seen = set()
    for row in (shop.get('profile') or {}).get('reviews') or []:
        full_text = review_text(row)
        span = _activity_support_span(full_text, activity_matcher, activity_tokens)
        if span:
            from recommendation.quote_snippet import expand_short_snippet

            span = expand_short_snippet(full_text, span)
        if not span or _quote_too_short(span):
            continue
        marker = clause_quote_key(span)
        if not marker or marker in seen:
            continue
        seen.add(marker)
        rows.append(
            {
                'pill': pill,
                'pill_label': PILL_LABELS.get(pill, pill) if pill else 'Ulasan pengunjung',
                'quote': span,
                'reason': 'ulasan membahas aktivitas',
                'rating': row.get('rating') if isinstance(row, dict) else None,
                'username': (row.get('username') or row.get('full_name'))
                if isinstance(row, dict)
                else None,
            }
        )
        if len(rows) >= limit:
            break
    return rows
