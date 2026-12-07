"""
Impor ulasan Google ke DB dari file snapshot (tanpa panggil Places API).

  python -m ingest.import_snapshot
  python -m ingest.import_snapshot --path data/google_reviews_snapshot.json

Setelah fetch manual:
  python -m ingest.places_reviews -o data/google_reviews_snapshot.json
  python -m ingest.import_snapshot
"""

from __future__ import annotations

import argparse
import json

from dotenv import load_dotenv

load_dotenv()

from ingest.snapshot_import import (
    DEFAULT_SNAPSHOT_PATH,
    import_google_reviews_snapshot,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description='Impor ulasan Google dari snapshot JSON ke database'
    )
    parser.add_argument(
        '--path',
        default=DEFAULT_SNAPSHOT_PATH,
        help='Path ke google_reviews_snapshot.json',
    )
    args = parser.parse_args()

    summary = import_google_reviews_snapshot(args.path)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if summary.get('errors') else 0


if __name__ == '__main__':
    raise SystemExit(main())
