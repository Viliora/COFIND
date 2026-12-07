#!/usr/bin/env python
"""Backfill coffee_shops.review_tsv untuk semua toko."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.db import get_connection
from retrieval.search_store import refresh_shop_search_document


def main() -> int:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute('SELECT place_id FROM coffee_shops WHERE place_id IS NOT NULL')
        ids = [str(row[0]) for row in cur.fetchall()]
    finally:
        conn.close()
    ok = 0
    for pid in ids:
        if refresh_shop_search_document(pid):
            ok += 1
    print(f'refresh_search_tsv: {ok}/{len(ids)} toko')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
