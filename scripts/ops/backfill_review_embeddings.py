#!/usr/bin/env python3
"""
Backfill vektor ulasan (pgvector).

  python scripts/ops/backfill_review_embeddings.py --dry-run
  python scripts/ops/backfill_review_embeddings.py                    # ulasan tanpa vektor
  python scripts/ops/backfill_review_embeddings.py --refresh-stale    # + vektor basi (hash teks / model berubah)
  python scripts/ops/backfill_review_embeddings.py --chunks           # tabel vektor per kalimat (COFIND_DENSE_CHUNKS)
  python scripts/ops/backfill_review_embeddings.py --place-id ChIJ...
  python scripts/ops/backfill_review_embeddings.py --limit 100

Vektor "basi" = baris ada tetapi source_text_hash tidak sama dengan hash teks kanonik saat ini
atau model_id bukan model aktif. Jalur ANN tidak memeriksa hash, jadi baris basi harus diperbarui
di sini (jalur need evidence memperbaruinya sendiri saat dibaca, tetapi di dalam request).
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / '.env')

from core.db import get_connection  # noqa: E402
from retrieval.dense import model_name  # noqa: E402
from retrieval.embedding_store import (  # noqa: E402
    canonical_embedding_text,
    chunk_embeddings_table,
    embeddings_table,
    ensure_review_embedding_vector_dim,
    fetch_embedding_coverage_stats,
    is_embeddable,
    source_text_hash,
    upsert_review_chunk_embeddings,
    upsert_review_embedding,
    use_pgvector_store,
)


def _fetch_targets(
    *,
    table: str,
    place_id: str | None,
    limit: int | None,
    refresh_stale: bool,
) -> tuple[list[tuple[int, str]], int, int]:
    """Return (target, jumlah_hilang, jumlah_basi). Satu baris per ulasan (DISTINCT untuk tabel potongan)."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        params: list = []
        where = ["COALESCE(TRIM(r.review_text), '') <> ''"]
        if place_id:
            where.append('r.place_id = %s')
            params.append(place_id.strip())
        sql = (
            'SELECT r.id, r.review_text, e.source_text_hash, e.model_id FROM reviews r '
            f'LEFT JOIN (SELECT DISTINCT review_id, source_text_hash, model_id FROM {table}) e '
            'ON e.review_id = r.id WHERE ' + ' AND '.join(where) + ' ORDER BY r.id ASC'
        )
        cur.execute(sql, tuple(params))
        rows = cur.fetchall() or []
    finally:
        conn.close()

    active_model = model_name()
    out: list[tuple[int, str]] = []
    missing = stale = 0
    for rid, text, stored_hash, stored_model in rows:
        text = str(text or '')
        canon = canonical_embedding_text(text)
        if not is_embeddable(canon):
            continue
        if stored_hash is None:
            missing += 1
            out.append((int(rid), text))
        elif stored_hash != source_text_hash(canon) or stored_model != active_model:
            stale += 1
            if refresh_stale:
                out.append((int(rid), text))
    if limit is not None and int(limit) > 0:
        out = out[: int(limit)]
    return out, missing, stale


def main() -> int:
    parser = argparse.ArgumentParser(description='Backfill vektor ulasan pgvector')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument(
        '--refresh-stale',
        action='store_true',
        help='perbarui juga vektor yang hash teks / model-nya tidak cocok',
    )
    parser.add_argument(
        '--chunks', action='store_true', help='isi tabel vektor per kalimat, bukan tabel per ulasan'
    )
    parser.add_argument('--place-id', default=None)
    parser.add_argument('--limit', type=int, default=None)
    parser.add_argument('--batch-log', type=int, default=25)
    args = parser.parse_args()

    if not use_pgvector_store():
        print(
            'COFIND_EMBEDDING_STORE bukan pgvector. Set COFIND_EMBEDDING_STORE=pgvector di .env',
            file=sys.stderr,
        )
        return 1

    table = chunk_embeddings_table() if args.chunks else embeddings_table()
    if not args.chunks:
        ensure_review_embedding_vector_dim()
        before = fetch_embedding_coverage_stats()
        print(
            f'Embeddable coverage: {before.get("embedded_count")}/{before.get("embeddable_count")} '
            f'({before.get("coverage_percent")}%), basi: {before.get("stale_count")}',
            flush=True,
        )
    targets, missing, stale = _fetch_targets(
        table=table,
        place_id=args.place_id,
        limit=args.limit,
        refresh_stale=args.refresh_stale,
    )
    print(f'Tabel {table}: tanpa vektor {missing}, basi {stale}', flush=True)
    print(f'Akan diproses: {len(targets)} ulasan', flush=True)

    if args.dry_run:
        return 0

    write = upsert_review_chunk_embeddings if args.chunks else upsert_review_embedding
    ok = 0
    fail = 0
    t0 = time.perf_counter()
    for index, (rid, text) in enumerate(targets, start=1):
        if write(rid, text):
            ok += 1
        else:
            fail += 1
        if index % max(1, int(args.batch_log)) == 0:
            elapsed = time.perf_counter() - t0
            print(f'  {index}/{len(targets)} ok={ok} fail={fail} ({elapsed:.1f}s)', flush=True)

    print(f'Selesai: ok={ok} gagal={fail} dalam {time.perf_counter() - t0:.1f}s', flush=True)
    _, missing_after, stale_after = _fetch_targets(
        table=table,
        place_id=args.place_id,
        limit=None,
        refresh_stale=False,
    )
    print(f'Sesudah: tanpa vektor {missing_after}, basi {stale_after}', flush=True)
    return 0 if fail == 0 else 2


if __name__ == '__main__':
    raise SystemExit(main())
