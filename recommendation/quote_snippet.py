"""Kutipan modal: klausa relevan + batas panjang seragam untuk API dan UI."""

from __future__ import annotations

import re
from typing import List, Optional, Sequence

from retrieval.dense import split_clauses
from retrieval.hybrid import (
    _sentence_has_rejection_phrase,
    extract_activity_support_text,
    lexical_review_score,
    text_has_activity_signal,
)

# Sama dengan frontend-cofind/src/constants/evidenceQuotes.js
MODAL_QUOTE_CHAR_LIMIT = 280


_SENTENCE_BOUNDARY_RE = re.compile(r'[.!?\n]+')


def expand_short_snippet(full_text: object, snippet: object) -> str:
    """
    Klausa yang terlalu pendek (mis. "utk kerja") diganti kalimat utuh asalnya di ulasan.

    Hasilnya tetap salinan verbatim ulasan. Bila kalimatnya pun terlalu pendek, snippet asli
    dikembalikan (pemanggil yang memutuskan membuangnya).
    """
    from recommendation.text import _quote_too_short

    snip = re.sub(r'\s+', ' ', str(snippet or '')).strip()
    if not snip or not _quote_too_short(snip):
        return snip
    raw = re.sub(r'\s+', ' ', str(full_text or '')).strip()
    pos = raw.lower().find(snip.lower())
    if pos < 0:
        return snip
    start = 0
    for match in _SENTENCE_BOUNDARY_RE.finditer(raw, 0, pos):
        start = match.end()
    tail = _SENTENCE_BOUNDARY_RE.search(raw, pos + len(snip))
    end = tail.start() if tail else len(raw)
    sentence = raw[start:end].strip(' ,;:-')
    if sentence and not _quote_too_short(sentence):
        return sentence
    return snip


def truncate_modal_quote(text: object, limit: int = MODAL_QUOTE_CHAR_LIMIT) -> str:
    cleaned = re.sub(r'\s+', ' ', str(text or '')).strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: max(0, limit - 3)].rstrip() + '...'


def _score_clause(
    clause: str,
    *,
    activity_matcher: Optional[dict],
    activity_tokens: Optional[Sequence[str]],
    preference_keywords: Sequence[str],
    match_keyword,
) -> float:
    score = 0.0
    if activity_matcher and activity_matcher.get('pills'):
        if text_has_activity_signal(clause, activity_matcher):
            score += 3.0
    elif activity_tokens and lexical_review_score(clause, activity_tokens) > 0:
        score += 2.0
    for kw in preference_keywords or []:
        k = str(kw or '').strip()
        if k and match_keyword(clause, k):
            score += 2.0
    return score


def snippet_for_modal_quote(
    text: object,
    *,
    activity_matcher: Optional[dict] = None,
    activity_tokens: Optional[Sequence[str]] = None,
    preference_keywords: Optional[Sequence[str]] = None,
    full_text: object = None,
) -> str:
    """
    Ambil satu klausa/snippet dari ulasan untuk tampilan modal (bukan ulasan penuh).

    Klausa terpilih yang terlalu pendek diperluas ke kalimat utuh asalnya
    (`full_text` bila ada, kalau tidak `text`), lihat `expand_short_snippet`.
    """
    from recommendation.text import (
        _matches_keyword_phrase,
        _normalize_whitespace,
    )

    raw = _normalize_whitespace(text)
    if not raw:
        return ''
    source = _normalize_whitespace(full_text) or raw
    chosen = _snippet_clause(
        raw,
        activity_matcher=activity_matcher,
        activity_tokens=activity_tokens,
        preference_keywords=preference_keywords,
        match_keyword=_matches_keyword_phrase,
    )
    return truncate_modal_quote(expand_short_snippet(source, chosen))


def _snippet_clause(
    raw: str,
    *,
    activity_matcher: Optional[dict],
    activity_tokens: Optional[Sequence[str]],
    preference_keywords: Optional[Sequence[str]],
    match_keyword,
) -> str:
    """Klausa terbaik (belum dipotong panjangnya) untuk satu ulasan."""
    _matches_keyword_phrase = match_keyword

    keywords = [str(k).strip() for k in (preference_keywords or []) if str(k).strip()]
    clauses = split_clauses(raw) or [raw]

    activity_span = ''
    if activity_matcher or activity_tokens:
        activity_span = (
            extract_activity_support_text(raw, activity_matcher, activity_tokens) or ''
        ).strip()
        if activity_span:
            sub_clauses = split_clauses(activity_span) or [activity_span]
            if len(sub_clauses) == 1:
                return truncate_modal_quote(sub_clauses[0])
            clauses = sub_clauses

    scored: List[tuple] = []
    for clause in clauses:
        clause = clause.strip()
        if len(clause) < 6:
            continue
        if _sentence_has_rejection_phrase(clause):
            sc = _score_clause(
                clause,
                activity_matcher=activity_matcher,
                activity_tokens=activity_tokens,
                preference_keywords=keywords,
                match_keyword=_matches_keyword_phrase,
            )
            if sc <= 0:
                continue
        sc = _score_clause(
            clause,
            activity_matcher=activity_matcher,
            activity_tokens=activity_tokens,
            preference_keywords=keywords,
            match_keyword=_matches_keyword_phrase,
        )
        scored.append((sc, clause))

    if scored:
        scored.sort(key=lambda item: (-item[0], -len(item[1])))
        return truncate_modal_quote(scored[0][1])

    for clause in clauses:
        if not _sentence_has_rejection_phrase(clause):
            return truncate_modal_quote(clause)
    return truncate_modal_quote(clauses[0])


def _preference_keywords(pills, search_keywords=None):
    from recommendation.text import (
        _expand_pill_to_keywords,
        _light_keyword_phrase_list,
    )

    preference_keywords = []
    for pill in pills or []:
        preference_keywords.extend(_expand_pill_to_keywords(pill))
    preference_keywords.extend(_light_keyword_phrase_list(search_keywords or []))
    return list(dict.fromkeys(preference_keywords))


def apply_snippet_to_quote_row(
    row: dict,
    *,
    activity_matcher: Optional[dict] = None,
    activity_tokens: Optional[Sequence[str]] = None,
    preference_keywords: Optional[Sequence[str]] = None,
) -> dict:
    if not isinstance(row, dict):
        return row
    out = dict(row)
    quote = str(out.get('quote') or out.get('text') or '').strip()
    if not quote:
        return out
    if not str(out.get('quote_full') or '').strip():
        out['quote_full'] = quote
    prefs = list(preference_keywords or [])
    if not prefs and out.get('matched_terms'):
        prefs = [str(t).strip() for t in (out.get('matched_terms') or []) if str(t).strip()]
    out['quote'] = snippet_for_modal_quote(
        quote,
        activity_matcher=activity_matcher,
        activity_tokens=activity_tokens,
        preference_keywords=prefs,
        full_text=out.get('quote_full') or quote,
    )
    out.pop('text', None)
    return out


_QUOTE_LIST_KEYS = (
    'modal_display_quotes',
    'modal_caveat_quotes',
    'review_quotes',
    'positive_review_quotes',
    'negative_review_quotes',
    'search_keyword_matches',
    'semantic_matches',
)


def normalize_evidence_quotes_for_modal(
    evidence: Optional[dict],
    *,
    pills=None,
    search_keywords=None,
    activity_matcher: Optional[dict] = None,
    activity_tokens: Optional[Sequence[str]] = None,
) -> dict:
    """Pastikan semua kutipan di evidence berupa snippet dengan panjang seragam."""
    from recommendation.text import _quote_too_short

    ev = dict(evidence or {})
    pref_kw = _preference_keywords(pills, search_keywords)
    for key in _QUOTE_LIST_KEYS:
        rows = ev.get(key)
        if not isinstance(rows, list):
            continue
        normalized = [
            apply_snippet_to_quote_row(
                row,
                activity_matcher=activity_matcher,
                activity_tokens=activity_tokens,
                preference_keywords=pref_kw,
            )
            for row in rows
            if isinstance(row, dict)
        ]
        # Buang kutipan yang tetap terlalu pendek setelah diperluas; jika SEMUA pendek,
        # daftar dipertahankan agar toko tidak kehilangan seluruh buktinya di tahap akhir.
        substantial = [row for row in normalized if not _quote_too_short(row.get('quote'))]
        ev[key] = substantial or normalized
    return ev
