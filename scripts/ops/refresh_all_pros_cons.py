"""
Bangun ulang pros/cons (ekstraksi LLM) untuk semua toko di coffee_shops.

Dipakai setelah impor ulasan besar atau penghapusan toko, supaya poin pros/cons tidak
berasal dari ulasan lama. Setiap toko memanggil LLM satu kali (force=True).

  python scripts/ops/refresh_all_pros_cons.py --dry-run
  python scripts/ops/refresh_all_pros_cons.py
  python scripts/ops/refresh_all_pros_cons.py --place-id ChIJ...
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


def _list_shops(place_id: str | None) -> list[tuple[str, str]]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        if place_id:
            cur.execute('SELECT place_id, name FROM coffee_shops WHERE place_id = %s', (place_id,))
        else:
            cur.execute('SELECT place_id, name FROM coffee_shops ORDER BY name')
        rows = cur.fetchall() or []
    finally:
        conn.close()
    return [
        (
            str(r[0] if not isinstance(r, dict) else r['place_id']),
            str(r[1] if not isinstance(r, dict) else r['name']),
        )
        for r in rows
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description='Refresh pros/cons semua toko')
    parser.add_argument(
        '--dry-run', action='store_true', help='hanya daftar toko, tanpa panggilan LLM'
    )
    parser.add_argument('--place-id', default=None)
    args = parser.parse_args()

    shops = _list_shops(args.place_id)
    print(f'Toko: {len(shops)}', flush=True)
    if args.dry_run:
        for pid, name in shops:
            print(f'  {pid}  {name}')
        return 0

    from features.pros_cons import refresh_pros_cons

    ok = 0
    for pid, name in shops:
        result = refresh_pros_cons(pid, name, force=True)
        status = 'ok' if result.get('ok') else f'skipped:{result.get("reason")}'
        print(
            f'  {name[:38]:38} {status:24} pro={result.get("pro_count")} con={result.get("con_count")}',
            flush=True,
        )
        ok += 1 if result.get('ok') else 0
    print(f'Selesai: {ok}/{len(shops)} diperbarui', flush=True)
    return 0 if ok == len(shops) else 1


if __name__ == '__main__':
    raise SystemExit(main())
