"""Persist ABSA ML (klausa × pill) untuk lookup runtime tanpa memuat model."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Iterable, Sequence

from db_backend import get_connection
from logging_config import get_logger

logger = get_logger("aspect_sentiment")

TABLE = "clause_aspect_sentiments"


def clause_text_hash(clause: str) -> str:
    normalized = " ".join(str(clause or "").split()).strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def ensure_clause_aspect_sentiments_schema() -> bool:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {TABLE} (
                id BIGSERIAL PRIMARY KEY,
                clause_hash TEXT NOT NULL,
                clause_text TEXT NOT NULL,
                aspect_key TEXT NOT NULL,
                aspect_label TEXT NOT NULL,
                sentiment TEXT NOT NULL,
                confidence DOUBLE PRECISION NOT NULL,
                model_id TEXT NOT NULL,
                analyzed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
        cur.execute(
            f"""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_cas_clause_aspect
            ON {TABLE} (clause_hash, aspect_key)
            """
        )
        cur.execute(
            f"""
            CREATE INDEX IF NOT EXISTS idx_cas_aspect_key
            ON {TABLE} (aspect_key)
            """
        )
        conn.commit()
        return True
    except Exception as err:
        conn.rollback()
        logger.warning("ensure_clause_aspect_sentiments_schema: %s", err)
        return False
    finally:
        conn.close()


_UPSERT_SQL = f"""
    INSERT INTO {TABLE} (
        clause_hash, clause_text, aspect_key, aspect_label,
        sentiment, confidence, model_id, analyzed_at
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (clause_hash, aspect_key)
    DO UPDATE SET
        sentiment = EXCLUDED.sentiment,
        confidence = EXCLUDED.confidence,
        model_id = EXCLUDED.model_id,
        analyzed_at = EXCLUDED.analyzed_at,
        clause_text = EXCLUDED.clause_text,
        aspect_label = EXCLUDED.aspect_label
"""


def upsert_rows(rows: Sequence[dict[str, Any]]) -> int:
    if not rows:
        return 0
    analyzed_at = datetime.now(timezone.utc)
    conn = get_connection()
    try:
        cur = conn.cursor()
        n = 0
        for row in rows:
            clause = str(row.get("clause_text") or "").strip()
            if len(clause) < 3:
                continue
            cur.execute(
                _UPSERT_SQL,
                (
                    clause_text_hash(clause),
                    clause[:2000],
                    str(row["aspect_key"]),
                    str(row["aspect_label"]),
                    str(row["sentiment"]),
                    float(row.get("confidence") or 0.0),
                    str(row.get("model_id") or ""),
                    analyzed_at,
                ),
            )
            n += 1
        conn.commit()
        return n
    except Exception as err:
        conn.rollback()
        logger.warning("upsert_rows clause_aspect: %s", err)
        return 0
    finally:
        conn.close()


def fetch_for_clauses(
    clauses: Sequence[str],
    aspect_keys: Sequence[str],
) -> dict[tuple[str, str], dict[str, Any]]:
    """Map (clause_hash, aspect_key) → row untuk klausa dan pill yang diminta."""
    keys = [str(k).strip() for k in aspect_keys if str(k).strip()]
    if not keys or not clauses:
        return {}
    hashes = []
    hash_by_clause: dict[str, str] = {}
    for clause in clauses:
        c = str(clause or "").strip()
        if len(c) < 3:
            continue
        ch = clause_text_hash(c)
        hashes.append(ch)
        hash_by_clause[c] = ch
    if not hashes:
        return {}
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT clause_hash, aspect_key, sentiment, confidence, model_id
            FROM {TABLE}
            WHERE clause_hash = ANY(%s) AND aspect_key = ANY(%s)
            """,
            (list(dict.fromkeys(hashes)), keys),
        )
        out: dict[tuple[str, str], dict[str, Any]] = {}
        for row in cur.fetchall() or []:
            out[(str(row[0]), str(row[1]))] = {
                "sentiment": str(row[2]),
                "confidence": float(row[3] or 0.0),
                "model_id": str(row[4] or ""),
            }
        return out
    finally:
        conn.close()


def coverage_stats() -> dict[str, Any]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT COUNT(*)::int FROM {TABLE}")
        total = int((cur.fetchone() or [0])[0])
        cur.execute(
            f"""
            SELECT sentiment, COUNT(*)::int
            FROM {TABLE}
            GROUP BY sentiment
            """
        )
        by_sentiment = {str(r[0]): int(r[1]) for r in (cur.fetchall() or [])}
        cur.execute(f"SELECT COUNT(DISTINCT clause_hash)::int FROM {TABLE}")
        unique_clauses = int((cur.fetchone() or [0])[0])
        return {
            "rows_total": total,
            "unique_clauses": unique_clauses,
            "by_sentiment": by_sentiment,
        }
    finally:
        conn.close()