#!/usr/bin/env python3
"""Potong ulasan google_places bintang-5 per toko hingga maks cap (utamakan teks + terbaru)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / '.env')

from core.db import get_connection  # noqa: E402
from retrieval.embedding_store import embeddings_table  # noqa: E402

GOOGLE_SOURCE = 'google_places'


def trim_star5(place_ids: list[str], cap: int = 10) -> dict:
    conn = get_connection()
    cur = conn.cursor()
    deleted = 0
    try:
        for pid in place_ids:
            cur.execute(
                """
                SELECT id FROM reviews
                WHERE place_id = %s AND review_source = %s
                  AND ROUND(rating) = 5
                  AND COALESCE(TRIM(review_text), '') <> ''
                ORDER BY
                  LENGTH(review_text) DESC,
                  external_publish_time DESC NULLS LAST,
                  id DESC
                """,
                (pid, GOOGLE_SOURCE),
            )
            rows = [r[0] if not isinstance(r, dict) else r['id'] for r in cur.fetchall()]
            if len(rows) <= cap:
                continue
            drop = rows[cap:]
            ph = ','.join(['%s'] * len(drop))
            cur.execute(f'DELETE FROM {embeddings_table()} WHERE review_id IN ({ph})', tuple(drop))
            cur.execute(f'DELETE FROM review_reports WHERE review_id IN ({ph})', tuple(drop))
            cur.execute(f'DELETE FROM reviews WHERE id IN ({ph})', tuple(drop))
            deleted += len(drop)
        conn.commit()
    finally:
        conn.close()
    return {'deleted': deleted, 'cap': cap}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--cap', type=int, default=10)
    parser.add_argument('--place-id', nargs='+', required=True)
    args = parser.parse_args()
    summary = trim_star5(args.place_id, cap=max(1, args.cap))
    print(summary)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
