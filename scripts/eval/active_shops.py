"""
Saring label evaluasi ke toko yang masih ada di coffee_shops.

Label relevansi (relevance_judgments*.json) dibuat saat katalog masih memuat toko yang kini
sudah dihapus. Toko berlabel relevan yang tidak bisa ditemukan lagi menurunkan recall/nDCG
secara palsu. File label TIDAK diubah; penyaringan dilakukan saat dimuat.

Env:
  COFIND_EVAL_KEEP_REMOVED_SHOPS=1   nonaktifkan penyaringan (mereproduksi angka lama)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Dict, Iterable, Mapping, Optional, Set

ROOT = Path(__file__).resolve().parents[2]


def keep_removed_shops() -> bool:
    return (os.getenv('COFIND_EVAL_KEEP_REMOVED_SHOPS') or '').strip().lower() in (
        '1',
        'true',
        'yes',
        'on',
    )


def active_place_ids() -> Set[str]:
    """place_id semua toko di coffee_shops; kosong bila basis data tidak terbaca."""
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from dotenv import load_dotenv

        load_dotenv(ROOT / '.env')
        from db_backend import get_connection

        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute('SELECT place_id FROM coffee_shops')
            rows = cur.fetchall() or []
        finally:
            conn.close()
        return {str(r[0] if not isinstance(r, dict) else r.get('place_id')) for r in rows if r}
    except Exception as err:  # evaluasi tetap jalan tanpa penyaringan
        print(
            f'[active_shops] gagal membaca coffee_shops ({err}); label tidak disaring',
            file=sys.stderr,
        )
        return set()


def filter_judgments(
    judgments: Mapping[str, Mapping[str, float]],
    *,
    active: Optional[Iterable[str]] = None,
    keep_removed: Optional[bool] = None,
    quiet: bool = False,
) -> Dict[str, Dict[str, float]]:
    """
    query_id -> place_id -> grade, hanya untuk toko aktif. Query yang tidak lagi punya toko
    relevan (grade >= 1) dibuang karena recall tidak terdefinisi.
    """
    if keep_removed is None:
        keep_removed = keep_removed_shops()
    if keep_removed:
        return {q: dict(r) for q, r in judgments.items()}
    active_set = set(active) if active is not None else active_place_ids()
    if not active_set:
        return {q: dict(r) for q, r in judgments.items()}

    out: Dict[str, Dict[str, float]] = {}
    removed_shops: Set[str] = set()
    dropped_queries = []
    for qid, rel in judgments.items():
        kept = {pid: grade for pid, grade in rel.items() if pid in active_set}
        removed_shops |= set(rel) - set(kept)
        if any(grade >= 1 for grade in kept.values()):
            out[qid] = kept
        else:
            dropped_queries.append(qid)
    if not quiet and (removed_shops or dropped_queries):
        print(
            f'[active_shops] label disaring: {len(removed_shops)} toko non-aktif dibuang, '
            f'{len(dropped_queries)} query tanpa toko relevan dibuang, {len(out)} query dipakai',
            file=sys.stderr,
        )
    return out
