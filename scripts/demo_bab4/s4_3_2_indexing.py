"""
4.3.2 Normalisasi dan Indexing korpus ulasan.

Menampilkan (A) normalisasi + tokenisasi ulasan, (B) indeks sparse BM25 per ulasan,
(C) indeks dense pgvector (HNSW).

Contoh:
  python scripts/demo_bab4/s4_3_2_indexing.py
  python scripts/demo_bab4/s4_3_2_indexing.py ChIJhx6zl0BZHS4RGNla_oPoIJ0 --reviews 3
"""

from __future__ import annotations

import argparse
import sys

from _common import DEFAULT_PLACE_ID, banner, block, clip, kv, line, load_profiles, section


def show_text_normalization(profile: dict, limit: int) -> None:
    from preprocessing.normalize import normalize_text_with_slang
    from retrieval.dense import review_embedding_chunks
    from retrieval.embedding_store import canonical_embedding_text
    from retrieval.hybrid import _usable_reviews, review_text, tokenize_for_match

    section('A. Normalisasi & tokenisasi ulasan (jalur sparse dan dense)')
    reviews = profile.get('reviews') or []
    usable = _usable_reviews(reviews)
    kv('ulasan pada profil', len(reviews))
    kv('ulasan layak (>=6 karakter, unik)', len(usable))
    for idx, row in enumerate(usable[:limit]):
        raw = review_text(row)
        print(f'\n  [{idx}] review_id={row.get("id")}')
        print('    teks mentah       :')
        block(clip(raw, 260), indent=8)
        print('    normalisasi slang :')
        block(clip(normalize_text_with_slang(raw), 260), indent=8)
        tokens = tokenize_for_match(raw)
        kv('    jumlah token BM25', len(tokens), width=22)
        print('    token (12 pertama):', tokens[:12])
        print('    teks embedding    :')
        block(clip(canonical_embedding_text(raw), 260), indent=8)
        print('    kalimat (potongan vektor):')
        for sentence in review_embedding_chunks(raw)[:4]:
            print(f'        - {clip(sentence, 100)}')


def show_sparse_index(profiles: list, place_id: str) -> None:
    from retrieval.bm25 import build_bm25_review_index
    from retrieval.hybrid import tokenize_for_match

    section('B. Indeks sparse BM25Okapi per ulasan (dibangun in-memory dari profil Fase 1)')
    doc_pids, _model, corpus = build_bm25_review_index(profiles, tokenize_for_match)
    lengths = [len(doc) for doc in corpus]
    vocab = {tok for doc in corpus for tok in doc}
    kv('toko pada korpus', len({p for p in doc_pids}))
    kv('dokumen (1 ulasan = 1 dokumen)', len(doc_pids))
    kv('rata-rata token / dokumen', round(sum(lengths) / max(1, len(lengths)), 1))
    kv('ukuran kosakata', len(vocab))
    focus_docs = sum(1 for pid in doc_pids if pid == place_id)
    kv(f'dokumen milik {place_id[:12]}...', focus_docs)


def show_dense_index(profile: dict, limit: int) -> None:
    import numpy as np

    from core.db import get_connection
    from retrieval.embedding_store import (
        PGVECTOR_DIM,
        canonical_embedding_text,
        embedding_store_mode,
        fetch_embedding_coverage_stats,
        fetch_embeddings,
        source_text_hash,
    )

    section('C. Indeks dense (pgvector, embedding Gemini, kemiripan kosinus)')
    stats = fetch_embedding_coverage_stats()
    kv('mode penyimpanan', embedding_store_mode())
    kv('model', stats.get('model_id'))
    kv('dimensi vektor', stats.get('pgvector_dim'))
    kv('ulasan bisa di-embed', stats.get('embeddable_count'))
    kv('ulasan sudah ter-embed', stats.get('embedded_count'))
    kv('cakupan', f'{stats.get("coverage_percent")}%')
    kv('pembaruan terakhir', stats.get('latest_updated_at'))
    conn = get_connection()
    try:
        cur = conn.cursor()
        from retrieval.embedding_store import chunk_embeddings_table, embeddings_table

        cur.execute(
            'SELECT indexname, indexdef FROM pg_indexes '
            'WHERE tablename IN (%s, %s) ORDER BY indexname',
            (embeddings_table(), chunk_embeddings_table()),
        )
        for name, definition in cur.fetchall():
            kv('indeks tabel', f'{name}')
            print(f'      {clip(definition, 140)}')
    finally:
        conn.close()

    reviews = (profile.get('reviews') or [])[:limit]
    ids = [int(r['id']) for r in reviews if r.get('id') is not None]
    stored = fetch_embeddings(ids)
    print(f'\n  Sampel {len(ids)} ulasan toko terpilih:')
    for row in reviews:
        rid = row.get('id')
        hit = stored.get(int(rid)) if rid is not None else None
        if not hit:
            print(f'    review_id={rid}  (belum ada embedding)')
            continue
        vec, thash, model_id = hit
        current = source_text_hash(canonical_embedding_text(row.get('text') or ''))
        print(
            f'    review_id={rid}  dim={vec.shape[0]}/{PGVECTOR_DIM}  '
            f'|v|={float(np.linalg.norm(vec)):.4f}  hash_sesuai={thash == current}  '
            f'v[:4]={[round(float(x), 4) for x in vec[:4]]}'
        )


def main() -> int:
    parser = argparse.ArgumentParser(description='Inspeksi sub bab 4.3.2.')
    parser.add_argument('place_id', nargs='?', default=DEFAULT_PLACE_ID)
    parser.add_argument('--reviews', type=int, default=3, help='Jumlah ulasan sampel')
    args = parser.parse_args()

    banner('4.3.2 Normalisasi dan Indexing Korpus Ulasan')
    profiles, _ = load_profiles()
    focus = next((p for p in profiles if p.get('place_id') == args.place_id), None)
    if focus is None:
        print(f'place_id {args.place_id} tidak ditemukan / tanpa ulasan.', file=sys.stderr)
        return 1
    kv('toko sampel', f'{focus.get("name")} ({args.place_id})')
    show_text_normalization(focus, args.reviews)
    show_sparse_index(profiles, args.place_id)
    show_dense_index(focus, args.reviews)
    print()
    print(line('='))
    return 0


if __name__ == '__main__':
    sys.exit(main())
