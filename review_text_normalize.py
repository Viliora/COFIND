"""Normalisasi teks ulasan untuk matching (offline); runtime hanya baca kolom DB."""

from __future__ import annotations

from typing import Any, List, Optional, Sequence

from slang_normalize import (
    add_negation_tokens,
    normalize_for_sparse,
    normalize_text_with_slang,
    tokenize_normalized,
)

_BOUNDARY_TOKENS = frozenset({'.', ',', '!', '?', ';'})


def compute_review_text_normalized(raw: object) -> str:
    """Teks tersimpan: normalisasi sparse penuh dengan tanda baca sebagai batas klausa."""
    return normalize_for_sparse(str(raw or ''))


def tokenize_precomputed_match_text(normalized: object) -> List[str]:
    """Token kata dari teks ternormalisasi; tanda baca dibuang, angka 1 digit tetap."""
    text = str(normalized or '').strip()
    if not text:
        return []
    return [t for t in text.split() if t not in _BOUNDARY_TOKENS and (len(t) > 1 or t.isdigit())]


def bm25_tokens_for_review(review: object) -> List[str]:
    """Token BM25 satu ulasan: token kata + token gabungan negasi (tidak_<kata>)."""
    if isinstance(review, dict):
        stored = str(
            review.get('review_text_normalized') or review.get('text_normalized') or ''
        ).strip()
        if stored:
            return add_negation_tokens(stored.split())
    raw = review_display_text(review)
    if not raw:
        return []
    return add_negation_tokens(normalize_for_sparse(raw).split())


def ensure_review_text_normalized_schema(conn) -> None:
    cur = conn.cursor()
    try:
        cur.execute('ALTER TABLE reviews ADD COLUMN IF NOT EXISTS review_text_normalized TEXT')
        conn.commit()
    except Exception as err:
        conn.rollback()
        if 'duplicate column' not in str(err).lower():
            raise


def review_display_text(review: object) -> str:
    if isinstance(review, dict):
        return str(review.get('text') or review.get('review_text') or '').strip()
    return str(review or '').strip()


def review_match_text(review: object, *, allow_runtime_fallback: bool = True) -> str:
    """Teks ulasan untuk BM25/keyword match; prefer nilai yang sudah dihitung saat ingest."""
    if not isinstance(review, dict):
        raw = str(review or '').strip()
        return compute_review_text_normalized(raw) if raw and allow_runtime_fallback else ''

    stored = review.get('review_text_normalized')
    if stored is None:
        stored = review.get('text_normalized')
    normalized = str(stored or '').strip()
    if normalized:
        return normalized

    raw = review_display_text(review)
    if not raw:
        return ''
    if allow_runtime_fallback:
        return compute_review_text_normalized(raw)
    return ''


def tokenize_review_for_match(review: object, *, allow_runtime_fallback: bool = True) -> List[str]:
    if isinstance(review, dict):
        stored = str(
            review.get('review_text_normalized') or review.get('text_normalized') or ''
        ).strip()
        if stored:
            return tokenize_precomputed_match_text(stored)
    if not allow_runtime_fallback:
        return []
    return tokenize_normalized(review_display_text(review))


def shop_match_corpus_text(reviews: Optional[Sequence[Any]]) -> str:
    parts: List[str] = []
    for review in reviews or []:
        piece = review_match_text(review)
        if piece:
            parts.append(piece)
    return ' '.join(parts)
