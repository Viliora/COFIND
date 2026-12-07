#!/usr/bin/env python
"""Validasi data/pontianak_coffee_new_staging.json sebelum migrasi DB."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEFAULT = ROOT / 'data' / 'pontianak_coffee_new_staging.json'

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from places_api_client import GOOGLE_PLACE_ID_RE


def validate(path: Path, existing: set[str] | None = None) -> list[str]:
    errors: list[str] = []
    data = json.loads(path.read_text(encoding='utf-8'))
    shops = data.get('shops') or []
    if not shops:
        errors.append('shops kosong')
    seen: set[str] = set()
    for i, shop in enumerate(shops):
        pid = str(shop.get('place_id') or shop.get('google_place_id') or '')
        if not GOOGLE_PLACE_ID_RE.match(pid):
            errors.append(f'shops[{i}]: place_id invalid {pid!r}')
        if pid in seen:
            errors.append(f'shops[{i}]: duplikat place_id {pid}')
        seen.add(pid)
        if existing and pid in existing:
            errors.append(f'shops[{i}]: sudah di DB {pid}')
        if shop.get('already_in_db') is True:
            errors.append(f'shops[{i}]: already_in_db harus false')
        rc = shop.get('reviews_count_returned')
        revs = shop.get('reviews') or []
        if rc is not None and len(revs) > 5:
            errors.append(f'shops[{i}]: lebih dari 5 review')
        if shop.get('error') and not shop.get('reviews'):
            continue
        tier = shop.get('selection_tier')
        if tier not in ('hidden_gem', 'modern_specialty', 'research_diverse', None):
            errors.append(f'shops[{i}]: selection_tier tidak dikenal {tier!r}')
    target = data.get('target_new_count')
    if target and len(shops) < target:
        errors.append(f'shortfall: {len(shops)} < target {target} (catat di laporan jika OK)')
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('path', type=Path, nargs='?', default=DEFAULT)
    parser.add_argument('--strict-target', action='store_true')
    args = parser.parse_args()

    if not args.path.is_file():
        print(f'File tidak ada: {args.path}', file=sys.stderr)
        return 1

    existing: set[str] = set()
    try:
        from db_backend import get_connection

        conn = get_connection()
        try:
            rows = conn.execute('SELECT place_id FROM coffee_shops').fetchall()
            existing = {str(r[0] if not isinstance(r, dict) else r.get('place_id')) for r in rows}
        finally:
            conn.close()
    except Exception:
        existing = set(
            json.loads(args.path.read_text(encoding='utf-8')).get('existing_place_ids') or []
        )

    errors = validate(args.path, existing)
    if args.strict_target:
        errors = [e for e in errors if not e.startswith('shortfall')]
    if errors:
        for e in errors:
            print(f'FAIL: {e}', file=sys.stderr)
        return 1
    print(f'OK: {args.path}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
