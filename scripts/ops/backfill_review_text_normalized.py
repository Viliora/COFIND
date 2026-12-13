"""
Isi reviews.review_text_normalized untuk semua baris yang masih kosong.

  python scripts/ops/backfill_review_text_normalized.py
  python scripts/ops/backfill_review_text_normalized.py --limit 500 --dry-run
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / '.env')

from core.db import get_connection  # noqa: E402
from preprocessing.review_text import (  # noqa: E402
    compute_review_text_normalized,
    ensure_review_text_normalized_schema,
)


def backfill(*, limit: int = 0, dry_run: bool = False, recompute_all: bool = False) -> dict:
    conn = get_connection()
    ensure_review_text_normalized_schema(conn)
    cur = conn.cursor()
    only_empty = (
        ''
        if recompute_all
        else 'AND (review_text_normalized IS NULL OR length(trim(review_text_normalized)) = 0)'
    )
    sql = f"""
        SELECT id, review_text
        FROM reviews
        WHERE review_text IS NOT NULL
          AND length(trim(review_text)) > 0
          {only_empty}
        ORDER BY id
    """
    if limit > 0:
        sql += f' LIMIT {int(limit)}'
    cur.execute(sql)
    rows = cur.fetchall() or []
    updated = 0
    for row in rows:
        rid = row[0] if not isinstance(row, dict) else row.get('id')
        raw = row[1] if not isinstance(row, dict) else row.get('review_text')
        norm = compute_review_text_normalized(raw or '')
        if dry_run:
            updated += 1
            continue
        cur.execute(
            'UPDATE reviews SET review_text_normalized = %s WHERE id = %s',
            (norm, rid),
        )
        updated += 1
    if not dry_run:
        conn.commit()
    conn.close()
    return {'rows_seen': len(rows), 'updated': updated, 'dry_run': dry_run}


def main() -> int:
    parser = argparse.ArgumentParser(description='Backfill review_text_normalized')
    parser.add_argument('--limit', type=int, default=0)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument(
        '--all',
        action='store_true',
        help='Hitung ulang semua baris (wajib setelah aturan normalisasi berubah)',
    )
    args = parser.parse_args()
    summary = backfill(limit=args.limit, dry_run=bool(args.dry_run), recompute_all=bool(args.all))
    print(summary)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
