"""ABSA batch: sentimen per pill × ulasan via pill_aspect_sentiment (rule-based)."""

from __future__ import annotations

from typing import Any, Literal

from pill_aspect_sentiment import review_sentiment_for_pill
from pill_config import PILL_LABELS, PILL_MAPPING
from review_aspect_sentiment_store import (
    ABSA_MODEL_ID,
    replace_aspect_rows_for_review,
)
from review_weakness import text_matches_any_keyword
from pill_aspect_sentiment import expand_pill_keywords

PillSentiment = Literal["positive", "negative", "neutral"]

# Urutan stabil: semua kunci mapping (aktivitas + fasilitas).
ABSA_PILL_KEYS = tuple(PILL_MAPPING.keys())


def _confidence_for_sentiment(sentiment: PillSentiment) -> float:
    if sentiment == "neutral":
        return 0.55
    return 0.9


def analyze_review_text(
    review_id: int,
    place_id: str,
    text: str,
    *,
    all_aspects: bool = False,
    persist: bool = True,
    pills: tuple[str, ...] | None = None,
) -> list[dict[str, Any]]:
    """
    Hitung sentimen tiap pill pada satu ulasan.

    Default (all_aspects=False): hanya pill dengan mention keyword atau sentimen non-netral.
    all_aspects=True: tulis satu baris per pill termasuk netral.
    """
    body = str(text or "").strip()
    if len(body) < 4:
        return []

    pill_keys = pills or ABSA_PILL_KEYS
    segment = body[:8000]
    source = body[:16000]
    out: list[dict[str, Any]] = []

    for pill in pill_keys:
        if pill not in PILL_MAPPING:
            continue
        keywords = expand_pill_keywords(pill, PILL_MAPPING)
        mentioned = text_matches_any_keyword(body, keywords)
        sentiment = review_sentiment_for_pill(
            body,
            pill,
            PILL_MAPPING,
            preference_keywords=keywords,
        )
        if not all_aspects and sentiment == "neutral" and not mentioned:
            continue

        label = PILL_LABELS.get(pill) or pill
        row = {
            "review_id": review_id,
            "place_id": place_id,
            "aspect_key": pill,
            "aspect_label": label,
            "sentiment": sentiment,
            "confidence": _confidence_for_sentiment(sentiment),
            "model_id": ABSA_MODEL_ID,
        }
        out.append(row)

    if persist and out:
        replace_aspect_rows_for_review(
            review_id,
            place_id,
            out,
            source_text=source,
            segment_text=segment,
        )
    elif persist:
        replace_aspect_rows_for_review(
            review_id,
            place_id,
            [],
            source_text=source,
            segment_text=segment,
        )

    return out