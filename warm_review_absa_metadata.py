"""
Batch ABSA: semua review → metadata klausa × pill (tanpa load saat runtime rekomendasi).

Pemakaian:
    python warm_review_absa_metadata.py
    python warm_review_absa_metadata.py --limit 500
    python warm_review_absa_metadata.py --stats
"""

from __future__ import annotations

import argparse
import os
import time

from dotenv import load_dotenv

load_dotenv()
os.environ['COFIND_ABSA_RUNTIME'] = 'true'

from absa_metadata import aspect_labels_for_keys
from absa_sentiment import absa_model_name, predict_pairs
from clause_aspect_sentiment_store import (
    coverage_stats,
    ensure_clause_aspect_sentiments_schema,
    upsert_rows,
)
from pill_config import PILL_LABELS, PILL_MAPPING
from review_aspect_sentiment_service import ABSA_PILL_KEYS
from semantic_match import split_clauses


def fetch_reviews(limit: int | None = None):
    from db_backend import get_connection

    sql = """
        SELECT id, place_id, review_text
        FROM reviews
        WHERE review_text IS NOT NULL AND length(trim(review_text)) > 0
        ORDER BY id
    """
    params: list = []
    if limit is not None:
        sql += " LIMIT %s"
        params.append(int(limit))
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(sql, tuple(params))
        return [
            {'id': row[0], 'place_id': row[1], 'review_text': row[2]}
            for row in (cur.fetchall() or [])
        ]
    finally:
        conn.close()


def _clauses_from_review(text: str, *, min_chars: int = 3) -> list[str]:
    return [c for c in split_clauses(text) if len(c.strip()) >= min_chars]


def warm_all(*, limit: int | None = None, batch_pairs: int = 64) -> dict:
    ensure_clause_aspect_sentiments_schema()
    reviews = fetch_reviews(limit=limit)
    model_id = absa_model_name()
    keys = list(ABSA_PILL_KEYS)
    labels = aspect_labels_for_keys(keys)
    rows_buffer: list[dict] = []
    total_pairs = 0
    started = time.perf_counter()

    for review in reviews:
        clauses = _clauses_from_review(str(review.get('review_text') or ''))
        if not clauses:
            continue
        pairs: list[tuple[str, str]] = []
        pair_meta: list[tuple[str, str, str]] = []
        for clause in clauses:
            for aspect_key, aspect_label in zip(keys, labels):
                if aspect_key not in PILL_MAPPING:
                    continue
                pairs.append((clause, aspect_label))
                pair_meta.append((clause, aspect_key, aspect_label))
        for offset in range(0, len(pairs), batch_pairs):
            chunk = pairs[offset:offset + batch_pairs]
            meta_chunk = pair_meta[offset:offset + batch_pairs]
            if not chunk:
                continue
            scores = predict_pairs(chunk)
            for (clause, aspect_key, aspect_label), (sentiment, confidence) in zip(meta_chunk, scores):
                rows_buffer.append({
                    'clause_text': clause,
                    'aspect_key': aspect_key,
                    'aspect_label': aspect_label,
                    'sentiment': sentiment,
                    'confidence': confidence,
                    'model_id': model_id,
                })
            if len(rows_buffer) >= 500:
                upsert_rows(rows_buffer)
                total_pairs += len(rows_buffer)
                rows_buffer = []

    if rows_buffer:
        upsert_rows(rows_buffer)
        total_pairs += len(rows_buffer)

    elapsed = round(time.perf_counter() - started, 1)
    return {
        'reviews': len(reviews),
        'rows_upserted': total_pairs,
        'elapsed_s': elapsed,
        'coverage': coverage_stats(),
    }


def main():
    parser = argparse.ArgumentParser(description='Warm ABSA metadata untuk semua review')
    parser.add_argument('--limit', type=int, default=None)
    parser.add_argument('--stats', action='store_true')
    args = parser.parse_args()
    if args.stats:
        ensure_clause_aspect_sentiments_schema()
        print(coverage_stats())
        return
    result = warm_all(limit=args.limit)
    print(result)


if __name__ == '__main__':
    main()