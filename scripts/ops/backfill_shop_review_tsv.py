"""
Backfill coffee_shops.review_tsv (Postgres FTS) dari ulasan pipeline.

Prasyarat: COFIND_BM25_BACKEND=postgres, COFIND_BM25_UNIT=shop, DATABASE_URL.

  python scripts/ops/backfill_shop_review_tsv.py
  python scripts/ops/backfill_shop_review_tsv.py --dry-run --limit 5
  python scripts/ops/backfill_shop_review_tsv.py --place-id ChIJ...
  python scripts/ops/backfill_shop_review_tsv.py --failed-out data/fts_backfill_failed.txt
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / '.env')

from retrieval.search_store import (  # noqa: E402
    backfill_shop_review_tsv,
    list_coffee_shop_place_ids,
)


def main() -> int:
    parser = argparse.ArgumentParser(description='Backfill review_tsv per coffee shop')
    parser.add_argument('--dry-run', action='store_true', help='Hitung tanpa UPDATE DB')
    parser.add_argument('--limit', type=int, default=0, help='Maks place_id (0 = semua)')
    parser.add_argument('--place-id', action='append', default=[], dest='place_ids')
    parser.add_argument(
        '--failed-out',
        type=str,
        default='',
        help='Tulis place_id gagal ke file (satu baris per id)',
    )
    parser.add_argument('--json', action='store_true', help='Keluaran ringkasan JSON')
    args = parser.parse_args()

    if args.place_ids:
        targets = [str(p).strip() for p in args.place_ids if str(p or '').strip()]
    else:
        targets = list_coffee_shop_place_ids()
    if args.limit and args.limit > 0:
        targets = targets[: args.limit]

    summary = backfill_shop_review_tsv(targets, dry_run=bool(args.dry_run))

    if args.failed_out and summary.get('failed_place_ids'):
        out_path = Path(args.failed_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            '\n'.join(summary['failed_place_ids']) + '\n',
            encoding='utf-8',
        )

    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        mode = 'DRY-RUN' if summary.get('dry_run') else 'BACKFILL'
        print(
            f'{mode} review_tsv: total={summary.get("total")} '
            f'ok={summary.get("ok")} failed={summary.get("failed")} '
            f'skipped_empty={summary.get("skipped_empty")}'
        )
        if summary.get('error'):
            print(f'error: {summary["error"]}')
            return 1
        if summary.get('failed'):
            print(f'failed_place_ids: {len(summary.get("failed_place_ids") or [])}')
    return 1 if summary.get('failed') else 0


if __name__ == '__main__':
    raise SystemExit(main())
