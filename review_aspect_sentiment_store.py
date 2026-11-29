"""Persist hasil ABSA per review × pill (rule-based pill_aspect_sentiment)."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

from db_backend import get_connection
from logging_config import get_logger

logger = get_logger("aspect_sentiment")

ABSA_MODEL_ID = "cofind-pill-absa/1"


def segment_text_hash(aspect_key: str, segment_text: str) -> str:
    raw = f"{aspect_key}\n{segment_text}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def ensure_review_aspect_sentiments_schema() -> bool:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS review_aspect_sentiments (
                id BIGSERIAL PRIMARY KEY,
                review_id BIGINT NOT NULL REFERENCES reviews(id) ON DELETE CASCADE,
                place_id TEXT NOT NULL,
                aspect_key TEXT NOT NULL,
                aspect_label TEXT NOT NULL,
                source_text TEXT NOT NULL,
                segment_text TEXT NOT NULL,
                segment_text_hash TEXT NOT NULL,
                sentiment TEXT NOT NULL,
                confidence DOUBLE PRECISION NOT NULL,
                model_id TEXT NOT NULL,
                analyzed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
        cur.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_ras_review_aspect_segment
            ON review_aspect_sentiments (review_id, aspect_key, segment_text_hash)
            """
        )
        cur.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_ras_review_id
            ON review_aspect_sentiments (review_id)
            """
        )
        cur.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_ras_place_aspect
            ON review_aspect_sentiments (place_id, aspect_key)
            """
        )
        conn.commit()
        return True
    except Exception as err:
        conn.rollback()
        logger.warning("ensure_review_aspect_sentiments_schema: %s", err)
        return False
    finally:
        conn.close()


def delete_aspect_rows_for_review(review_id: int) -> int:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM review_aspect_sentiments WHERE review_id = %s",
            (int(review_id),),
        )
        removed = int(cur.rowcount or 0)
        conn.commit()
        return removed
    finally:
        conn.close()


_UPSERT_ASPECT_SQL = """
    INSERT INTO review_aspect_sentiments (
        review_id, place_id, aspect_key, aspect_label,
        source_text, segment_text, segment_text_hash,
        sentiment, confidence, model_id, analyzed_at
    ) VALUES (
        %s, %s, %s, %s,
        %s, %s, %s,
        %s, %s, %s, %s
    )
    ON CONFLICT (review_id, aspect_key, segment_text_hash)
    DO UPDATE SET
        sentiment = EXCLUDED.sentiment,
        confidence = EXCLUDED.confidence,
        model_id = EXCLUDED.model_id,
        analyzed_at = EXCLUDED.analyzed_at,
        aspect_label = EXCLUDED.aspect_label,
        source_text = EXCLUDED.source_text,
        segment_text = EXCLUDED.segment_text,
        place_id = EXCLUDED.place_id
"""


def _aspect_row_params(
    *,
    review_id: int,
    place_id: str,
    aspect_key: str,
    aspect_label: str,
    source_text: str,
    segment_text: str,
    sentiment: str,
    confidence: float,
    model_id: str,
    analyzed_at: datetime,
) -> tuple:
    seg_hash = segment_text_hash(aspect_key, segment_text)
    return (
        int(review_id),
        place_id,
        aspect_key,
        aspect_label,
        source_text,
        segment_text,
        seg_hash,
        sentiment,
        float(confidence),
        model_id,
        analyzed_at,
    )


def replace_aspect_rows_for_review(
    review_id: int,
    place_id: str,
    rows: list[dict[str, Any]],
    *,
    source_text: str,
    segment_text: str,
    model_id: str = ABSA_MODEL_ID,
) -> int:
    """Satu koneksi + transaksi: hapus lalu tulis ulang semua baris aspek untuk satu ulasan."""
    if not rows:
        delete_aspect_rows_for_review(review_id)
        return 0

    analyzed_at = datetime.now(timezone.utc)
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM review_aspect_sentiments WHERE review_id = %s",
            (int(review_id),),
        )
        params = [
            _aspect_row_params(
                review_id=review_id,
                place_id=place_id,
                aspect_key=str(row["aspect_key"]),
                aspect_label=str(row["aspect_label"]),
                source_text=source_text,
                segment_text=segment_text,
                sentiment=str(row["sentiment"]),
                confidence=float(row["confidence"]),
                model_id=str(row.get("model_id") or model_id),
                analyzed_at=analyzed_at,
            )
            for row in rows
        ]
        for p in params:
            cur.execute(_UPSERT_ASPECT_SQL, p)
        conn.commit()
        return len(params)
    except Exception as err:
        conn.rollback()
        logger.warning("replace_aspect_rows_for_review review=%s: %s", review_id, err)
        return 0
    finally:
        conn.close()


def upsert_aspect_row(
    *,
    review_id: int,
    place_id: str,
    aspect_key: str,
    aspect_label: str,
    source_text: str,
    segment_text: str,
    sentiment: str,
    confidence: float,
    model_id: str = ABSA_MODEL_ID,
) -> bool:
    analyzed_at = datetime.now(timezone.utc)
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            _UPSERT_ASPECT_SQL,
            _aspect_row_params(
                review_id=review_id,
                place_id=place_id,
                aspect_key=aspect_key,
                aspect_label=aspect_label,
                source_text=source_text,
                segment_text=segment_text,
                sentiment=sentiment,
                confidence=confidence,
                model_id=model_id,
                analyzed_at=analyzed_at,
            ),
        )
        conn.commit()
        return True
    except Exception as err:
        conn.rollback()
        logger.warning("upsert_aspect_row review=%s aspect=%s: %s", review_id, aspect_key, err)
        return False
    finally:
        conn.close()


def coverage_stats() -> dict[str, Any]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM review_aspect_sentiments")
        aspect_rows = int((cur.fetchone() or [0])[0])
        cur.execute(
            """
            SELECT sentiment, COUNT(*)::int
            FROM review_aspect_sentiments
            GROUP BY sentiment
            """
        )
        by_sentiment = {str(r[0]): int(r[1]) for r in (cur.fetchall() or [])}
        cur.execute(
            """
            SELECT COUNT(DISTINCT review_id)::int
            FROM review_aspect_sentiments
            """
        )
        reviews_with_rows = int((cur.fetchone() or [0])[0])
        cur.execute(
            """
            SELECT COUNT(*)::int FROM reviews
            WHERE review_text IS NOT NULL AND length(trim(review_text)) > 0
            """
        )
        reviews_with_text = int((cur.fetchone() or [0])[0])
        return {
            "reviews_with_text": reviews_with_text,
            "reviews_with_aspect_rows": reviews_with_rows,
            "aspect_rows_total": aspect_rows,
            "aspect_rows_by_sentiment": by_sentiment,
            "model_id": ABSA_MODEL_ID,
        }
    finally:
        conn.close()